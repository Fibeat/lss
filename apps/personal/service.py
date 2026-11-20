"""成员（member）账号的相册与日记：每个账号只看自己的数据。

数据全部走 MySQL（photo / note 带 owner_id），图片文件放
uploads/gallery/u<uid>/，URL 前缀 /uploads/gallery/u<uid>。
Lss 等 owner 角色的接口仍由 gallery/service.py 处理；owner 想查某个成员，
可在调用时带 ?user=<uid>。
"""
import hashlib
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from shared import db
from shared.httputil import (
    ALLOWED_EXT,
    read_json_body,
    read_multipart_files,
    save_image_files,
    send_json,
)

ROOT = Path('/usr/local/nginx/html')
UPLOAD_ROOT = ROOT / 'uploads' / 'gallery'

DEFAULT_TEXT = '把今天记下，好让以后还能遇见。'
MAX_TEXT = 2000
MAX_NOTES = 200


# ---------- 身份 ----------

def _session(handler):
    return getattr(handler, 'lss_session', None) or {}


def _target_uid(handler):
    """当前操作的数据归属：本人；owner 可以带 ?user=<uid> 查别人。"""
    session = _session(handler)
    uid = int(session.get('uid') or 0)
    if str(session.get('role') or '') == 'owner':
        query = parse_qs(urlparse(handler.path).query)
        try:
            want = int((query.get('user') or [''])[0])
        except ValueError:
            want = 0
        if want > 0:
            return want
    return uid


def _photo_dir(uid):
    return UPLOAD_ROOT / ('u%d' % uid)


def _photo_prefix(uid):
    return '/uploads/gallery/u%d' % uid


def _safe_name(name):
    name = Path(str(name or '')).name
    if not name or Path(name).suffix.lower() not in ALLOWED_EXT:
        return ''
    return name


# ---------- 照片 ----------

def _photo_rows(uid):
    sql = (
        'SELECT filename, url, title, caption, uploaded_at '
        'FROM personal_photo WHERE owner_id = %s AND app = %s AND deleted_at IS NULL '
        'ORDER BY sort_order, id'
    )
    with db.cursor() as cur:
        cur.execute(sql, (uid, 'gallery'))
        return cur.fetchall()


def _photo_item(row):
    title = str(row.get('title') or '').strip()
    name = title or Path(str(row.get('filename') or '')).stem
    uploaded = row.get('uploaded_at')
    if isinstance(uploaded, datetime):
        date = uploaded.strftime('%Y.%m.%d')
    else:
        date = '记录'
    return {
        'name': name,
        'src': row.get('url') or '',
        'title': name,
        'text': str(row.get('caption') or '').strip() or DEFAULT_TEXT,
        'date': date,
        'mood': '',
        'memories': [],
    }


def handle_photos(handler):
    uid = _target_uid(handler)
    if uid <= 0:
        send_json(handler, 401, {'success': False, 'message': '请先登录'})
        return
    try:
        photos = [_photo_item(row) for row in _photo_rows(uid)]
    except Exception:
        send_json(handler, 500, {'success': False, 'message': '读取相册失败'})
        return
    send_json(handler, 200, photos)


def handle_upload(handler):
    uid = _target_uid(handler)
    if uid <= 0:
        send_json(handler, 401, {'success': False, 'message': '请先登录'})
        return
    files, error = read_multipart_files(handler)
    if error:
        send_json(handler, 400, {'success': False, 'message': error})
        return
    if not files:
        send_json(handler, 400, {'success': False, 'message': '没有收到文件'})
        return
    saved = save_image_files(files, _photo_dir(uid), _photo_prefix(uid))
    if not saved:
        send_json(handler, 400, {'success': False, 'message': '只支持 jpg/png/gif/webp/bmp'})
        return
    try:
        with db.cursor() as cur:
            cur.execute(
                'SELECT COALESCE(MAX(sort_order), 0) AS m FROM personal_photo WHERE owner_id = %s',
                (uid,),
            )
            row = cur.fetchone() or {}
            order = int(row.get('m') or 0)
            for item in saved:
                path = Path(item['saved'])
                data = path.read_bytes()
                order += 10
                cur.execute(
                    'INSERT INTO personal_photo (owner_id, app, filename, rel_path, url, title, caption, '
                    'sort_order, mime, size_bytes, sha256) '
                    'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
                    (
                        uid,
                        'gallery',
                        path.name,
                        'uploads/gallery/u%d/%s' % (uid, path.name),
                        item['src'],
                        '照片',
                        '',
                        order,
                        '',
                        len(data),
                        hashlib.sha256(data).hexdigest(),
                    ),
                )
    except Exception:
        send_json(handler, 500, {'success': False, 'message': '上传成功但登记失败'})
        return
    send_json(handler, 200, {'success': True, 'saved': len(saved)})


