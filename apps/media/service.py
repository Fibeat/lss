"""媒体库：统一索引（照片/视频）+ 标签 + 相册 + 检索。

数据源仍然是 photo / personal_photo，media 表由触发器与 tools/media_sync.py 同步。
这个模块只读 media，写操作只碰 tag / album 一类「附加信息」。
"""
from datetime import datetime
from urllib.parse import parse_qs, unquote_plus, urlparse

from shared import db
from shared.access import session_of
from shared.httputil import read_json_body, send_json

MAX_LIMIT = 200
FULL_ROLES = ('owner', 'family')


# ---------------------------------------------------------------- 身份

def _session(handler):
    return session_of(handler) or {}


def _role(handler):
    return str(_session(handler).get('role') or '')


def _uid(handler):
    return int(_session(handler).get('uid') or 0)


def _target(handler):
    """owner 可以用 ?user=<uid> 查看别人；其他人只能看自己。"""
    uid = _uid(handler)
    if _role(handler) != 'owner':
        return uid
    raw = (parse_qs(urlparse(handler.path).query or '').get('user') or [''])[0]
    return int(raw) if raw.isdigit() else uid


def _deny(handler, status=403):
    send_json(handler, status, {'success': False, 'message': '没有权限'})
    return True


# ---------------------------------------------------------------- 工具

def _int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _q(handler, name, default=''):
    return (parse_qs(urlparse(handler.path).query or '').get(name) or [default])[0]


def _date(value):
    value = (value or '').strip()
    if not value:
        return None
    try:
        return datetime.strptime(value[:10], '%Y-%m-%d').date()
    except ValueError:
        return None


def _media_ids(payload):
    ids = payload.get('ids') or []
    if isinstance(ids, (int, str)):
        ids = [ids]
    out = []
    for item in ids:
        try:
            out.append(int(item))
        except (TypeError, ValueError):
            continue
    return out


def _tag_names(payload, key='tags'):
    names = payload.get(key) or []
    if isinstance(names, str):
        names = [names]
    out = []
    for name in names:
        name = str(name).strip()[:64]
        if name and name not in out:
            out.append(name)
    return out


def _tags_for(cur, media_ids):
    """一次取回多个媒体的标签，返回 {media_id: [name, ...]}。"""
    if not media_ids:
        return {}
    placeholders = ','.join(['%s'] * len(media_ids))
    cur.execute(
        'SELECT mt.media_id, t.name FROM media_tag mt '
        'JOIN tag t ON t.id = mt.tag_id '
        'WHERE mt.media_id IN (%s) ORDER BY t.name' % placeholders,
        media_ids,
    )
    out = {}
    for row in cur.fetchall():
        out.setdefault(int(row['media_id']), []).append(row['name'])
    return out


def _item(row, tags):
    return {
        'id': int(row['id']),
        'kind': row['kind'],
        'app': row['app'],
        'url': row['url'],
        'title': row['title'],
        'caption': row['caption'],
        'captured_at': row['captured_at'].strftime('%Y-%m-%d %H:%M:%S') if row['captured_at'] else '',
        'duration': float(row['duration']) if row['duration'] is not None else None,
        'poster': row['poster'] or '',
        'play': row['hls_path'] or row['url'],
        'source': row['source'],
        'source_id': int(row['source_id'] or 0),
        'status': row['status'],
        'tags': tags,
    }


# ---------------------------------------------------------------- 列表

