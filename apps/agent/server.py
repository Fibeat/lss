"""Lss 助手服务：独立进程（Python 3.11 + openai-agents），只监听 127.0.0.1。

网关（Lss-api）鉴权后转发 /api/agent/* 到这里，用 AGENT_INTERNAL_TOKEN 做内部认证。
没有配置 AGENT_API_KEY 时接口返回 503，不影响站点其它功能。

两个关键约束：
1. 工具函数必须用「显式参数」定义，不能写成 **kwargs —— SDK 要用签名生成 strict JSON schema。
2. 不能每次请求 `asyncio.run()`：openai 的 AsyncClient 绑定在事件循环上，第二次调用会
   `Event loop is closed`。这里常驻一个事件循环线程，请求用 run_coroutine_threadsafe 投递，
   并且每次请求单独建 AsyncOpenAI 客户端、用完关闭。
当前用户 uid 通过 contextvar 传入，每次请求互不影响。
"""
import asyncio
import json
import os
import sys
import threading
import time
from contextvars import ContextVar
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

APPS = Path('/usr/local/nginx/html/apps')
sys.path.insert(0, str(APPS))

import agent.tools as store  # noqa: E402

AGENT_API_KEY = os.getenv('AGENT_API_KEY', '').strip()
AGENT_BASE_URL = os.getenv('AGENT_BASE_URL', 'https://api.deepseek.com/v1').strip()
AGENT_MODEL = os.getenv('AGENT_MODEL', 'deepseek-chat').strip()
INTERNAL_TOKEN = os.getenv('AGENT_INTERNAL_TOKEN', '').strip()
HOST = os.getenv('AGENT_HOST', '127.0.0.1')
PORT = int(os.getenv('AGENT_PORT', '8091'))
DATA = APPS / 'agent' / 'data'

_UID = ContextVar('lss_uid', default=0)
_CALLS = ContextVar('lss_calls', default=None)

INSTRUCTIONS = """你是「Lss」个人站点里的私人助理，服务对象是站点的两位主人（Lss 与 tao）。

规则：
1. 只根据工具返回的数据回答，不要编造照片、日期或心情。
2. 回答用中文，语气温和、简短，像熟人说话。
3. 提到照片时给出标题和日期；没有匹配结果就直说没有。
4. 用户问「最近」「这个月」时默认指最近 30 天，可先调用 media_stats 或 timeline 确认范围。
5. 不要在回答里暴露数据库、表名、SQL、内部路径或账号 id。
6. 如果工具报错，说明「暂时读不到数据」，不要猜。
"""

_tools = None
_loop = None
_loop_lock = threading.Lock()


def _available():
    return bool(AGENT_API_KEY)


def get_loop():
    """常驻事件循环：所有模型调用都投递到这里，避免「Event loop is closed」。"""
    global _loop
    if _loop is not None:
        return _loop
    with _loop_lock:
        if _loop is None:
            loop = asyncio.new_event_loop()
            thread = threading.Thread(target=loop.run_forever, name='agent-loop', daemon=True)
            thread.start()
            _loop = loop
    return _loop


def _record(name):
    calls = _CALLS.get()
    if calls is not None:
        calls.append(name)


def _dump(value):
    return json.dumps(value, ensure_ascii=False)


# ---- 工具：显式参数（SDK 需要生成 strict schema） ----

def build_tools():
    global _tools
    if _tools is not None:
        return _tools

    from agents import function_tool

    @function_tool
    def search_media(keyword: str = '', kind: str = '', limit: int = 10) -> str:
        """搜索照片和视频。keyword 是关键词，可为空；kind 填 photo 或 video，留空表示全部；limit 是最多条数。"""
        _record('search_media')
        try:
            return store.search_media(_UID.get(), keyword, kind, limit)
        except Exception as exc:
            return _dump({'error': str(exc)[:200]})

    @function_tool
    def recent_notes(days: int = 14, limit: int = 10) -> str:
        """读取最近的日记，days 是往前多少天，limit 是最多条数。"""
        _record('recent_notes')
        try:
            return store.recent_notes(_UID.get(), days, limit)
        except Exception as exc:
            return _dump({'error': str(exc)[:200]})

    @function_tool
    def media_stats() -> str:
        """按类型和应用统计素材数量、最早和最晚时间，以及日记总数。"""
        _record('media_stats')
        try:
            return store.media_stats(_UID.get())
        except Exception as exc:
            return _dump({'error': str(exc)[:200]})

    @function_tool
    def timeline(month: str = '') -> str:
        """按月统计每天上传了多少项，month 形如 2026-12，留空表示本月。"""
        _record('timeline')
        try:
            return store.timeline(_UID.get(), month)
        except Exception as exc:
            return _dump({'error': str(exc)[:200]})

    @function_tool
    def tag_cloud(limit: int = 20) -> str:
        """最常用的标签及使用次数。"""
        _record('tag_cloud')
        try:
            return store.tag_cloud(_UID.get(), limit)
        except Exception as exc:
            return _dump({'error': str(exc)[:200]})

    _tools = [search_media, recent_notes, media_stats, timeline, tag_cloud]
    return _tools


async def _ask(uid, question):
    from agents import Agent, OpenAIChatCompletionsModel, Runner, set_tracing_disabled
    from openai import AsyncOpenAI

    set_tracing_disabled(True)
    calls = []
    _UID.set(uid)
    _CALLS.set(calls)
    client = AsyncOpenAI(api_key=AGENT_API_KEY, base_url=AGENT_BASE_URL, timeout=90, max_retries=0)
    try:
        model = OpenAIChatCompletionsModel(model=AGENT_MODEL, openai_client=client)
        agent = Agent(name='Lss 助手', model=model,
                      instructions=INSTRUCTIONS, tools=build_tools())
        result = await asyncio.wait_for(Runner.run(agent, question), timeout=110)
        return {'answer': (result.final_output or '').strip(), 'tools': calls}
    finally:
        try:
            await client.close()
        except Exception:
            pass


def ask_sync(uid, question):
    future = asyncio.run_coroutine_threadsafe(_ask(uid, question), get_loop())
    return future.result(timeout=115)


def _summary():
    path = DATA / 'weekly.md'
    if not path.is_file():
        return {'success': False, 'message': '还没有生成过摘要'}
    text = path.read_text(encoding='utf-8')
    return {'success': True, 'summary': text,
            'updated_at': time.strftime('%Y-%m-%d %H:%M', time.localtime(path.stat().st_mtime))}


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
            return self._send(200, {'ok': True, 'configured': _available(),
                                    'model': AGENT_MODEL, 'base_url': AGENT_BASE_URL})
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
            return self._send(503, {'success': False,
                                    'message': '助手还没配置模型：在 /etc/lss.env 填 AGENT_API_KEY 后重启 Lss-agent'})
        try:
            result = ask_sync(uid, question)
        except asyncio.TimeoutError:
            return self._send(504, {'success': False, 'message': '思考超时了，换个问法试试'})
        except Exception as exc:
            return self._send(502, {'success': False, 'message': '模型调用失败：' + str(exc)[:300]})
        self._send(200, {'success': True, **result})


if __name__ == '__main__':
    DATA.mkdir(parents=True, exist_ok=True)
    get_loop()
    print('agent service on %s:%s (configured=%s)' % (HOST, PORT, _available()), flush=True)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
