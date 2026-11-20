#!/usr/bin/env python3
"""P5：把站点现有的图片文件与 JSON 数据导入 MySQL。

数据源（全部只读，不改动线上任何文件）：
  /usr/local/nginx/html/uploads/{gallery,snow,home,gems}/   图片本体
  /usr/local/nginx/html/uploads/{gallery,gems}/order.json   标题、文案、排序
  /usr/local/nginx/html/apps/gallery/data/notes.json        日记（在用的）
  /usr/local/nginx/html/apps/gallery/data/notes-archive.json 日记全量（含已删）
  /usr/local/nginx/html/apps/gallery/data/photos-archive.json 已删照片
  /usr/local/nginx/html/apps/gallery/data/photos/           已删照片的备份文件

幂等：photo 以 rel_path 为唯一键、note 以 ext_id 为唯一键，
重复执行只更新、不会产生重复行，可以反复跑。

用法：
  /opt/lss-venv/bin/python apps/tools/import_uploads.py --dry-run   # 只看计划
  /opt/lss-venv/bin/python apps/tools/import_uploads.py             # 真正写入
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from datetime import datetime
from pathlib import Path

APPS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APPS_DIR))

from shared import db  # noqa: E402

ROOT = Path('/usr/local/nginx/html')
UPLOADS = ROOT / 'uploads'
GALLERY_DATA = ROOT / 'apps' / 'gallery' / 'data'
PHOTO_BACKUP_DIR = GALLERY_DATA / 'photos'

APPS = ('gallery', 'snow', 'home', 'gems')

IMAGE_MIME = {
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.png': 'image/png',
    '.gif': 'image/gif',
    '.webp': 'image/webp',
    '.bmp': 'image/bmp',
}

PHOTO_SQL = """
INSERT INTO photo
  (app, filename, rel_path, url, title, caption, sort_order,
   mime, size_bytes, sha256, width, height, uploaded_at, deleted_at)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON DUPLICATE KEY UPDATE
  app = VALUES(app), filename = VALUES(filename), url = VALUES(url),
  title = VALUES(title), caption = VALUES(caption), sort_order = VALUES(sort_order),
  mime = VALUES(mime), size_bytes = VALUES(size_bytes), sha256 = VALUES(sha256),
  width = VALUES(width), height = VALUES(height),
  uploaded_at = VALUES(uploaded_at), deleted_at = VALUES(deleted_at)
"""

NOTE_SQL = """
INSERT INTO note (ext_id, note_date, content, saved_at, deleted_at)
VALUES (%s, %s, %s, %s, %s)
ON DUPLICATE KEY UPDATE
  note_date = VALUES(note_date), content = VALUES(content),
  saved_at = VALUES(saved_at), deleted_at = VALUES(deleted_at)