def handle_list(handler):
    uid = _target(handler)
    kind = _q(handler, 'kind')
    tag = _q(handler, 'tag')
    album = _q(handler, 'album')
    app = _q(handler, 'app')
    keyword = _q(handler, 'q').strip()
    date_from = _date(_q(handler, 'from'))
    date_to = _date(_q(handler, 'to'))
    limit = min(max(_int(_q(handler, 'limit'), 60), 1), MAX_LIMIT)
    offset = max(_int(_q(handler, 'offset'), 0), 0)

    where = ['m.deleted_at IS NULL', 'm.owner_id = %s']
    args = [uid]
    if kind in ('photo', 'video'):
        where.append('m.kind = %s')
        args.append(kind)
    if app:
        where.append('m.app = %s')
        args.append(app)
    if date_from:
        where.append('m.captured_at >= %s')
        args.append(date_from)
    if date_to:
        where.append('m.captured_at < DATE_ADD(%s, INTERVAL 1 DAY)')
        args.append(date_to)
    if tag:
        where.append(
            'EXISTS (SELECT 1 FROM media_tag mt JOIN tag t ON t.id = mt.tag_id '
            'WHERE mt.media_id = m.id AND t.name = %s AND t.owner_id = m.owner_id)'
        )
        args.append(tag)
    if album.isdigit():
        where.append(
            'EXISTS (SELECT 1 FROM album_media am WHERE am.media_id = m.id AND am.album_id = %s)'
        )
        args.append(int(album))
    if keyword:
        like = '%' + keyword + '%'
        where.append('(m.title LIKE %s OR m.caption LIKE %s OR m.filename LIKE %s)')
        args.extend([like, like, like])

    clause = ' AND '.join(where)
    try:
        with db.cursor() as cur:
            cur.execute('SELECT COUNT(*) AS n FROM media m WHERE ' + clause, args)
            total = int(cur.fetchone()['n'])
            cur.execute(
                'SELECT m.* FROM media m WHERE ' + clause +
                ' ORDER BY m.captured_at DESC, m.id DESC LIMIT %s OFFSET %s',
                args + [limit, offset],
            )
            rows = cur.fetchall()
            tags = _tags_for(cur, [int(r['id']) for r in rows])
    except Exception as exc:
        send_json(handler, 500, {'success': False, 'message': '读取媒体失败', 'detail': str(exc)[:200]})
        return

    send_json(handler, 200, {
        'success': True,
        'total': total,
        'offset': offset,
        'limit': limit,
        'items': [_item(r, tags.get(int(r['id']), [])) for r in rows],
    })


# ---------------------------------------------------------------- 标签

def handle_tags(handler):
    uid = _target(handler)
    try:
        with db.cursor() as cur:
            cur.execute(
                'SELECT t.id, t.name, COUNT(mt.media_id) AS n FROM tag t '
                'LEFT JOIN media_tag mt ON mt.tag_id = t.id '
                'WHERE t.owner_id = %s GROUP BY t.id, t.name ORDER BY n DESC, t.name',
                [uid],
            )
            rows = cur.fetchall()
    except Exception as exc:
        send_json(handler, 500, {'success': False, 'message': '读取标签失败', 'detail': str(exc)[:200]})
        return
    send_json(handler, 200, {
        'success': True,
        'tags': [{'id': int(r['id']), 'name': r['name'], 'count': int(r['n'])} for r in rows],
    })


def _ensure_tag(cur, uid, name):
    cur.execute('INSERT IGNORE INTO tag (owner_id, name) VALUES (%s, %s)', [uid, name])
    cur.execute('SELECT id FROM tag WHERE owner_id = %s AND name = %s', [uid, name])
    return int(cur.fetchone()['id'])


def handle_tag(handler):
    uid = _target(handler)
    payload, error = read_json_body(handler)
    if error:
        send_json(handler, 400, {'success': False, 'message': error})
        return
    payload = payload or {}
    ids = _media_ids(payload)
    names = _tag_names(payload)
    if not ids or not names:
        send_json(handler, 400, {'success': False, 'message': '需要 ids 与 tags'})
        return
    try:
        with db.cursor() as cur:
            tag_ids = [_ensure_tag(cur, uid, name) for name in names]
            pairs = [(mid, tid) for mid in ids for tid in tag_ids]
            cur.executemany(
                'INSERT IGNORE INTO media_tag (media_id, tag_id) '
                'SELECT id, %s FROM media WHERE id = %s AND owner_id = %s',
                [(tid, mid, uid) for mid, tid in pairs],
            )
    except Exception as exc:
        send_json(handler, 500, {'success': False, 'message': '打标签失败', 'detail': str(exc)[:200]})
        return
    send_json(handler, 200, {'success': True, 'ids': ids, 'tags': names})


