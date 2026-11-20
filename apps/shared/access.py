"""按角色控制可见范围。

角色：
    owner / family  -> 完整版（照片、日记、回忆都可见，可增删改）
    member          -> 空框架（接口返回空数据，写操作 403）
    AUTH_MODE=off   -> 视为完整版（开发/回滚时不锁）
"""
import os

from shared import auth
from shared.httputil import send_json

FULL_ROLES = {'owner', 'family'}


def _auth_mode():
    return os.getenv('AUTH_MODE', 'off').strip().lower()


def session_of(handler):
    session = getattr(handler, 'lss_session', None)
    if session is None:
        try:
            session = auth.session_from(handler)
            handler.lss_session = session
        except Exception:
            session = None
    return session


def role_of(handler):
    session = session_of(handler)
    if not isinstance(session, dict):
        return ''
    return str(session.get('role') or '')


def is_full(handler):
    if _auth_mode() == 'off':
        return True
    return role_of(handler) in FULL_ROLES


def guard_write(handler):
    """返回 True 表示已经拦下并写完 403，调用方直接 return。"""
    if is_full(handler):
        return False
    send_json(handler, 403, {
        'success': False,
        'message': '当前账号只能浏览，不能修改内容',
        'guest': True,
    })
    return True


def empty_photos(handler):
    if is_full(handler):
        return False
    send_json(handler, 200, [])
    return True


def empty_object(handler):
    if is_full(handler):
        return False
    send_json(handler, 200, {})
    return True
