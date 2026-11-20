"""照片元数据写库（P7）：gallery/gems/home/snow 共用。

设计原则：
- 只在 PHOTO_SOURCE=db 时生效，切回 file 后行为与改造前完全一致；
- 所有函数自己吞异常并写日志，绝不因为写库失败影响上传/删除的响应；
- 以 (app, filename) 定位行，rel_path/url 统一按 /uploads/<app>/<filename> 生成。
"""
import hashlib
import os
from datetime import datetime
from pathlib import Path

from shared import db

ROOT = Path('/usr/local/nginx/html')
LOG = Path(os.getenv('PHOTO_SHADOW_LOG', '/var/log/lss/photo-shadow.log'))
MIME = {
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.png': 'image/png',
    '.gif': 'image/gif',
    '.webp': 'image/webp',
    '.bmp': 'image/bmp',
}


def _log(message):
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open('a', encoding='utf-8') as fh:
            fh.write('[%s] P7 %s\n' % (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), message))
    except OSError:
        pass


def enabled():
    return os.getenv('PHOTO_SOURCE', 'file').strip().lower() == 'db'


def _mime(filename):
    return MIME.get(Path(filename).suffix.lower()) or 'application/octet-stream'


def _next_sort(app):
    with db.cursor() as cur:
        cur.execute('SELECT COALESCE(MAX(sort_order), 0) AS m FROM photo WHERE app = %s', (app,))
        row = cur.fetchone() or {}
        return int(row.get('m') or 0) + 10


def save(app, filename, title, caption=''):
    """文件已落盘后登记/更新一行（按 filename 幂等）。"""
    if not enabled():
        return
    try:
        path = ROOT / 'uploads' / app / filename
        rel_path = 'uploads/%s/%s' % (app, filename)
        url = '/uploads/%s/%s' % (app, filename)
        digest = ''
        size = 0
        uploaded_at = datetime.now().replace(microsecond=0)
        if path.is_file():
            data = path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            size = len(data)
            uploaded_at = datetime.fromtimestamp(path.stat().st_mtime)
        sort_order = _next_sort(app)
        with db.cursor() as cur:
            cur.execute(
                'INSERT INTO photo (app, filename, rel_path, url, title, caption, sort_order,'
                ' mime, size_bytes, sha256, width, height, uploaded_at, deleted_at)'
                ' VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,NULL)'
                ' ON DUPLICATE KEY UPDATE rel_path=VALUES(rel_path), url=VALUES(url),'
                ' title=VALUES(title), caption=VALUES(caption), mime=VALUES(mime),'
                ' size_bytes=VALUES(size_bytes), sha256=VALUES(sha256),'
                ' uploaded_at=VALUES(uploaded_at), deleted_at=NULL',
                (app, filename, rel_path, url, title, caption, sort_order, _mime(filename),
                 size, digest, 0, 0, uploaded_at),
            )
        _log('新增 %s/%s' % (app, filename))
    except Exception as exc:
        _log('新增失败 %s/%s：%r' % (app, filename, exc))


def soft_delete(app, filename):
    if not enabled():
        return
    try:
        with db.cursor() as cur:
            cur.execute(
                'UPDATE photo SET deleted_at = NOW() WHERE app = %s AND filename = %s',
                (app, filename),
            )
            affected = cur.rowcount
        _log('软删 %s/%s 行数=%s' % (app, filename, affected))
    except Exception as exc:
        _log('软删失败 %s/%s：%r' % (app, filename, exc))


def replace_single(app, filename, title):
    """home/snow 只有一张图：上传新图后把同 app 的其他行软删。"""
    if not enabled():
        return
    try:
        with db.cursor() as cur:
            cur.execute(
                'UPDATE photo SET deleted_at = NOW()'
                ' WHERE app = %s AND filename <> %s AND deleted_at IS NULL',
                (app, filename),
            )
            affected = cur.rowcount
        _log('替换 %s → %s，软删旧行 %s' % (app, filename, affected))
    except Exception as exc:
        _log('替换失败 %s/%s：%r' % (app, filename, exc))
    save(app, filename, title)
