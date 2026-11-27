import json
import uuid
from email import message_from_bytes
from pathlib import Path

MAX_UPLOAD_BYTES = 50 * 1024 * 1024
ALLOWED_EXT = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp'}


def read_json_body(handler, max_bytes=200000):
    try:
        length = int(handler.headers.get('Content-Length', '0') or 0)
    except ValueError:
        return None, 'Invalid content length'
    if length <= 0:
        return {}, None
    if length > max_bytes:
        return None, '内容过长'
    raw = handler.rfile.read(length)
    try:
        data = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, 'JSON 无效'
    if not isinstance(data, dict):
        return None, '需要对象格式'
    return data, None


def send_json(handler, status, payload, headers=None):
    content = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    handler.send_response(status)
    handler.send_header('Content-Type', 'application/json; charset=utf-8')
    handler.send_header('Cache-Control', 'no-store')
    for name, value in headers or ():
        handler.send_header(name, value)
    handler.send_header('Content-Length', str(len(content)))
    handler.end_headers()
    handler.wfile.write(content)


def read_multipart_files(handler):
    content_type = handler.headers.get('Content-Type', '')
    if 'multipart/form-data' not in content_type.lower():
        return None, 'Expected multipart/form-data'
    try:
        length = int(handler.headers.get('Content-Length', '0'))
    except ValueError:
        return None, 'Invalid content length'
    if length <= 0:
        return None, 'Empty body'
    if length > MAX_UPLOAD_BYTES:
        return None, '一次上传不能超过 50MB，请分批上传'
    body = handler.rfile.read(length)
    header = ('Content-Type: %s\r\nMIME-Version: 1.0\r\n\r\n' % content_type).encode('utf-8')
    msg = message_from_bytes(header + body)
    files = []
    if not msg.is_multipart():
        return [], None
    parts = msg.get_payload()
    if not isinstance(parts, list):
        parts = [msg]
    for part in parts:
        filename = part.get_filename()
        if not filename:
            continue
        payload = part.get_payload(decode=True) or b''
        files.append({'filename': Path(filename).name, 'data': payload})
    return files, None


def save_image_files(files, upload_dir, url_prefix):
    upload_dir = Path(upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    saved = []
    for item in files:
        ext = Path(item['filename']).suffix.lower()
        if ext not in ALLOWED_EXT:
            continue
        if not item['data']:
            continue
        safe_name = str(uuid.uuid4()) + ext
        dest = upload_dir / safe_name
        dest.write_bytes(item['data'])
        try:
            import shared.imaging as imaging
            imaging.make_variants(dest)
        except Exception:
            pass
        saved.append({
            'name': item['filename'],
            'src': url_prefix.rstrip('/') + '/' + safe_name,
            'saved': str(dest)
        })
    return saved


def list_images(upload_dir, url_prefix, extra=None):
    extra = extra or {}
    upload_dir = Path(upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    files = [p for p in upload_dir.iterdir() if p.is_file() and p.suffix.lower() in ALLOWED_EXT]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    photos = []
    for path in files:
        item = {
            'name': path.stem,
            'src': url_prefix.rstrip('/') + '/' + path.name
        }
        item.update(extra)
        photos.append(item)
    return photos
