"""视频：分片上传 + 队列转码（HLS）+ 播放信息。

客户端流程：
  POST /api/video/init      {name, size, title}      -> {upload_id, chunk_size}
  PUT  /api/video/chunk?upload_id=X&index=N          (原始字节)  -> {received}
  POST /api/video/complete  {upload_id}              -> {id, status}

转码由 tools/video_worker.py 在独立进程里完成，本文件只入队。
"""
import json
import os
import uuid
from datetime import datetime
from pathlib import Path

from shared import auth, cache, db
from shared.httputil import read_json_body, send_json

ROOT = Path('/usr/local/nginx/html')
UPLOAD_ROOT = ROOT / 'uploads' / 'video'
TMP_DIR = UPLOAD_ROOT / '.tmp'
CHUNK_SIZE = 4 * 1024 * 1024
MAX_VIDEO_BYTES = 3 * 1024 * 1024 * 1024
MAX_TITLE = 120
VIDEO_EXT = {
    '.mp4': 'video/mp4',
    '.m4v': 'video/mp4',
    '.mov': 'video/quicktime',
    '.webm': 'video/webm',
    '.mkv': 'video/x-matroska',
    '.avi': 'video/x-msvideo',
}
QUEUE_KEY = 'lss:video:jobs'
META_PREFIX = 'lss:upload:'
META_TTL = 24 * 3600


def _session(handler):
    session = getattr(handler, 'lss_session', None)
    if session is None:
        session = auth.session_from(handler) or {}
    return session or {}


def _uid(handler):
    try:
        return int(_session(handler).get('uid') or 0)
    except (TypeError, ValueError):
        return 0


def _role(handler):
    return str(_session(handler).get('role') or '')


def _target(handler):
    uid = _uid(handler)
    if _role(handler) == 'owner':
        qs = getattr(handler, 'path', '') or ''
        if 'user=' in qs:
            try:
                return int(qs.split('user=')[-1].split('&')[0])
            except ValueError:
                pass
    return uid


def _deny(handler, status=403, message='没有权限'):
    send_json(handler, status, {'success': False, 'message': message})
    return True


def _clean_title(value):
    return str(value or '').strip()[:MAX_TITLE]


def _meta_key(upload_id):
    return META_PREFIX + upload_id


def _load_meta(upload_id):
    raw = cache.get_json(_meta_key(upload_id))
    return raw if isinstance(raw, dict) else None


def _part_path(upload_id):
    return TMP_DIR / (upload_id + '.part')


def _video_url(uid, folder):
    return '/uploads/video/u%d/%s' % (uid, folder)


def handle_init(handler):
    uid = _uid(handler)
    if not uid:
        return _deny(handler, 401, '请先登录')
    payload, error = read_json_body(handler)
    if error:
        return _deny(handler, 400, error)
    payload = payload or {}
    name = str(payload.get('name') or '')[-255:]
    try:
        size = int(payload.get('size') or 0)
    except (TypeError, ValueError):
        size = 0
    ext = os.path.splitext(name)[1].lower()
    if ext not in VIDEO_EXT:
        return _deny(handler, 400, '只支持 mp4 / mov / m4v / webm / mkv / avi')
    if size <= 0:
        return _deny(handler, 400, '文件为空')
    if size > MAX_VIDEO_BYTES:
        return _deny(handler, 400, '单个视频不能超过 3GB')
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    upload_id = uuid.uuid4().hex
    path = _part_path(upload_id)
    path.write_bytes(b'')
    meta = {
        'uid': uid,
        'name': name,
        'ext': ext,
        'size': size,
        'title': _clean_title(payload.get('title') or os.path.splitext(name)[0]),
        'received': 0,
    }
    cache.set_json(_meta_key(upload_id), meta, META_TTL)
    send_json(handler, 200, {
        'success': True,
        'upload_id': upload_id,
        'chunk_size': CHUNK_SIZE,
    })


def _read_raw_body(handler):
    try:
        length = int(handler.headers.get('Content-Length') or 0)
    except ValueError:
        length = 0
    if length <= 0:
        return 0
    remaining = length
    with _part_path(handler._upload_id).open('ab') as fh:
        while remaining > 0:
            block = handler.rfile.read(min(1024 * 1024, remaining))
            if not block:
                break
            fh.write(block)
            remaining -= len(block)
    return length - remaining


def handle_chunk(handler):
    from urllib.parse import parse_qs, urlparse

    uid = _uid(handler)
    if not uid:
        return _deny(handler, 401, '请先登录')
    qs = parse_qs(urlparse(getattr(handler, 'path', '')).query)
    upload_id = (qs.get('upload_id') or [''])[0]
    if not upload_id.isalnum():
        return _deny(handler, 400, '上传会话无效')
    meta = _load_meta(upload_id)
    if not meta or int(meta.get('uid') or 0) != uid:
        return _deny(handler, 404, '上传会话已过期，请重新上传')
    handler._upload_id = upload_id
    written = _read_raw_body(handler)
    meta['received'] = int(meta.get('received') or 0) + written
    cache.set_json(_meta_key(upload_id), meta, META_TTL)
    send_json(handler, 200, {'success': True, 'received': meta['received']})


