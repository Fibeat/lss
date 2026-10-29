import hashlib
import json
import shutil
import struct
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from shared.httputil import (
    ALLOWED_EXT,
    list_images,
    read_json_body,
    read_multipart_files,
    save_image_files,
    send_json,
)

ROOT = Path('/usr/local/nginx/html')
UPLOAD_DIR = ROOT / 'uploads' / 'gallery'
URL_PREFIX = '/uploads/gallery'
ORDER_FILE = UPLOAD_DIR / 'order.json'
NOTES_DIR = ROOT / 'apps' / 'gallery' / 'data'
NOTES_FILE = NOTES_DIR / 'notes.json'
NOTES_ARCHIVE = NOTES_DIR / 'notes-archive.json'
NOTES_BACKUP_DIR = NOTES_DIR / 'backups'
PHOTO_BACKUP_DIR = NOTES_DIR / 'photos'
PHOTO_ARCHIVE = NOTES_DIR / 'photos-archive.json'
LOCKED_PHOTOS = {'63a402ff-50e4-48b8-ba3b-ff0087fb8d56.jpg'}
BACKUP_KEEP = 80
IMAGE_TYPES = {
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.png': 'image/png',
    '.gif': 'image/gif',
    '.webp': 'image/webp',
    '.bmp': 'image/bmp',
}

PHOTO_EXTRA = {
    'title': '花好月圆',
    'text': '每一张照片都记住了我们一起走过的那个温柔瞬间。',
    'date': '2026 · 记忆',
    'mood': '永远陪伴',
    'memories': [
        {'date': '2026.09.10', 'text': '和你一起写下第一份回忆'},
        {'date': '以后', 'text': '继续把每一个温柔瞬间记下来'}
    ]
}

PHOTO_CAPTIONS = [
    {'name': '并肩的风', 'text': '风从旁边走过，把这一天轻轻留下。'},
    {'name': '灯下的你', 'text': '灯光落在肩上，像一句还没说完的话。'},
    {'name': '晚风停留', 'text': '晚风没有走远，只是在照片里停了一停。'},
    {'name': '街角温柔', 'text': '街角那一点亮，刚好照见想你的时候。'},
    {'name': '窗边心事', 'text': '靠着窗沿，把心事叠成安静的光。'},
    {'name': '月色入怀', 'text': '月色走进画面，把人都变得柔软。'},
    {'name': '一瞥心动', 'text': '只看了一眼，这一天就有了名字。'},
    {'name': '并肩夜色', 'text': '夜色很长，好在你就在旁边。'},
    {'name': '笑意浅浅', 'text': '那一点笑意，够把日子点亮。'},
    {'name': '路灯与你', 'text': '路灯亮着，你也亮着。'},
    {'name': '温柔片刻', 'text': '把这一小会儿收好，以后还要翻开。'},
    {'name': '晴天记事', 'text': '阳光落下来，像在给今天写信。'},
    {'name': '微光相伴', 'text': '不必很亮，有你在就足够。'},
    {'name': '回眸一瞬', 'text': '回眸的那一下，被相机悄悄记住。'},
    {'name': '心上风景', 'text': '风景很好，更好的是你也在里面。'},
    {'name': '慢行时光', 'text': '走得慢一点，才能把你看清楚。'},
    {'name': '花间留影', 'text': '花开在旁边，人站在故事中间。'},
    {'name': '静夜相看', 'text': '夜里不说话，也觉得很靠近。'},
    {'name': '温暖入镜', 'text': '镜头一开，温暖就自己走了进来。'},
    {'name': '岁岁今日', 'text': '把今天记下，好让以后还能遇见。'},
]


