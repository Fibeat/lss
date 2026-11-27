"""图片派生版本：thumbs/（列表用，宽 480）与 view/（展示用，宽 1400）。

约定：原图 /uploads/gallery/x.jpg 的派生版本放在同目录的
thumbs/x.jpg 与 view/x.jpg；失败绝不影响上传流程。
"""
from pathlib import Path

THUMB_WIDTH = 480
VIEW_WIDTH = 1400
THUMB_QUALITY = 78
VIEW_QUALITY = 82

try:
    from PIL import Image, ImageOps
except Exception:  # Pillow 缺失时安静降级
    Image = None
    ImageOps = None


def variant_path(src_path, kind):
    p = Path(src_path)
    return p.parent / kind / (p.stem + '.jpg')


def make_variants(src_path, force=False):
    """为一张图生成 thumbs/ 与 view/ 两个 jpg 版本，返回新写入的路径列表。"""
    if Image is None:
        return []
    p = Path(src_path)
    if not p.is_file() or p.parent.name in ('thumbs', 'view'):
        return []
    made = []
    for kind, width, quality in (('thumbs', THUMB_WIDTH, THUMB_QUALITY),
                                 ('view', VIEW_WIDTH, VIEW_QUALITY)):
        dest = variant_path(p, kind)
        if not force and dest.is_file() and dest.stat().st_mtime >= p.stat().st_mtime:
            continue
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            with Image.open(p) as img:
                img = ImageOps.exif_transpose(img)
                if img.mode in ('RGBA', 'LA', 'P'):
                    img = img.convert('RGBA')
                    canvas = Image.new('RGB', img.size, (255, 255, 255))
                    canvas.paste(img, mask=img.split()[-1])
                    img = canvas
                elif img.mode != 'RGB':
                    img = img.convert('RGB')
                if img.width > width:
                    height = max(1, round(img.height * width / img.width))
                    img = img.resize((width, height), Image.LANCZOS)
                img.save(dest, 'JPEG', quality=quality, optimize=True, progressive=True)
            made.append(dest)
        except Exception:
            continue
    return made
