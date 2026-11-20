from pathlib import Path
import json

from shared import access
from shared import photodb
from shared.httputil import (
    ALLOWED_EXT,
    list_images,
    read_json_body,
    read_multipart_files,
    save_image_files,
    send_json,
)

ROOT = Path('/usr/local/nginx/html')
UPLOAD_DIR = ROOT / 'uploads' / 'gems'
URL_PREFIX = '/uploads/gems'
ORDER_FILE = UPLOAD_DIR / 'order.json'

PHOTO_EXTRA = {
    'name': '彩宝',
    'title': '彩宝'
}


def _read_order():
    if not ORDER_FILE.exists():
        return []
    try:
        data = json.loads(ORDER_FILE.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError):
        return []
    photos = data.get('photos') if isinstance(data, dict) else data
    return photos if isinstance(photos, list) else []


def _write_order(photos):
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    ORDER_FILE.write_text(
        json.dumps({'photos': photos}, ensure_ascii=False, indent=2),
        encoding='utf-8'
    )


def _ordered_photos():
    ordered = []
    seen = set()
    for item in _read_order():
        filename = item.get('file') if isinstance(item, dict) else str(item)
        if not filename:
            continue
        path = UPLOAD_DIR / filename
        if not path.is_file() or filename in seen:
            continue
        seen.add(filename)
        photo = {
            'name': '彩宝',
            'src': URL_PREFIX + '/' + filename
        }
        photo.update(PHOTO_EXTRA)
        ordered.append(photo)

    extras = list_images(UPLOAD_DIR, URL_PREFIX, PHOTO_EXTRA)
    extras.sort(key=lambda item: item.get('src', ''))
    for item in extras:
        filename = Path(item['src']).name
        if filename in seen or filename == 'order.json':
            continue
        ordered.append(item)
    return ordered


def handle_photos(handler):
    if access.empty_photos(handler):
        return
    send_json(handler, 200, _ordered_photos())


def handle_upload(handler):
    if access.guard_write(handler):
        return
    files, error = read_multipart_files(handler)
    if error:
        send_json(handler, 400, {'success': False, 'message': error})
        return
    uploaded = save_image_files(files or [], UPLOAD_DIR, URL_PREFIX)
    if not uploaded:
        send_json(handler, 400, {'success': False, 'message': '没有可保存的图片'})
        return

    order = _read_order()
    existing = {
        item.get('file') if isinstance(item, dict) else str(item)
        for item in order
    }
    for item in uploaded:
        filename = Path(item['src']).name
        if filename in existing:
            continue
        order.append({
            'file': filename,
            'name': '彩宝'
        })
        existing.add(filename)
        photodb.save('gems', filename, '彩宝')
    _write_order(order)
    send_json(handler, 200, {'success': True, 'files': uploaded})


def handle_delete(handler):
    if access.guard_write(handler):
        return
    data, error = read_json_body(handler)
    if error:
        send_json(handler, 400, {'success': False, 'message': error})
        return
    filename = data.get('file') if isinstance(data, dict) else ''
    if not filename:
        filename = Path(str((data or {}).get('src') or '')).name
    filename = Path(str(filename)).name
    if not filename or filename == 'order.json':
        send_json(handler, 400, {'success': False, 'message': '未指定图片'})
        return
    if Path(filename).suffix.lower() not in ALLOWED_EXT:
        send_json(handler, 400, {'success': False, 'message': '无法删除该文件'})
        return
    upload_root = UPLOAD_DIR.resolve()
    path = (UPLOAD_DIR / filename).resolve()
    if path.parent != upload_root:
        send_json(handler, 400, {'success': False, 'message': '无法删除该文件'})
        return
    if path.is_file():
        path.unlink()
    photodb.soft_delete('gems', filename)
    order = []
    for item in _read_order():
        name = item.get('file') if isinstance(item, dict) else str(item)
        if name != filename:
            order.append(item)
    _write_order(order)
    send_json(handler, 200, {'success': True})