def _jpeg_size(data):
    if not data or data[:2] != b'\xff\xd8':
        return None, None
    i = 2
    while i < len(data) - 8:
        if data[i] != 0xff:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xd8, 0xd9):
            i += 2
            continue
        if marker == 0xda:
            break
        length = struct.unpack('>H', data[i + 2:i + 4])[0]
        if marker in (0xc0, 0xc1, 0xc2, 0xc3) and length >= 7:
            height, width = struct.unpack('>HH', data[i + 5:i + 9])
            return width, height
        i += 2 + length
    return None, None


def _caption_for_image(data, used_names=None):
    used_names = used_names or set()
    width, height = _jpeg_size(data)
    pool = list(PHOTO_CAPTIONS)
    if width and height:
        if width > height * 1.12:
            pool = [item for item in PHOTO_CAPTIONS if '街' in item['name'] or '风' in item['name'] or '路' in item['name']] or pool
        elif height > width * 1.12:
            pool = [item for item in PHOTO_CAPTIONS if '你' in item['name'] or '灯' in item['name'] or '窗' in item['name'] or '月' in item['name']] or pool
    seed = int(hashlib.md5(data[:8192] + data[-8192:]).hexdigest()[:12], 16)
    for step in range(len(PHOTO_CAPTIONS)):
        item = PHOTO_CAPTIONS[(seed + step) % len(PHOTO_CAPTIONS)]
        if item['name'] not in used_names:
            return dict(item)
    item = pool[seed % len(pool)]
    return dict(item)


def _bad_name(name):
    value = str(name or '')
    if not value.strip():
        return True
    if '\ufffd' in value or '�' in value:
        return True
    if any(ord(ch) < 32 for ch in value):
        return True
    has_cjk = any('\u4e00' <= ch <= '\u9fff' for ch in value)
    if not has_cjk and ('_' in value or value.lower().startswith('img') or value.isdigit()):
        return True
    return False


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
    ORDER_FILE.write_text(
        json.dumps({'photos': photos}, ensure_ascii=False, indent=2),
        encoding='utf-8'
    )


def _safe_photo_name(name):
    filename = Path(str(name or '')).name
    if not filename or filename == 'order.json':
        return None
    if Path(filename).suffix.lower() not in ALLOWED_EXT:
        return None
    return filename


def _backup_photo(src, filename):
    filename = _safe_photo_name(filename)
    if not filename:
        return False
    src = Path(src)
    if not src.is_file():
        return False
    PHOTO_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    dest = PHOTO_BACKUP_DIR / filename
    if dest.is_file() and dest.stat().st_size == src.stat().st_size:
        return True
    try:
        shutil.copy2(src, dest)
        return True
    except OSError:
        return False


def _seed_photo_backups():
    if not UPLOAD_DIR.exists():
        return
    for path in UPLOAD_DIR.iterdir():
        filename = _safe_photo_name(path.name)
        if filename:
            _backup_photo(path, filename)


def _read_photo_archive():
    return _read_json_list(PHOTO_ARCHIVE, 'photos')


def _write_photo_archive(photos):
    NOTES_DIR.mkdir(parents=True, exist_ok=True)
    PHOTO_ARCHIVE.write_text(
        json.dumps({'photos': photos}, ensure_ascii=False, indent=2),
        encoding='utf-8'
    )


def _hidden_photos():
    live = set()
    if UPLOAD_DIR.exists():
        for path in UPLOAD_DIR.iterdir():
            name = _safe_photo_name(path.name)
            if name:
                live.add(name)
    hidden = []
    for item in _read_photo_archive():
        filename = _safe_photo_name(item.get('file') if isinstance(item, dict) else item)
        if not filename or filename in live:
            continue
        backup = PHOTO_BACKUP_DIR / filename
        if not backup.is_file():
            continue
        hidden.append({
            'file': filename,
            'name': str(item.get('name') or '相册照片'),
            'text': str(item.get('text') or ''),
            'deletedAt': str(item.get('deletedAt') or ''),
            'src': '/api/gallery/photos/backup?file=' + filename
        })
    return hidden


