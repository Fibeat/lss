"""网关侧代理：/api/agent/* 转发给 127.0.0.1:8091 的 Lss-agent（Python 3.11）。"""
import json
import os
import urllib.error
import urllib.request

from shared.httputil import read_json_body, send_json

AGENT_URL = os.getenv('AGENT_URL', 'http://127.0.0.1:8091').rstrip('/')
TOKEN = os.getenv('AGENT_INTERNAL_TOKEN', '')


def _forward(path, payload=None, method='GET', timeout=120):
    body = json.dumps(payload, ensure_ascii=False).encode('utf-8') if payload is not None else None
    headers = {'Content-Type': 'application/json'}
    if TOKEN:
        headers['X-Internal-Token'] = TOKEN
    request = urllib.request.Request(AGENT_URL + path, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read() or b'{}')
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read() or b'{}')
        except Exception:
            return exc.code, {'success': False, 'message': '助手返回了无法解析的内容'}
    except Exception:
        return 503, {'success': False,
                     'message': '助手服务没在运行：systemctl status Lss-agent'}


def _uid(handler):
    session = getattr(handler, 'lss_session', None) or {}
    try:
        return int(session.get('uid') or 0)
    except (TypeError, ValueError):
        return 0


def handle_ask(handler):
    payload, error = read_json_body(handler)
    if error:
        send_json(handler, 400, {'success': False, 'message': error})
        return
    question = str((payload or {}).get('question') or '').strip()
    if not question:
        send_json(handler, 400, {'success': False, 'message': '请先写下问题'})
        return
    uid = _uid(handler)
    status, data = _forward('/ask', {'question': question, 'uid': uid}, 'POST')
    send_json(handler, status, data)


def handle_health(handler):
    status, data = _forward('/health', timeout=5)
    send_json(handler, 200, {'success': status == 200, 'agent': data})


def handle_summary(handler):
    status, data = _forward('/summary', timeout=10)
    send_json(handler, status, data)