def handle_photo_delete(handler):
    uid = _target_uid(handler)
    if uid <= 0:
        send_json(handler, 401, {'success': False, 'message': '请先登录'})
        return
    payload, error = read_json_body(handler)
    if error:
        send_json(handler, 400, {'success': False, 'message': error})
        return
    filename = _safe_name(payload.get('file'))
    if not filename:
        send_json(handler, 400, {'success': False, 'message': '参数不对'})
        return
    with db.cursor() as cur:
        cur.execute(
            'UPDATE personal_photo SET deleted_at = NOW() '
            'WHERE owner_id = %s AND app = %s AND filename = %s AND deleted_at IS NULL',
            (uid, 'gallery', filename),
        )
        changed = cur.rowcount
    if not changed:
        send_json(handler, 404, {'success': False, 'message': '没有这张照片'})
        return
    send_json(handler, 200, {'success': True})


def _photo_archive_items(uid):
    sql = (
        'SELECT filename, url, title, caption, deleted_at FROM personal_photo '
        'WHERE owner_id = %s AND app = %s AND deleted_at IS NOT NULL '
        'ORDER BY deleted_at DESC'
    )
    with db.cursor() as cur:
        cur.execute(sql, (uid, 'gallery'))
        rows = cur.fetchall()
    items = []
    for row in rows:
        deleted = row.get('deleted_at')
        items.append({
            'file': str(row.get('filename') or ''),
            'name': str(row.get('title') or '').strip() or Path(str(row.get('filename') or '')).stem,
            'src': row.get('url') or '',
            'deletedAt': deleted.strftime('%Y-%m-%d %H:%M:%S') if isinstance(deleted, datetime) else '',
            'text': str(row.get('caption') or '').strip() or DEFAULT_TEXT,
        })
    return items


def handle_photos_archive(handler):
    uid = _target_uid(handler)
    if uid <= 0:
        send_json(handler, 401, {'success': False, 'message': '请先登录'})
        return
    send_json(handler, 200, _photo_archive_items(uid))


def handle_photo_restore(handler):
    uid = _target_uid(handler)
    if uid <= 0:
        send_json(handler, 401, {'success': False, 'message': '请先登录'})
        return
    payload, error = read_json_body(handler)
    if error:
        send_json(handler, 400, {'success': False, 'message': error})
        return
    filename = _safe_name(payload.get('file'))
    with db.cursor() as cur:
        cur.execute(
            'UPDATE personal_photo SET deleted_at = NULL '
            'WHERE owner_id = %s AND app = %s AND filename = %s',
            (uid, 'gallery', filename),
        )
        changed = cur.rowcount
    if not changed:
        send_json(handler, 404, {'success': False, 'message': '没有这张照片'})
        return
    # 前端 restorePhoto() 用返回的 archive 直接重画
    send_json(handler, 200, {'success': True, 'archive': _photo_archive_items(uid)})


# ---------- 日记 ----------

def _note_rows(uid, deleted=False):
    sql = (
        'SELECT ext_id, note_date, content, saved_at, deleted_at FROM personal_note '
        'WHERE owner_id = %s AND deleted_at IS ' + ('NOT NULL' if deleted else 'NULL') +
        ' ORDER BY sort_order, id'
    )
    with db.cursor() as cur:
        cur.execute(sql, (uid,))
        return cur.fetchall()


def _note_items(uid):
    return [
        {
            'id': str(row.get('ext_id') or ''),
            'date': str(row.get('note_date') or '今天'),
            'text': str(row.get('content') or ''),
        }
        for row in _note_rows(uid)
    ]


def _archive_items(uid):
    items = []
    for row in _note_rows(uid, deleted=True):
        items.append({
            'id': str(row.get('ext_id') or ''),
            'date': str(row.get('note_date') or '今天'),
            'text': str(row.get('content') or ''),
        })
    return items


def handle_notes_get(handler):
    uid = _target_uid(handler)
    if uid <= 0:
        send_json(handler, 401, {'success': False, 'message': '请先登录'})
        return
    send_json(handler, 200, _note_items(uid))


def handle_notes_archive(handler):
    uid = _target_uid(handler)
    if uid <= 0:
        send_json(handler, 401, {'success': False, 'message': '请先登录'})
        return
    send_json(handler, 200, _archive_items(uid))


