#!/usr/bin/env python3
"""P5 对账：数据库 ↔ 磁盘 ↔ HTTP 三边核对。

检查项：
  1. 数据库里的照片，文件是否还在、大小/SHA256 是否一致
  2. 磁盘上的图片，是否都已登记进数据库（孤儿文件）
  3. 数据库里的日记，与 notes.json 是否逐条一致
  4. 抽样（默认全部）访问 url，是否 200 且 Content-Length 与库内一致

用法：
  /opt/lss-venv/bin/python apps/tools/reconcile.py
  /opt/lss-venv/bin/python apps/tools/reconcile.py --sample 5     # 只抽查 5 条 URL
  /opt/lss-venv/bin/python apps/tools/reconcile.py --no-http      # 跳过 URL 检查
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

APPS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APPS_DIR))

from shared import db  # noqa: E402

ROOT = Path('/usr/local/nginx/html')
UPLOADS = ROOT / 'uploads'
GALLERY_DATA = ROOT / 'apps' / 'gallery' / 'data'
APPS = ('gallery', 'snow', 'home', 'gems')
IMAGE_EXT = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp'}
BASE_URL = 'http://10.0.0.2:18080'

problems = []


def fail(message):
    problems.append(message)
    print('  ✗ ' + message)


def read_json_list(path, key):
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError):
        return []
    items = data.get(key) if isinstance(data, dict) else data
    return items if isinstance(items, list) else []


def local_path(row):
    if not row['rel_path'].startswith('uploads/'):
        return GALLERY_DATA / 'photos' / row['filename']
    return ROOT / row['rel_path']


def check_files(photos):
    print('\n[1] 数据库 → 磁盘')
    ok = 0
    for row in photos:
        path = local_path(row)
        if not path.is_file():
            fail('文件不存在：%s（%s）' % (row['rel_path'], row['url']))
            continue
        size = path.stat().st_size
        if size != row['size_bytes']:
            fail('大小不一致：%s 库=%s 盘=%s' % (row['rel_path'], row['size_bytes'], size))
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != row['sha256']:
            fail('SHA256 不一致：%s' % row['rel_path'])
            continue
        ok += 1
    print('  ✓ %d/%d 条文件存在且大小、SHA256 一致' % (ok, len(photos)))


def check_orphans(photos):
    print('\n[2] 磁盘 → 数据库')
    known = {row['rel_path'] for row in photos}
    orphans = 0
    total = 0
    for app in APPS:
        directory = UPLOADS / app
        if not directory.is_dir():
            continue
        for path in directory.iterdir():
            if not path.is_file() or path.suffix.lower() not in IMAGE_EXT:
                continue
            total += 1
            rel = 'uploads/%s/%s' % (app, path.name)
            if rel not in known:
                orphans += 1
                fail('未登记的文件：%s' % rel)
    print('  ✓ 磁盘图片 %d 个，未登记 %d 个' % (total, orphans))


def check_notes(notes):
    print('\n[3] 日记 ↔ notes.json')
    live = {}
    for item in read_json_list(GALLERY_DATA / 'notes.json', 'notes'):
        if isinstance(item, dict) and item.get('id'):
            live[str(item['id'])] = item
    db_by_id = {row['ext_id']: row for row in notes}
    for note_id, item in live.items():
        row = db_by_id.get(note_id)
        if not row:
            fail('日记缺失：%s' % note_id)
            continue
        if row['content'] != str(item.get('text') or ''):
            fail('日记正文不一致：%s' % note_id)
        if row['note_date'] != str(item.get('date') or ''):
            fail('日记日期不一致：%s' % note_id)
    extra = set(db_by_id) - set(live)
    print('  ✓ notes.json %d 条、库内 %d 条，库内多出 %d 条（历史归档）'
          % (len(live), len(db_by_id), len(extra)))


def check_http(photos, sample):
    print('\n[4] HTTP 抽查')
    targets = [row for row in photos]
    if sample and sample < len(targets):
        step = max(1, len(targets) // sample)
        targets = targets[::step][:sample]
    ok = 0
    for row in targets:
        url = BASE_URL + row['url']
        try:
            with urllib.request.urlopen(url, timeout=5) as resp:
                length = resp.headers.get('Content-Length')
                status = resp.status
        except Exception as exc:  # noqa: BLE001
            fail('请求失败：%s（%s）' % (row['url'], exc))
            continue
        if status != 200:
            fail('非 200：%s（%s）' % (row['url'], status))
            continue
        if length and int(length) != row['size_bytes']:
            fail('Content-Length 不一致：%s 库=%s 响应=%s'
                 % (row['url'], row['size_bytes'], length))
            continue
        ok += 1
    print('  ✓ %d/%d 条 URL 返回 200 且长度一致' % (ok, len(targets)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--sample', type=int, default=0, help='HTTP 抽查条数，默认全查')
    parser.add_argument('--no-http', action='store_true', help='跳过 HTTP 检查')
    args = parser.parse_args()

    with db.cursor() as cur:
        cur.execute('SELECT * FROM photo ORDER BY app, sort_order, id')
        photos = list(cur.fetchall())
        cur.execute('SELECT * FROM note ORDER BY id')
        notes = list(cur.fetchall())

    print('库内：photo %d 条、note %d 条' % (len(photos), len(notes)))
    check_files(photos)
    check_orphans(photos)
    check_notes(notes)
    if not args.no_http:
        check_http(photos, args.sample)

    print()
    if problems:
        print('对账未通过，共 %d 个问题：' % len(problems))
        for item in problems:
            print('  - ' + item)
        sys.exit(1)
    print('对账通过：数据库 ↔ 磁盘 ↔ HTTP 三边一致。')


if __name__ == '__main__':
    main()
