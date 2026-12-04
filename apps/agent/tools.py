"""给 agent 用的只读工具：都按 owner_id 限权，返回 JSON 字符串。"""
import json
from datetime import datetime, timedelta

from shared import db


def _rows(sql, args):
    with db.cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchall() or []


def _json(value):
    return json.dumps(value, ensure_ascii=False, default=str)


def search_media(uid, keyword='', kind='', limit=10):
    """按标题/说明/文件名搜索媒体，kind 可选 photo / video。"""
    sql = ('SELECT m.id, m.kind, m.app, m.title, m.caption, m.url, m.hls_path, '
           'm.captured_at, m.duration FROM media m WHERE m.owner_id = %s AND m.deleted_at IS NULL')
    args = [uid]
    if keyword:
        sql += ' AND (m.title LIKE %s OR m.caption LIKE %s OR m.filename LIKE %s)'
        like = '%' + keyword + '%'
        args += [like, like, like]
    if kind in ('photo', 'video'):
        sql += ' AND m.kind = %s'
        args.append(kind)
    sql += ' ORDER BY m.captured_at DESC, m.id DESC LIMIT %s'
    args.append(max(1, min(int(limit or 10), 30)))
    rows = _rows(sql, args)
    return _json([{
        'id': r['id'], 'kind': r['kind'], 'app': r['app'], 'title': r['title'],
        'caption': (r['caption'] or '')[:120],
        'url': r['hls_path'] or r['url'],
        'captured_at': r['captured_at'].strftime('%Y-%m-%d') if r['captured_at'] else '',
        'duration': float(r['duration']) if r['duration'] is not None else None,
    } for r in rows])


def recent_notes(uid, days=14, limit=10):
    """最近的日记，返回日期与正文。"""
    since = datetime.now() - timedelta(days=max(1, min(int(days or 14), 365)))
    rows = _rows(
        'SELECT note_date, content FROM note WHERE deleted_at IS NULL AND created_at >= %s '
        'ORDER BY sort_order DESC, id DESC LIMIT %s',
        (since, max(1, min(int(limit or 10), 30))),
    )
    return _json([{'date': r['note_date'], 'text': (r['content'] or '')[:300]} for r in rows])


def media_stats(uid):
    """按类型/应用统计数量、时间范围。"""
    rows = _rows(
        'SELECT kind, app, COUNT(*) AS n, MIN(captured_at) AS first_at, MAX(captured_at) AS last_at '
        'FROM media WHERE owner_id = %s AND deleted_at IS NULL GROUP BY kind, app ORDER BY n DESC',
        (uid,),
    )
    notes = _rows('SELECT COUNT(*) AS n FROM note WHERE deleted_at IS NULL', ())
    return _json({
        'media': [{
            'kind': r['kind'], 'app': r['app'], 'count': int(r['n']),
            'first': r['first_at'].strftime('%Y-%m-%d') if r['first_at'] else '',
            'last': r['last_at'].strftime('%Y-%m-%d') if r['last_at'] else '',
        } for r in rows],
        'notes': int(notes[0]['n']) if notes else 0,
    })


def timeline(uid, month=''):
    """某个月每天上传了多少（month 形如 2026-12，留空表示本月）。"""
    if not month:
        month = datetime.now().strftime('%Y-%m')
    try:
        start = datetime.strptime(month + '-01', '%Y-%m-%d')
    except ValueError:
        return _json({'error': 'month 需要形如 2026-12'})
    if start.month == 12:
        end = start.replace(year=start.year + 1, month=1)
    else:
        end = start.replace(month=start.month + 1)
    rows = _rows(
        'SELECT DATE(captured_at) AS d, COUNT(*) AS n FROM media '
        'WHERE owner_id = %s AND deleted_at IS NULL AND captured_at >= %s AND captured_at < %s '
        'GROUP BY DATE(captured_at) ORDER BY d',
        (uid, start, end),
    )
    return _json([{'date': r['d'].strftime('%Y-%m-%d'), 'count': int(r['n'])} for r in rows])


def tag_cloud(uid, limit=20):
    """最常用的标签。"""
    rows = _rows(
        'SELECT t.name, COUNT(*) AS n FROM media_tag mt '
        'JOIN tag t ON t.id = mt.tag_id JOIN media m ON m.id = mt.media_id '
        'WHERE t.owner_id = %s AND m.owner_id = %s AND m.deleted_at IS NULL '
        'GROUP BY t.name ORDER BY n DESC, t.name LIMIT %s',
        (uid, uid, max(1, min(int(limit or 20), 50))),
    )
    return _json([{'tag': r['name'], 'count': int(r['n'])} for r in rows])