def handle_untag(handler):
    uid = _target(handler)
    payload, error = read_json_body(handler)
    if error:
        send_json(handler, 400, {'success': False, 'message': error})
        return
    payload = payload or {}
    ids = _media_ids(payload)
    names = _tag_names(payload)
    if not ids or not names:
        send_json(handler, 400, {'success': False, 'message': '需要 ids 与 tags'})
        return
    try:
        with db.cursor() as cur:
            name_ph = ','.join(['%s'] * len(names))
            id_ph = ','.join(['%s'] * len(ids))
            cur.execute(
                'DELETE mt FROM media_tag mt JOIN tag t ON t.id = mt.tag_id '
                'WHERE t.owner_id = %s AND t.name IN (' + name_ph + ') '
                'AND mt.media_id IN (' + id_ph + ')',
                [uid] + names + ids,
            )
    except Exception as exc:
        send_json(handler, 500, {'success': False, 'message': '取消标签失败', 'detail': str(exc)[:200]})
        return
    send_json(handler, 200, {'success': True})


# ---------------------------------------------------------------- 相册

def handle_albums(handler):
    uid = _target(handler)
    try:
        with db.cursor() as cur:
            cur.execute(
                'SELECT a.id, a.name, a.created_at, COUNT(am.media_id) AS n, '
                '(SELECT m.url FROM album_media am2 JOIN media m ON m.id = am2.media_id '
                ' WHERE am2.album_id = a.id AND m.deleted_at IS NULL '
                ' ORDER BY am2.sort_order, am2.media_id LIMIT 1) AS cover '
                'FROM album a LEFT JOIN album_media am ON am.album_id = a.id '
                'WHERE a.owner_id = %s GROUP BY a.id, a.name, a.created_at ORDER BY a.id DESC',
                [uid],
            )
            rows = cur.fetchall()
    except Exception as exc:
        send_json(handler, 500, {'success': False, 'message': '读取相册失败', 'detail': str(exc)[:200]})
        return
    send_json(handler, 200, {
        'success': True,
        'albums': [{
            'id': int(r['id']),
            'name': r['name'],
            'count': int(r['n']),
            'cover': r['cover'] or '',
            'created_at': r['created_at'].strftime('%Y-%m-%d') if r['created_at'] else '',
        } for r in rows],
    })


def handle_album_save(handler):
    uid = _target(handler)
    payload, error = read_json_body(handler)
    if error:
        send_json(handler, 400, {'success': False, 'message': error})
        return
    payload = payload or {}
    name = str(payload.get('name') or '').strip()[:64]
    ids = _media_ids(payload)
    if not name:
        send_json(handler, 400, {'success': False, 'message': '相册名不能为空'})
        return
    try:
        with db.cursor() as cur:
            cur.execute('INSERT IGNORE INTO album (owner_id, name) VALUES (%s, %s)', [uid, name])
            cur.execute('SELECT id FROM album WHERE owner_id = %s AND name = %s', [uid, name])
            album_id = int(cur.fetchone()['id'])
            if ids:
                placeholders = ','.join(['%s'] * len(ids))
                cur.execute(
                    'INSERT IGNORE INTO album_media (album_id, media_id, sort_order) '
                    'SELECT %s, id, 0 FROM media WHERE owner_id = %s AND id IN (%s)' % ('%s', '%s', placeholders),
                    [album_id, uid] + ids,
                )
    except Exception as exc:
        send_json(handler, 500, {'success': False, 'message': '保存相册失败', 'detail': str(exc)[:200]})
        return
    send_json(handler, 200, {'success': True, 'album': {'id': album_id, 'name': name}, 'added': len(ids)})


def handle_album_delete(handler):
    uid = _target(handler)
    payload, error = read_json_body(handler)
    if error:
        send_json(handler, 400, {'success': False, 'message': error})
        return
    payload = payload or {}
    album_id = _int(payload.get('id') or payload.get('album'))
    if not album_id:
        send_json(handler, 400, {'success': False, 'message': '需要相册 id'})
        return
    try:
        with db.cursor() as cur:
            cur.execute('SELECT id FROM album WHERE id = %s AND owner_id = %s', [album_id, uid])
            if not cur.fetchone():
                send_json(handler, 404, {'success': False, 'message': '相册不存在'})
                return
            cur.execute('DELETE FROM album_media WHERE album_id = %s', [album_id])
            cur.execute('DELETE FROM album WHERE id = %s', [album_id])
    except Exception as exc:
        send_json(handler, 500, {'success': False, 'message': '删除相册失败', 'detail': str(exc)[:200]})
        return
    send_json(handler, 200, {'success': True})
