"""登录接口：/api/auth/login | logout | me | check。"""
import sys

from shared import auth
from shared import cache
from shared.httputil import read_json_body, send_json

LOGIN_LIMIT = 20
LOGIN_WINDOW = 300


def _client_ip(handler):
    forwarded = (handler.headers.get('X-Real-IP') or '').strip()
    if forwarded:
        return forwarded
    return handler.client_address[0] if handler.client_address else 'unknown'


def handle_login(handler):
    payload, error = read_json_body(handler)
    if error:
        send_json(handler, 400, {'success': False, 'message': error})
        return
    username = str(payload.get('username') or '').strip()
    password = str(payload.get('password') or '')
    if not username or not password:
        send_json(handler, 400, {'success': False, 'message': '请输入用户名和密码'})
        return
    if len(username) > 64 or len(password) > 200:
        send_json(handler, 400, {'success': False, 'message': '用户名或密码太长'})
        return
    if not cache.allow('lss:login:%s' % _client_ip(handler), LOGIN_LIMIT, LOGIN_WINDOW):
        send_json(handler, 429, {'success': False, 'message': '尝试次数过多，请 5 分钟后再试'})
        return

    try:
        user, reason = auth.authenticate(username, password)
    except Exception as exc:
        sys.stderr.write('login error: %r\n' % (exc,))
        send_json(handler, 500, {'success': False, 'message': '数据库暂时不可用，请稍后再试'})
        return

    if user is None:
        if reason == 'disabled':
            message = '账号已被停用'
        else:
            message = '用户名或密码不正确'
        send_json(handler, 401, {'success': False, 'message': message})
        return

    token = auth.create_session(user)
    send_json(
        handler,
        200,
        {'success': True, 'user': auth.public_user(user)},
        headers=[('Set-Cookie', auth.cookie_header(token))],
    )


def handle_logout(handler):
    token = auth.token_from(handler)
    auth.drop_session(token)
    send_json(
        handler,
        200,
        {'success': True},
        headers=[('Set-Cookie', auth.expired_cookie())],
    )


def handle_me(handler):
    session = auth.session_from(handler)
    if not session:
        send_json(handler, 401, {'success': False, 'message': '未登录', 'auth': True})
        return
    send_json(handler, 200, {'success': True, 'user': session})


def handle_check(handler):
    """给 nginx auth_request 用：只看状态码。"""
    session = auth.session_from(handler)
    if not session:
        send_json(handler, 401, {'ok': False})
        return
    send_json(handler, 200, {'ok': True, 'username': session.get('username')})