"""


# ---------- 图片尺寸（不依赖 Pillow） ----------

def _jpeg_size(data):
    i, n = 2, len(data)
    while i + 9 < n:
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        seg_len = struct.unpack('>H', data[i + 2:i + 4])[0]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack('>HH', data[i + 5:i + 9])
            return int(width), int(height)
        i += 2 + seg_len
    return None, None


def _webp_size(data):
    chunk = data[12:16]
    if chunk == b'VP8 ' and len(data) >= 30:
        width, height = struct.unpack('<HH', data[26:30])
        return width & 0x3FFF, height & 0x3FFF
    if chunk == b'VP8L' and len(data) >= 25:
        bits = int.from_bytes(data[21:25], 'little')
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if chunk == b'VP8X' and len(data) >= 30:
        width = int.from_bytes(data[24:27], 'little') + 1
        height = int.from_bytes(data[27:30], 'little') + 1
        return width, height
    return None, None


def image_size(data):
    try:
        if data[:8] == b'\x89PNG\r\n\x1a\n':
            width, height = struct.unpack('>II', data[16:24])
            return int(width), int(height)
        if data[:6] in (b'GIF87a', b'GIF89a'):
            width, height = struct.unpack('<HH', data[6:10])
            return int(width), int(height)
        if data[:2] == b'BM':
            width, height = struct.unpack('<ii', data[18:26])
            return abs(int(width)), abs(int(height))
        if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
            return _webp_size(data)
        if data[:2] == b'\xff\xd8':
            return _jpeg_size(data)
    except (struct.error, ValueError, IndexError):
        pass
    return None, None


# ---------- 读 JSON 数据源 ----------

def read_json_list(path, key):
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError):
        return []
    items = data.get(key) if isinstance(data, dict) else data
    return items if isinstance(items, list) else []


def read_order(path):
    """order.json → {文件名: {title, caption, sort}}，顺序 10/20/30…"""
    result = {}
    for index, item in enumerate(read_json_list(path, 'photos')):
        if isinstance(item, dict):
            filename = str(item.get('file') or '')
            title = str(item.get('name') or '')
            caption = str(item.get('text') or '')
        else:
            filename = str(item or '')
            title = Path(filename).stem if filename else ''
            caption = ''
        if not filename:
            continue
        result[filename] = {
            'title': title,
            'caption': caption,
            'sort': (index + 1) * 10,
        }
    return result


def parse_dt(value):
    text = str(value or '').strip()
    if not text:
        return None
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S', '%Y-%m-%d'):
        try:
            return datetime.strptime(text[:19], fmt)
        except ValueError:
            continue
    return None


# ---------- 组装行 ----------

def make_photo_row(app, path, rel_path, url, meta, deleted_at=None):
    data = path.read_bytes()
    width, height = image_size(data)
    stat = path.stat()
    return {
        'app': app,
        'filename': path.name,
        'rel_path': rel_path,
        'url': url,
        'title': str(meta.get('title') or path.stem)[:128],
        'caption': str(meta.get('caption') or '')[:512],
        'sort_order': int(meta.get('sort') or 0),
        'mime': IMAGE_MIME.get(path.suffix.lower()),
        'size_bytes': stat.st_size,
        'sha256': hashlib.sha256(data).hexdigest(),
        'width': width,
        'height': height,
        'uploaded_at': datetime.fromtimestamp(stat.st_mtime),
        'deleted_at': deleted_at,
    }


def collect_photos():
    rows = []
    for app in APPS:
        directory = UPLOADS / app
        if not directory.is_dir():
            continue
        order = read_order(directory / 'order.json')
        extras = []
        for path in sorted(directory.iterdir()):
            if not path.is_file() or path.suffix.lower() not in IMAGE_MIME:
                continue
            if path.name in order:
                meta = order[path.name]
            else:
                extras.append(path)
                continue
            rows.append(make_photo_row(
                app, path,
                rel_path='uploads/%s/%s' % (app, path.name),
                url='/uploads/%s/%s' % (app, path.name),
                meta=meta,
            ))
        for index, path in enumerate(extras):
            rows.append(make_photo_row(
                app, path,
                rel_path='uploads/%s/%s' % (app, path.name),
                url='/uploads/%s/%s' % (app, path.name),
                meta={'title': path.stem, 'caption': '', 'sort': 1000 + index},
            ))

    for item in read_json_list(GALLERY_DATA / 'photos-archive.json', 'photos'):
        if not isinstance(item, dict):
            continue
        filename = Path(str(item.get('file') or '')).name
        path = PHOTO_BACKUP_DIR / filename
        if not filename or not path.is_file():
            continue
        rows.append(make_photo_row(
            'gallery', path,
            rel_path='apps/gallery/data/photos/%s' % filename,
            url='/api/gallery/photos/backup?file=%s' % filename,
            meta={'title': str(item.get('name') or ''), 'caption': str(item.get('text') or ''), 'sort': 0},
            deleted_at=parse_dt(item.get('deletedAt')),
        ))
    return rows


def collect_notes():
    by_id = {}
    for path in (GALLERY_DATA / 'notes-archive.json', GALLERY_DATA / 'notes.json'):
        for item in read_json_list(path, 'notes'):
            if not isinstance(item, dict):
                continue
            note_id = str(item.get('id') or '')
            if not note_id:
                continue
            row = by_id.setdefault(note_id, {
                'ext_id': note_id,
                'note_date': '',
                'content': '',
                'saved_at': None,
                'deleted_at': None,
            })
            row['content'] = str(item.get('text') or row['content'])
            row['note_date'] = str(item.get('date') or row['note_date'])[:32]
            row['saved_at'] = parse_dt(item.get('savedAt')) or row['saved_at']
            deleted_at = parse_dt(item.get('deletedAt'))
            if item.get('deleted') and deleted_at:
                row['deleted_at'] = deleted_at
    return list(by_id.values())


# ---------- 主流程 ----------

def as_tuple(row, fields):
    return tuple(row[field] for field in fields)


PHOTO_FIELDS = ('app', 'filename', 'rel_path', 'url', 'title', 'caption', 'sort_order',
                'mime', 'size_bytes', 'sha256', 'width', 'height', 'uploaded_at', 'deleted_at')
NOTE_FIELDS = ('ext_id', 'note_date', 'content', 'saved_at', 'deleted_at')


def summarize(photos, notes):
    print('照片：%d 条' % len(photos))
    per_app = {}
    for row in photos:
        per_app.setdefault(row['app'], [0, 0])
        per_app[row['app']][0] += 1
        if row['deleted_at']:
            per_app[row['app']][1] += 1
    for app in sorted(per_app):
        total, deleted = per_app[app]
        print('  %-8s %2d 张（已删 %d）' % (app, total, deleted))
    missing = [row['rel_path'] for row in photos if not row['width']]
    if missing:
        print('  ⚠ 未能读出宽高：%s' % ', '.join(missing))
    print('日记：%d 条（已删 %d）' % (
        len(notes), sum(1 for row in notes if row['deleted_at'])))


def show(photos, notes):
    print('\n--- 照片明细 ---')
    for row in photos:
        print('  %-8s %-46s 标题=%-10s 排序=%-5s %sx%s %s' % (
            row['app'], row['rel_path'][-46:], row['title'] or '-',
            row['sort_order'], row['width'], row['height'],
            row['uploaded_at'].strftime('%Y-%m-%d %H:%M')))
    print('\n--- 日记明细 ---')
    for row in notes:
        print('  %s %s %s…' % (
            row['ext_id'], row['note_date'],
            row['content'].replace('\n', ' ')[:36]))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--dry-run', action='store_true', help='只打印计划，不写库')
    parser.add_argument('--verbose', action='store_true', help='打印每一行明细')
    args = parser.parse_args()

    photos = collect_photos()
    notes = collect_notes()
    summarize(photos, notes)
    if args.verbose or args.dry_run:
        show(photos, notes)

    if args.dry_run:
        print('\n[dry-run] 未写入数据库。去掉 --dry-run 即执行导入。')
        return

    with db.cursor() as cur:
        cur.executemany(PHOTO_SQL, [as_tuple(row, PHOTO_FIELDS) for row in photos])
        cur.executemany(NOTE_SQL, [as_tuple(row, NOTE_FIELDS) for row in notes])
    print('\n已写入：photo %d 条、note %d 条' % (len(photos), len(notes)))

    with db.cursor() as cur:
        cur.execute('SELECT COUNT(*) AS total, COUNT(deleted_at) AS deleted FROM photo')
        photo_stat = cur.fetchone()
        cur.execute('SELECT COUNT(*) AS total, COUNT(deleted_at) AS deleted FROM note')
        note_stat = cur.fetchone()
    print('库内：photo %s 条（已删 %s）、note %s 条（已删 %s）' % (
        photo_stat['total'], photo_stat['deleted'],
        note_stat['total'], note_stat['deleted']))


if __name__ == '__main__':
    main()