def _send_backup_image(handler, path):
    data = path.read_bytes()
    content_type = IMAGE_TYPES.get(path.suffix.lower(), 'application/octet-stream')
    handler.send_response(200)
    handler.send_header('Content-Type', content_type)
    handler.send_header('Cache-Control', 'private, no-store')
    handler.send_header('Content-Length', str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


def _ordered_photos():
    ordered = []
    seen = set()
    used_names = set()
    dirty = False
    order = _read_order()
    for index, item in enumerate(order):
        filename = item.get('file') if isinstance(item, dict) else str(item)
        if not filename:
            continue
        path = UPLOAD_DIR / filename
        if not path.is_file() or filename in seen:
            continue
        seen.add(filename)
        name = item.get('name') if isinstance(item, dict) else path.stem
        text = item.get('text') if isinstance(item, dict) else ''
        if _bad_name(name):
            caption = _caption_for_image(path.read_bytes(), used_names)
            name = caption['name']
            text = caption['text']
            if isinstance(order[index], dict):
                order[index]['name'] = name
                order[index]['text'] = text
                dirty = True
        elif not str(text or '').strip():
            text = PHOTO_EXTRA['text']
        used_names.add(name)
        photo = {
            'name': name,
            'src': URL_PREFIX + '/' + filename
        }
        photo.update(PHOTO_EXTRA)
        photo['title'] = name
        photo['text'] = text or PHOTO_EXTRA['text']
        ordered.append(photo)
    if dirty:
        _write_order(order)

    extras = list_images(UPLOAD_DIR, URL_PREFIX, PHOTO_EXTRA)
    extras.sort(key=lambda item: item.get('src', ''))
    for item in extras:
        filename = Path(item['src']).name
        if filename in seen:
            continue
        ordered.append(item)
    return ordered


def _read_json_list(path, key):
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError):
        return []
    items = data.get(key) if isinstance(data, dict) else data
    return items if isinstance(items, list) else []


def _read_notes():
    return _read_json_list(NOTES_FILE, 'notes')


def _read_archive():
    return _read_json_list(NOTES_ARCHIVE, 'notes')


def _snapshot_notes():
    NOTES_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    if not NOTES_FILE.exists():
        return
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    target = NOTES_BACKUP_DIR / ('notes-' + stamp + '.json')
    try:
        target.write_bytes(NOTES_FILE.read_bytes())
    except OSError:
        return
    backups = sorted(NOTES_BACKUP_DIR.glob('notes-*.json'))
    extra = len(backups) - BACKUP_KEEP
    if extra > 0:
        for old in backups[:extra]:
            try:
                old.unlink()
            except OSError:
                pass


def _archive_notes(items, deleted=False):
    NOTES_DIR.mkdir(parents=True, exist_ok=True)
    archive = _read_archive()
    by_id = {}
    for item in archive:
        note_id = str(item.get('id') or '')
        if note_id:
            by_id[note_id] = item
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    for item in items:
        if not isinstance(item, dict):
            continue
        note_id = str(item.get('id') or '')
        if not note_id:
            continue
        stored = dict(by_id.get(note_id) or {})
        stored.update({
            'id': note_id,
            'date': str(item.get('date') or stored.get('date') or ''),
            'text': str(item.get('text') or stored.get('text') or '')
        })
        if not stored.get('savedAt'):
            stored['savedAt'] = now
        stored['deleted'] = bool(deleted)
        if deleted:
            stored['deletedAt'] = now
        else:
            stored.pop('deletedAt', None)
        by_id[note_id] = stored
    archive = list(by_id.values())
    archive.sort(key=lambda item: str(item.get('savedAt') or ''), reverse=True)
    NOTES_ARCHIVE.write_text(
        json.dumps({'notes': archive}, ensure_ascii=False, indent=2),
        encoding='utf-8'
    )


