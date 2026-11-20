#!/usr/bin/env python3
"""P6 并跑对比：一次性比较「文件读取」与「数据库读取」的结果。

不需要等线上流量触发，随时可以手动跑：
  /opt/lss-venv/bin/python apps/tools/shadow_compare.py
  /opt/lss-venv/bin/python apps/tools/shadow_compare.py --show   # 同时打印前几条
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

APPS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APPS_DIR))

from gallery import service  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--show', action='store_true', help='打印前 3 条对比')
    args = parser.parse_args()

    print('PHOTO_SOURCE = %s' % service.PHOTO_SOURCE)
    file_photos = service._ordered_photos()
    db_photos = service._ordered_photos_db()
    print('文件读取：%d 条' % len(file_photos))
    print('数据库读取：%d 条' % len(db_photos))
    if args.show:
        for index in range(min(3, len(file_photos), len(db_photos))):
            print('  #%d 文件 name=%r text=%r' % (
                index, file_photos[index].get('name'), file_photos[index].get('text')))
            print('  #%d 数据 name=%r text=%r' % (
                index, db_photos[index].get('name'), db_photos[index].get('text')))

    diffs = service._diff_photos(file_photos, db_photos)
    if diffs:
        print('\n不一致 %d 处：' % len(diffs))
        for line in diffs:
            print('  ' + line)
        sys.exit(1)
    print('\n两条路径结果完全一致。')


if __name__ == '__main__':
    main()