def handle_complete(handler):
    uid = _uid(handler)
    if not uid:
        return _deny(handler, 401, '请先登录')
    payload, error = read_json_body(handler)
    if error:
        return _deny(handler, 400, error)
    upload_id = str((payload or {}).get('upload_id') or '')
    meta = _load_meta(upload_id)
    if not meta or int(meta.get('uid') or 0) != uid:
        return _deny(handler, 404, '上传会话已过期，请重新上传')
    part = _part_path(upload_id)
    if not part.is_file():
        return _deny(handler, 404, '上传文件不存在')
    received = part.stat().st_size
    expected = int(meta.get('size') or 0)
    if expected and abs(received - expected) > max(1024 * 1024, expected * 0.02):
        return _deny(handler, 400, '文件不完整，请重新上传')

    folder = uuid.uuid4().hex
    dest_dir = UPLOAD_ROOT / ('u%d' % uid) / folder
    dest_dir.mkdir(parents=True, exist_ok=True)
    filename = folder + meta['ext']
    dest = dest_dir / filename
    try:
        os.replace(str(part), str(dest))
    except OSError:
        return _deny(handler, 500, '保存失败')

    title = _clean_title((payload or {}).get('title') or meta.get('title'))
    url = _video_url(uid, folder + '/' + filename)
    rel = 'uploads/video/u%d/%s/%s' % (uid, folder, filename)
    with db.cursor() as cur:
        cur.execute(
            'INSERT INTO video (owner_id, filename, rel_path, url, title, size_bytes, status) '
            'VALUES (%s, %s, %s, %s, %s, %s, %s)',
            (uid, filename, rel, url, title, received, 'processing'),
        )
        video_id = cur.lastrowid
        cur.execute(
            'INSERT INTO media (owner_id, source, source_id, kind, app, filename, url, title, '
            'captured_at, status) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) '
            'ON DUPLICATE KEY UPDATE url = VALUES(url), title = VALUES(title)',
            (uid, 'video', video_id, 'video', 'video', filename, url, title,
             datetime.now(), 'processing'),
        )
    cache.delete(_meta_key(upload_id))
    _enqueue(video_id)
    send_json(handler, 200, {'success': True, 'id': video_id, 'status': 'processing'})


def _enqueue(video_id):
    try:
        cache.r.lpush(QUEUE_KEY, str(video_id))
    except Exception:
        pass


def _rows(uid):
    with db.cursor() as cur:
        cur.execute(
            'SELECT id, url, title, filename, size_bytes, duration, poster, hls_path, '
            'status, error, created_at FROM video '
            'WHERE owner_id = %s AND deleted_at IS NULL ORDER BY id DESC LIMIT 200',
            (uid,),
        )
        return cur.fetchall() or []


def _item(row):
    play = row['hls_path'] or row['url']
    return {
        'id': row['id'],
        'title': row['title'] or os.path.splitext(row['filename'] or '')[0],
        'url': row['url'],
        'play': play,
        'poster': row['poster'],
        'duration': float(row['duration']) if row['duration'] is not None else None,
        'size': int(row['size_bytes'] or 0),
        'status': row['status'],
        'error': row['error'],
        'created_at': row['created_at'].strftime('%Y-%m-%d %H:%M') if row['created_at'] else '',
    }


def handle_list(handler):
    uid = _target(handler)
    if not uid:
        return _deny(handler, 401, '请先登录')
    items = [_item(row) for row in _rows(uid)]
    send_json(handler, 200, items)


def handle_get(handler):
    from urllib.parse import parse_qs, urlparse

    uid = _uid(handler)
    qs = parse_qs(urlparse(getattr(handler, 'path', '')).query)
    try:
        video_id = int((qs.get('id') or ['0'])[0])
    except ValueError:
        video_id = 0
    with db.cursor() as cur:
        cur.execute(
            'SELECT id, owner_id, url, title, filename, size_bytes, duration, poster, '
            'hls_path, status, error, created_at FROM video WHERE id = %s AND deleted_at IS NULL',
            (video_id,),
        )
        row = cur.fetchone()
    if not row:
        return _deny(handler, 404, '视频不存在')
    if _role(handler) != 'owner' and int(row['owner_id']) != uid:
        return _deny(handler, 403, '没有权限')
    send_json(handler, 200, _item(row))


def handle_delete(handler):
    uid = _uid(handler)
    payload, error = read_json_body(handler)
    if error:
        return _deny(handler, 400, error)
    try:
        video_id = int((payload or {}).get('id') or 0)
    except (TypeError, ValueError):
        video_id = 0
    if not video_id:
        return _deny(handler, 400, '缺少 id')
    with db.cursor() as cur:
        cur.execute('SELECT owner_id FROM video WHERE id = %s', (video_id,))
        row = cur.fetchone()
        if not row:
            return _deny(handler, 404, '视频不存在')
        if _role(handler) != 'owner' and int(row['owner_id']) != uid:
            return _deny(handler, 403, '没有权限')
        cur.execute('UPDATE video SET deleted_at = NOW() WHERE id = %s', (video_id,))
        cur.execute(
            "UPDATE media SET deleted_at = NOW() WHERE source = 'video' AND source_id = %s",
            (video_id,),
        )
    send_json(handler, 200, {'success': True})