def _write_notes(notes):
    NOTES_DIR.mkdir(parents=True, exist_ok=True)
    _snapshot_notes()
    NOTES_FILE.write_text(
        json.dumps({'notes': notes}, ensure_ascii=False, indent=2),
        encoding='utf-8'
    )
    _snapshot_notes()
    _archive_notes([item for item in notes if isinstance(item, dict)], deleted=False)


def _hidden_archive(notes):
    live_ids = {str(item.get('id') or '') for item in notes}
    hidden = []
    for item in _read_archive():
        note_id = str(item.get('id') or '')
        if not note_id or note_id in live_ids:
            continue
        if not str(item.get('text') or '').strip():
            continue
        hidden.append(item)
    return hidden


def handle_notes_get(handler):
    notes = _read_notes()
    if notes and not _read_archive():
        _archive_notes(notes, deleted=False)
    send_json(handler, 200, notes)


def handle_notes_archive(handler):
    send_json(handler, 200, _hidden_archive(_read_notes()))


def handle_notes_post(handler):
    payload, error = read_json_body(handler)
    if error:
        send_json(handler, 400, {'success': False, 'message': error})
        return
    notes = _read_notes()
    action = str(payload.get('action') or 'add').strip()
    if action == 'remove':
        note_id = str(payload.get('id') or '')
        removed = [item for item in notes if str(item.get('id')) == note_id]
        _archive_notes(removed, deleted=True)
        notes = [item for item in notes if str(item.get('id')) != note_id]
        _write_notes(notes)
        send_json(handler, 200, {
            'success': True,
            'notes': notes,
            'archive': _hidden_archive(notes)
        })
        return
    if action == 'restore':
        note_id = str(payload.get('id') or '')
        found = None
        for item in _read_archive():
            if str(item.get('id')) == note_id:
                found = item
                break
        if not found or not str(found.get('text') or '').strip():
            send_json(handler, 404, {'success': False, 'message': '备份里没有这条日记'})
            return
        notes = [item for item in notes if str(item.get('id')) != note_id]
        notes.insert(0, {
            'id': str(found.get('id')),
            'date': str(found.get('date') or '今天')[:32],
            'text': str(found.get('text'))
        })
        _write_notes(notes)
        send_json(handler, 200, {
            'success': True,
            'notes': notes,
            'archive': _hidden_archive(notes)
        })
        return
    text = str(payload.get('text') or '').strip()
    if not text:
        send_json(handler, 400, {'success': False, 'message': '请写下今天的日常'})
        return
    if len(text) > 2000:
        send_json(handler, 400, {'success': False, 'message': '文字太长了'})
        return
    date = str(payload.get('date') or '').strip() or '今天'
    note = {
        'id': uuid.uuid4().hex,
        'date': date[:32],
        'text': text
    }
    notes.insert(0, note)
    notes = notes[:200]
    _write_notes(notes)
    send_json(handler, 200, {
        'success': True,
        'notes': notes,
        'archive': _hidden_archive(notes)
    })


def handle_photos(handler):
    _seed_photo_backups()
    send_json(handler, 200, _ordered_photos())


def handle_photos_archive(handler):
    send_json(handler, 200, _hidden_photos())


def handle_photo_backup(handler):
    query = parse_qs(urlparse(handler.path).query)
    filename = _safe_photo_name((query.get('file') or [''])[0])
    hidden = {item['file'] for item in _hidden_photos()}
    if not filename or filename not in hidden:
        send_json(handler, 404, {'success': False, 'message': '备份里没有这张照片'})
        return
    path = (PHOTO_BACKUP_DIR / filename).resolve()
    if path.parent != PHOTO_BACKUP_DIR.resolve() or not path.is_file():
        send_json(handler, 404, {'success': False, 'message': '备份里没有这张照片'})
        return
    _send_backup_image(handler, path)