def _next_note_sort(cur, uid, top=True):
    cur.execute(
        'SELECT COALESCE(%s(sort_order), 0) AS m FROM personal_note WHERE owner_id = %%s'
        % ('MIN' if top else 'MAX'),
        (uid,),
    )
    row = cur.fetchone() or {}
    value = int(row.get('m') or 0)
    return value - 10 if top else value + 10


def handle_notes_post(handler):
    uid = _target_uid(handler)
    if uid <= 0:
        send_json(handler, 401, {'success': False, 'message': '请先登录'})
        return
    payload, error = read_json_body(handler)
    if error:
        send_json(handler, 400, {'success': False, 'message': error})
        return
    action = str(payload.get('action') or 'add').strip()

    if action in ('remove', 'restore'):
        note_id = str(payload.get('id') or '').strip()
        if not note_id:
            send_json(handler, 400, {'success': False, 'message': '参数不对'})
            return
        with db.cursor() as cur:
            if action == 'remove':
                cur.execute(
                    'UPDATE personal_note SET deleted_at = NOW() WHERE owner_id = %s AND ext_id = %s',
                    (uid, note_id),
                )
            else:
                cur.execute(
                    'UPDATE personal_note SET deleted_at = NULL, sort_order = %s '
                    'WHERE owner_id = %s AND ext_id = %s',
                    (_next_note_sort(cur, uid, top=True), uid, note_id),
                )
            if not cur.rowcount:
                send_json(handler, 404, {'success': False, 'message': '没有这条日记'})
                return
        send_json(handler, 200, {
            'success': True,
            'notes': _note_items(uid),
            'archive': _archive_items(uid),
        })
        return

    text = str(payload.get('text') or '').strip()
    if not text:
        send_json(handler, 400, {'success': False, 'message': '请写下今天的日常'})
        return
    if len(text) > MAX_TEXT:
        send_json(handler, 400, {'success': False, 'message': '文字太长了'})
        return
    date = str(payload.get('date') or '').strip() or '今天'
    if len(_note_items(uid)) >= MAX_NOTES:
        send_json(handler, 400, {'success': False, 'message': '日记太多了，先删几条吧'})
        return
    with db.cursor() as cur:
        cur.execute(
            'INSERT INTO personal_note (owner_id, ext_id, note_date, content, sort_order) '
            'VALUES (%s, %s, %s, %s, %s)',
            (uid, uuid.uuid4().hex, date[:32], text, _next_note_sort(cur, uid, top=True)),
        )
    send_json(handler, 200, {
        'success': True,
        'notes': _note_items(uid),
        'archive': _archive_items(uid),
    })


# ---------- 单图页面：snow / home（每个账号一张背景） ----------

SINGLE_APP_TITLES = {'snow': '雪', 'home': '月亮'}


def _app_dir(app, uid):
    return ROOT / 'uploads' / app / ('u%d' % uid)


def _app_prefix(app, uid):
    return '/uploads/%s/u%d' % (app, uid)


def _single_image(uid, app):
    with db.cursor() as cur:
        cur.execute(
            'SELECT filename, url FROM personal_photo '
            'WHERE owner_id = %s AND app = %s AND deleted_at IS NULL '
            'ORDER BY sort_order, id LIMIT 1',
            (uid, app),
        )
        row = cur.fetchone() or {}
    src = str(row.get('url') or '')
    if not src:
        return {}
    return {'name': str(row.get('filename') or ''), 'src': src, 'url': src}


def _handle_single_get(handler, app):
    uid = _target_uid(handler)
    if uid <= 0:
        send_json(handler, 401, {'success': False, 'message': '请先登录'})
        return
    try:
        payload = _single_image(uid, app)
    except Exception:
        send_json(handler, 500, {'success': False, 'message': '读取背景失败'})
        return
    send_json(handler, 200, payload)


