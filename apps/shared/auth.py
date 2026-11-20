"""登录态：密码哈希（PBKDF2-SHA256）+ Redis Session。

设计要点：
- 不存明文、不存可逆密文；格式 pbkdf2_sha256$迭代次数$盐$哈希。
- 会话放 Redis，键 lss:sess:<token>，默认 7 天，每次访问滑动续期；
  好处是可随时让某人下线（删键），JWT 做不到。
- Cookie 只存随机 token，HttpOnly + SameSite=Lax，避免 JS 读到。
"""
import hashlib
import hmac
import json
import os
import secrets

from shared import db
from shared.cache import r as redis_client

COOKIE_NAME = 'lss_session'
SESSION_PREFIX = 'lss:sess:'
SESSION_TTL = int(os.getenv('AUTH_SESSION_TTL', str(7 * 86400)))
COOKIE_SECURE = os.getenv('AUTH_COOKIE_SECURE', '0') == '1'
PBKDF2_ITERATIONS = 200000


def hash_password(password, iterations=PBKDF2_ITERATIONS):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('utf-8'), iterations)
    return 'pbkdf2_sha256$%d$%s$%s' % (iterations, salt, digest.hex())


def verify_password(password, stored):
    try:
        algo, raw_iterations, salt, expected = (stored or '').split('$', 3)
        iterations = int(raw_iterations)
    except (ValueError, AttributeError):
        return False
    if algo != 'pbkdf2_sha256' or iterations <= 0:
        return False
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('utf-8'), iterations)
    return hmac.compare_digest(digest.hex(), expected)


def public_user(row):
    return {
        'id': int(row['id']),
        'username': row['username'],
        'role': row.get('role') or 'owner',
    }


def authenticate(username, password):
    """返回 (user_row, None) 或 (None, 原因)。"""
    with db.cursor() as cur:
        cur.execute(
            'SELECT id, username, password_hash, role, status'
            ' FROM app_user WHERE username = %s',
            (username,),
        )
        row = cur.fetchone()
    if not row:
        return None, 'nouser'
    if (row.get('status') or 'active') != 'active':
        return None, 'disabled'
    if not verify_password(password, row.get('password_hash')):
        return None, 'badpass'
    with db.cursor() as cur:
        cur.execute('UPDATE app_user SET last_login_at = NOW() WHERE id = %s', (row['id'],))
    return row, None


def create_session(user):
    token = secrets.token_urlsafe(32)
    payload = {
        'uid': int(user['id']),
        'username': user['username'],
        'role': user.get('role') or 'owner',
    }
    redis_client.setex(SESSION_PREFIX + token, SESSION_TTL, json.dumps(payload, ensure_ascii=False))
    return token


def read_session(token):
    if not token:
        return None
    key = SESSION_PREFIX + token
    try:
        raw = redis_client.get(key)
        if not raw:
            return None
        redis_client.expire(key, SESSION_TTL)          # 滑动续期
    except Exception:
        return None                                    # Redis 挂了就当没登录
    try:
        return json.loads(raw)
    except ValueError:
        return None


def drop_session(token):
    if not token:
        return
    try:
        redis_client.delete(SESSION_PREFIX + token)
    except Exception:
        pass


def cookies_from(handler):
    raw = handler.headers.get('Cookie', '') or ''
    result = {}
    for part in raw.split(';'):
        if '=' not in part:
            continue
        name, value = part.split('=', 1)
        result[name.strip()] = value.strip()
    return result


def token_from(handler):
    return cookies_from(handler).get(COOKIE_NAME) or ''


def session_from(handler):
    return read_session(token_from(handler))


def cookie_header(token, max_age=None):
    parts = ['%s=%s' % (COOKIE_NAME, token), 'Path=/', 'HttpOnly', 'SameSite=Lax']
    if COOKIE_SECURE:
        parts.append('Secure')
    parts.append('Max-Age=%d' % (SESSION_TTL if max_age is None else max_age))
    return '; '.join(parts)


def expired_cookie():
    parts = ['%s=' % COOKIE_NAME, 'Path=/', 'HttpOnly', 'SameSite=Lax', 'Max-Age=0']
    if COOKIE_SECURE:
        parts.append('Secure')
    return '; '.join(parts)

def create_user(username, password, role='member'):
    """建号；返回 (user, None) 或 (None, 原因)。用户名重复返回 'exists'。"""
    try:
        with db.cursor() as cur:
            cur.execute('SELECT id FROM app_user WHERE username = %s', (username,))
            if cur.fetchone():
                return None, 'exists'
            cur.execute(
                'INSERT INTO app_user (username, password_hash, role, status)'
                ' VALUES (%s, %s, %s, %s)',
                (username, hash_password(password), role, 'active'),
            )
            cur.execute(
                'SELECT id, username, role FROM app_user WHERE username = %s',
                (username,),
            )
            row = cur.fetchone()
    except Exception as exc:
        if 'uplicate' in str(exc):
            return None, 'exists'
        raise
    if not row:
        return None, 'error'
    return {
        'id': int(row['id']),
        'username': row['username'],
        'role': row.get('role') or role,
    }, None


ROLE_COOKIE_NAME = 'lss_role'


def role_cookie_header(role, max_age=None):
    parts = ['%s=%s' % (ROLE_COOKIE_NAME, role or 'member'), 'Path=/', 'SameSite=Lax']
    if COOKIE_SECURE:
        parts.append('Secure')
    parts.append('Max-Age=%d' % (SESSION_TTL if max_age is None else max_age))
    return '; '.join(parts)


def expired_role_cookie():
    return role_cookie_header('', max_age=0)
