#!/usr/bin/env python3
"""给已有图片补生成 thumbs/ 与 view/ 派生版本，可重复执行。"""
import sys
from pathlib import Path

ROOT = Path('/usr/local/nginx/html')
sys.path.insert(0, str(ROOT / 'apps'))

from shared.imaging import make_variants  # noqa: E402

IMAGES = ('.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp')
APPS = ('gallery', 'gems', 'home', 'snow')


def human(n):
    return '%.1fKB' % (n / 1024.0) if n < 1024 * 1024 else '%.1fMB' % (n / 1048576.0)


def main():
    total = 0
    touched = 0
    bytes_in = 0
    bytes_out = 0
    for app in APPS:
        base = ROOT / 'uploads' / app
        if not base.is_dir():
            continue
        for path in sorted(base.rglob('*')):
            if not path.is_file() or path.suffix.lower() not in IMAGES:
                continue
            if path.parent.name in ('thumbs', 'view'):
                continue
            total += 1
            bytes_in += path.stat().st_size
            made = make_variants(path)
            if made:
                touched += 1
            for dest in made:
                bytes_out += dest.stat().st_size
    print('原图 %d 张（%s），本次生成 %d 张，派生体积 %s'
          % (total, human(bytes_in), touched, human(bytes_out)))

    samples = []
    for app in APPS:
        thumbs = ROOT / 'uploads' / app / 'thumbs'
        if thumbs.is_dir():
            samples.extend(sorted(thumbs.glob('*.jpg'))[:1] + sorted(thumbs.glob('*.jpg'))[-1:])
    for sample in samples[:6]:
        src = sample.parent.parent / (sample.stem + '.jpg')
        if src.is_file():
            print('  %-46s %8s  ← 原图 %8s'
                  % (sample.relative_to(ROOT / 'uploads'), human(sample.stat().st_size),
                     human(src.stat().st_size)))


if __name__ == '__main__':
    main()