def _handle_single_upload(handler, app):
    uid = _target_uid(handler)
    if uid <= 0:
        send_json(handler, 401, {'success': False, 'message': '请先登录'})
        return
    files, error = read_multipart_files(handler)
    if error:
        send_json(handler, 400, {'success': False, 'message': error})
        return
    if not files:
        send_json(handler, 400, {'success': False, 'message': '没有收到文件'})
        return
    saved = save_image_files(files, _app_dir(app, uid), _app_prefix(app, uid))
    if not saved:
        send_json(handler, 400, {'success': False, 'message': '只支持 jpg/png/gif/webp/bmp'})
        return
    item = saved[0]
    path = Path(item['saved'])
    data = path.read_bytes()
    try:
        with db.cursor() as cur:
            cur.execute(
                'UPDATE personal_photo SET deleted_at = NOW() '
                'WHERE owner_id = %s AND app = %s AND deleted_at IS NULL',
                (uid, app),
            )
            cur.execute(
                'INSERT INTO personal_photo (owner_id, app, filename, rel_path, url, title, caption, '
                'sort_order, mime, size_bytes, sha256) '
                'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
                (uid, app, path.name, 'uploads/%s/u%d/%s' % (app, uid, path.name),
                 item['src'], SINGLE_APP_TITLES.get(app, ''), '', 10, '', len(data),
                 hashlib.sha256(data).hexdigest()),
            )
    except Exception:
        send_json(handler, 500, {'success': False, 'message': '上传成功但登记失败'})
        return
    send_json(handler, 200, {'success': True, 'saved': 1})


def handle_snow_background(handler):
    _handle_single_get(handler, 'snow')


def handle_snow_upload(handler):
    _handle_single_upload(handler, 'snow')


def handle_home_moon(handler):
    _handle_single_get(handler, 'home')


def handle_home_upload(handler):
    _handle_single_upload(handler, 'home')


# ---------- 彩宝：每个账号一组图 ----------

def _gems_items(uid):
    with db.cursor() as cur:
        cur.execute(
            'SELECT filename, url FROM personal_photo '
            'WHERE owner_id = %s AND app = %s AND deleted_at IS NULL '
            'ORDER BY sort_order, id',
            (uid, 'gems'),
        )
        rows = cur.fetchall()
    return [{'name': str(row.get('filename') or ''), 'src': str(row.get('url') or '')} for row in rows]


def handle_gems_photos(handler):
    uid = _target_uid(handler)
    if uid <= 0:
        send_json(handler, 401, {'success': False, 'message': '请先登录'})
        return
    try:
        items = _gems_items(uid)
    except Exception:
        send_json(handler, 500, {'success': False, 'message': '读取彩宝失败'})
        return
    send_json(handler, 200, items)


def handle_gems_upload(handler):
    uid = _target_uid(handler)
    if uid <= 0:
        send_json(handler, 401, {'success': False, 'message': '请先登录'})
        return
    files, error = read_multipart_files(handler)
    if error:
        send_json(handler, 400, {'success': False, 'message': error})
        return
    if not files:
        send_json(handler, 400, {'success': False, 'message': '没有收到文件'})
        return
    saved = save_image_files(files, _app_dir('gems', uid), _app_prefix('gems', uid))
    if not saved:
        send_json(handler, 400, {'success': False, 'message': '只支持 jpg/png/gif/webp/bmp'})
        return
    try:
        with db.cursor() as cur:
            cur.execute(
                'SELECT COALESCE(MAX(sort_order), 0) AS m FROM personal_photo '
                'WHERE owner_id = %s AND app = %s',
                (uid, 'gems'),
            )
            order = int((cur.fetchone() or {}).get('m') or 0)
            for item in saved:
                path = Path(item['saved'])
                data = path.read_bytes()
                order += 10
                cur.execute(
                    'INSERT INTO personal_photo (owner_id, app, filename, rel_path, url, title, caption, '
                    'sort_order, mime, size_bytes, sha256) '
                    'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
                    (uid, 'gems', path.name, 'uploads/gems/u%d/%s' % (uid, path.name),
                     item['src'], '彩宝', '', order, '', len(data), hashlib.sha256(data).hexdigest()),
                )
    except Exception:
        send_json(handler, 500, {'success': False, 'message': '上传成功但登记失败'})
        return
    send_json(handler, 200, {'success': True, 'saved': len(saved)})


def handle_gems_delete(handler):
    uid = _target_uid(handler)
    if uid <= 0:
        send_json(handler, 401, {'success': False, 'message': '请先登录'})
        return
    payload, error = read_json_body(handler)
    if error:
        send_json(handler, 400, {'success': False, 'message': error})
        return
    filename = _safe_name(payload.get('file'))
    if not filename:
        send_json(handler, 400, {'success': False, 'message': '参数不对'})
        return
    with db.cursor() as cur:
        cur.execute(
            'UPDATE personal_photo SET deleted_at = NOW() '
            'WHERE owner_id = %s AND app = %s AND filename = %s AND deleted_at IS NULL',
            (uid, 'gems', filename),
        )
        changed = cur.rowcount
    if not changed:
        send_json(handler, 404, {'success': False, 'message': '没有这张图'})
        return
    send_json(handler, 200, {'success': True})
