"""admin 后台：账号列表、账号详情（仅 owner 角色可用）。

数据来源：
- 成员账号（member）：personal_photo / personal_note（owner_id = uid）
- 主人账号（owner / family）：photo / note（没有 owner 概念，就是 Lss 自己那套）
"""
from urllib.parse import parse_qs, urlparse

from shared import db
from shared.httputil import send_json

OWNER_ROLES = {'owner', 'family'}
APPS = ('gallery', 'gems', 'snow', 'home')


def _session(handler):
    return getattr(handler, 'lss_session', None) or {}


def _role(handler):
    return str(_session(handler).get('role') or '')


def _deny(handler, uid=None):
    """返回 True 表示已经写完 403。owner 看全部，其他人只能看自己。"""
    session = _session(handler)
    role = str(session.get('role') or '')
    if role == 'owner':
        return False
    try:
        if uid is not None and int(session.get('uid') or 0) == int(uid):
            return False
    except (TypeError, ValueError):
        pass
    send_json(handler, 403, {'success': False, 'message': '只有管理员可以访问'})
    return True


def _stamp(value):
    try:
        return value.strftime('%Y-%m-%d %H:%M')
    except Exception:
        return ''


def _counts(cur, uid, role):
    counts = {}
    if role in OWNER_ROLES:
        for app in APPS:
            cur.execute(
                'SELECT COUNT(*) AS c FROM photo WHERE app = %s AND deleted_at IS NULL',
                (app,),
            )
            counts[app] = int((cur.fetchone() or {}).get('c') or 0)
        cur.execute('SELECT COUNT(*) AS c FROM note WHERE deleted_at IS NULL')
        counts['notes'] = int((cur.fetchone() or {}).get('c') or 0)
    else:
        for app in APPS:
            cur.execute(
                'SELECT COUNT(*) AS c FROM personal_photo '
                'WHERE owner_id = %s AND app = %s AND deleted_at IS NULL',
                (uid, app),
            )
            counts[app] = int((cur.fetchone() or {}).get('c') or 0)
        cur.execute(
            'SELECT COUNT(*) AS c FROM personal_note WHERE owner_id = %s AND deleted_at IS NULL',
            (uid,),
        )
        counts['notes'] = int((cur.fetchone() or {}).get('c') or 0)
    return counts


def _user_row(row):
    return {
        'uid': int(row.get('id') or 0),
        'username': str(row.get('username') or ''),
        'role': str(row.get('role') or ''),
        'status': str(row.get('status') or ''),
        'created_at': _stamp(row.get('created_at')),
        'last_login_at': _stamp(row.get('last_login_at')),
    }


def handle_users(handler):
    if _deny(handler):
        return
    try:
        with db.cursor() as cur:
            cur.execute(
                'SELECT id, username, role, status, created_at, last_login_at '
                'FROM app_user ORDER BY id'
            )
            rows = cur.fetchall()
            users = []
            for row in rows:
                user = _user_row(row)
                user.update(_counts(cur, user['uid'], user['role']))
                users.append(user)
    except Exception:
        send_json(handler, 500, {'success': False, 'message': '读取账号列表失败'})
        return
    send_json(handler, 200, users)


def handle_user(handler):
    query = parse_qs(urlparse(handler.path).query)
    try:
        uid = int((query.get('user') or [''])[0])
    except ValueError:
        uid = 0
    if uid <= 0:
        send_json(handler, 400, {'success': False, 'message': '缺少 user 参数'})
        return
    if _deny(handler, uid):
        return
    try:
        with db.cursor() as cur:
            cur.execute(
                'SELECT id, username, role, status, created_at, last_login_at '
                'FROM app_user WHERE id = %s',
                (uid,),
            )
            row = cur.fetchone()
            if not row:
                send_json(handler, 404, {'success': False, 'message': '没有这个账号'})
                return
            user = _user_row(row)
            user.update(_counts(cur, uid, user['role']))
            if user['role'] in OWNER_ROLES:
                cur.execute(
                    'SELECT content, created_at FROM note WHERE deleted_at IS NULL '
                    'ORDER BY sort_order, id LIMIT 5'
                )
            else:
                cur.execute(
                    'SELECT content, note_date FROM personal_note '
                    'WHERE owner_id = %s AND deleted_at IS NULL ORDER BY sort_order, id LIMIT 5',
                    (uid,),
                )
            user['recent_notes'] = [
                {
                    'date': str(item.get('note_date') or _stamp(item.get('created_at')) or ''),
                    'text': str(item.get('content') or ''),
                }
                for item in cur.fetchall()
            ]
    except Exception:
        send_json(handler, 500, {'success': False, 'message': '读取账号信息失败'})
        return
    send_json(handler, 200, user)