def handle_photo_delete(handler):
    data, error = read_json_body(handler)
    if error:
        send_json(handler, 400, {'success': False, 'message': error})
        return
    filename = _safe_photo_name((data or {}).get('file') or Path(str((data or {}).get('src') or '')).name)
    if not filename:
        send_json(handler, 400, {'success': False, 'message': '未指定图片'})
        return
    if filename in LOCKED_PHOTOS:
        send_json(handler, 403, {'success': False, 'message': '「湖边的她」不能删除'})
        return
    live = (UPLOAD_DIR / filename).resolve()
    if live.parent != UPLOAD_DIR.resolve():
        send_json(handler, 400, {'success': False, 'message': '无法删除该文件'})
        return
    meta = {'file': filename, 'name': '相册照片', 'text': PHOTO_EXTRA['text']}
    for item in _read_order():
        name = item.get('file') if isinstance(item, dict) else str(item)
        if name == filename:
            if isinstance(item, dict):
                meta['name'] = str(item.get('name') or meta['name'])
                meta['text'] = str(item.get('text') or meta['text'])
            break
    if live.is_file():
        _backup_photo(live, filename)
    backup = PHOTO_BACKUP_DIR / filename
    if not backup.is_file():
        send_json(handler, 404, {'success': False, 'message': '找不到这张照片'})
        return
    archive = [item for item in _read_photo_archive() if _safe_photo_name((item or {}).get('file')) != filename]
    meta['deletedAt'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    archive.insert(0, meta)
    _write_photo_archive(archive)
    if live.is_file():
        live.unlink()
    order = []
    for item in _read_order():
        name = item.get('file') if isinstance(item, dict) else str(item)
        if name != filename:
            order.append(item)
    _write_order(order)
    send_json(handler, 200, {'success': True, 'photos': _ordered_photos()})


def handle_photo_restore(handler):
    data, error = read_json_body(handler)
    if error:
        send_json(handler, 400, {'success': False, 'message': error})
        return
    filename = _safe_photo_name((data or {}).get('file'))
    if not filename:
        send_json(handler, 400, {'success': False, 'message': '未指定图片'})
        return
    backup = (PHOTO_BACKUP_DIR / filename).resolve()
    if backup.parent != PHOTO_BACKUP_DIR.resolve() or not backup.is_file():
        send_json(handler, 404, {'success': False, 'message': '备份里没有这张照片'})
        return
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    dest = UPLOAD_DIR / filename
    try:
        shutil.copy2(backup, dest)
    except OSError:
        send_json(handler, 500, {'success': False, 'message': '放回失败'})
        return
    found = None
    archive = []
    for item in _read_photo_archive():
        name = _safe_photo_name((item or {}).get('file'))
        if name == filename:
            found = item
        else:
            archive.append(item)
    _write_photo_archive(archive)
    order = _read_order()
    existing = {
        item.get('file') if isinstance(item, dict) else str(item)
        for item in order
    }
    if filename not in existing:
        order.append({
            'file': filename,
            'name': str((found or {}).get('name') or '相册照片'),
            'text': str((found or {}).get('text') or PHOTO_EXTRA['text'])
        })
        _write_order(order)
    send_json(handler, 200, {
        'success': True,
        'photos': _ordered_photos(),
        'archive': _hidden_photos()
    })


def handle_upload(handler):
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
    used_names = {
        item.get('name')
        for item in order
        if isinstance(item, dict) and item.get('name')
    }
    named_files = []
    for item in uploaded:
        filename = Path(item['src']).name
        if filename in existing:
            continue
        saved_path = Path(item.get('saved') or (UPLOAD_DIR / filename))
        data = saved_path.read_bytes() if saved_path.is_file() else b''
        caption = _caption_for_image(data, used_names)
        used_names.add(caption['name'])
        order.append({
            'file': filename,
            'name': caption['name'],
            'text': caption['text']
        })
        existing.add(filename)
        named_files.append({
            'name': caption['name'],
            'src': item['src'],
            'text': caption['text']
        })
        _backup_photo(saved_path, filename)
    _write_order(order)
    send_json(handler, 200, {'success': True, 'files': named_files})
