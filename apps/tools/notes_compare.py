#!/usr/bin/env python3
"""一次性比对笔记两条读取路径：文件（JSON）vs 数据库（note 表）。"""
import sys
from pathlib import Path

APPS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APPS))

from gallery import service  # noqa: E402


def main():
    show = '--show' in sys.argv
    file_notes = service._read_notes()
    db_notes = service._notes_from_db()
    print('文件读取：%d 条' % len(file_notes))
    print('数据库读取：%d 条' % len(db_notes))
    left = [str(n.get('id')) for n in file_notes]
    right = [str(n.get('id')) for n in db_notes]
    if left == right:
        print('结果：一致')
    else:
        print('结果：不一致')
        for index in range(max(len(left), len(right))):
            a = left[index] if index < len(left) else None
            b = right[index] if index < len(right) else None
            if a != b:
                print('#%d 文件=%s 数据库=%s' % (index, a, b))
    if show:
        for index, note in enumerate(db_notes[:3]):
            print('#%d %s %s | %s' % (index, note['id'][:8], note['date'], note['text'][:40]))
    return 0 if left == right else 1


if __name__ == '__main__':
    sys.exit(main())
