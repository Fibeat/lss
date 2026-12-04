"""Lss 助手服务：独立进程（Python 3.11 + openai-agents），只监听 127.0.0.1。

网关（Lss-api）鉴权后转发 /api/agent/* 到这里，用 AGENT_INTERNAL_TOKEN 做内部认证。
没有配置 AGENT_API_KEY 时，接口返回 503 并给出提示，不影响站点其它功能。
"""
import asyncio
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

APPS = Path('/usr/local/nginx/html/apps')
sys.path.insert(0, str(APPS))

import agent.tools as tools  # noqa: E402

AGENT_API_KEY = os.getenv('AGENT_API_KEY', '').strip()
AGENT_BASE_URL = os.getenv('AGENT_BASE_URL', 'https://api.deepseek.com/v1').strip()
AGENT_MODEL = os.getenv('AGENT_MODEL', 'deepseek-chat').strip()
INTERNAL_TOKEN = os.getenv('AGENT_INTERNAL_TOKEN', '').strip()
HOST = os.getenv('AGENT_HOST', '127.0.0.1')
PORT = int(os.getenv('AGENT_PORT', '8091'))
DATA = APPS / 'agent' / 'data'

INSTRUCTIONS = """你是「Lss」个人站点里的私人助理，服务对象是站点的两位主人（Lss 与 tao）。

规则：
1. 只根据工具返回的数据回答，不要编造照片、日期或心情。
2. 回答用中文，语气温和、简短，像熟人说话，不堆砌排比句。
3. 提到照片时给出标题和日期；没有匹配结果就直说没有。
4. 用户问「最近」「这个月」时默认指最近 30 天，可先调用 media_stats / timeline 确认范围。
5. 不要在回答里暴露数据库、表名、SQL、内部路径或账号 id。
6. 如果工具报错，说明「暂时读不到数据」，不要猜。
"""

_client_ready = False


def _available():
    return bool(AGENT_API_KEY)


def _ensure_client():
    global _client_ready
    if _client_ready:
        return
    from openai import AsyncOpenAI
    from agents import set_default_openai_client

    set_default_openai_client(
        AsyncOpenAI(api_key=AGENT_API_KEY, base_url=AGENT_BASE_URL),
        use_for_tracing=False,
    )
    _client_ready = True


def _build(uid, calls):
    from agents import Agent, function_tool
    from agent.tools import (media_stats, recent_notes, search_media, tag_cloud, timeline)

    def make(name, fn):
        def inner(**kwargs):
            calls.append(name)
            try:
                return fn(uid, **kwargs)
            except Exception as exc:
                return json.dumps({'error': str(exc)[:200]}, ensure_ascii=False)
        inner.__name__ = name
        inner.__doc__ = fn.__doc__
        return inner

    return Agent(
        name='Lss 助手',
        model=AGENT_MODEL,
        instructions=INSTRUCTIONS,
        tools=[
            function_tool(make('search_media', search_media)),
            function_tool(make('recent_notes', recent_notes)),
            function_tool(make('media_stats', media_stats)),
            function_tool(make('timeline', timeline)),
            function_tool(make('tag_cloud', tag_cloud)),
        ],
    )


async def _ask(uid, question):
    from agents import Runner

    _ensure_client()
    calls = []
    agent = _build(uid, calls)
    result = await asyncio.wait_for(Runner.run(agent, question), timeout=110)
    return {
        'answer': (result.final_output or '').strip(),
        'tools': calls,
    }


def _summary():
    path = DATA / 'weekly.md'
    if not path.is_file():
        return {'success': False, 'message': '还没有生成过摘要'}
    text = path.read_text(encoding='utf-8')
    return {'success': True, 'summary': text, 'updated_at': time.strftime(
        '%Y-%m-%d %H:%M', time.localtime(path.stat().st_mtime))}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write('%s - %s\n' % (self.address_string(), fmt % args))

    def _send(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self):
        if not INTERNAL_TOKEN:
            return True
        return self.headers.get('X-Internal-Token', '') == INTERNAL_TOKEN

    def do_GET(self):
        if self.path.startswith('/health'):
            return self._send(200, {
                'ok': True,
                'configured': _available(),
                'model': AGENT_MODEL,
                'base_url': AGENT_BASE_URL,
            })
        if self.path.startswith('/summary'):
            return self._send(200, _summary())
        self._send(404, {'success': False, 'message': 'Not found'})

    def do_POST(self):
        if not self._authorized():
            return self._send(403, {'success': False, 'message': 'forbidden'})
        if not self.path.startswith('/ask'):
            return self._send(404, {'success': False, 'message': 'Not found'})
        try:
            length = int(self.headers.get('Content-Length') or 0)
            payload = json.loads(self.rfile.read(length) or b'{}')
        except Exception:
            return self._send(400, {'success': False, 'message': '请求格式不对'})
        question = str(payload.get('question') or '').strip()[:800]
        try:
            uid = int(payload.get('uid') or 0)
        except (TypeError, ValueError):
            uid = 0
        if not question or not uid:
            return self._send(400, {'success': False, 'message': '缺少问题或用户'})
        if not _available():
            return self._send(503, {
                'success': False,
                'message': '助手还没配置模型：在 /etc/lss.env 填 AGENT_API_KEY 后重启 Lss-agent',
            })
        try:
            result = asyncio.run(_ask(uid, question))
        except asyncio.TimeoutError:
            return self._send(504, {'success': False, 'message': '思考超时了，换个问法试试'})
        except Exception as exc:
            return self._send(502, {'success': False, 'message': '模型调用失败：' + str(exc)[:180]})
        self._send(200, {'success': True, **result})


if __name__ == '__main__':
    DATA.mkdir(parents=True, exist_ok=True)
    print('agent service on %s:%s (configured=%s)' % (HOST, PORT, _available()), flush=True)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
