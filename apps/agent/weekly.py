"""每周摘要：统计最近 7 天，写 apps/agent/data/weekly.md。

由 cron 每周一 08:00 运行（或手动执行）：
  /opt/agent-venv/bin/python /usr/local/nginx/html/apps/agent/weekly.py
"""
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

APPS = Path('/usr/local/nginx/html/apps')
sys.path.insert(0, str(APPS))

from shared import db  # noqa: E402

DATA = APPS / 'agent' / 'data'
OUT = DATA / 'weekly.md'


def _q(sql, args):
    with db.cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchall() or []


def build(days=7):
    since = datetime.now() - timedelta(days=days)
    lines = []

    media = _q(
        'SELECT kind, app, COUNT(*) AS n FROM media '
        'WHERE owner_id = 1 AND deleted_at IS NULL AND captured_at >= %s '
        'GROUP BY kind, app ORDER BY n DESC', (since,))
    total = sum(int(r['n']) for r in media)
    lines.append('最近 %d 天：新增 %d 项内容' % (days, total))
    for r in media:
        label = {'photo': '照片', 'video': '视频'}.get(r['kind'], r['kind'])
        app = {'gallery': '相册', 'gems': '彩宝', 'snow': '雪景', 'home': '月亮',
               'video': '视频'}.get(r['app'], r['app'])
        lines.append('- %s %s：%d' % (app, label, int(r['n'])))

    days_active = _q(
        'SELECT DATE(captured_at) AS d, COUNT(*) AS n FROM media '
        'WHERE owner_id = 1 AND deleted_at IS NULL AND captured_at >= %s '
        'GROUP BY DATE(captured_at) ORDER BY d', (since,))
    if days_active:
        best = max(days_active, key=lambda r: int(r['n']))
        lines.append('- 最活跃的一天：%s（%d 项）' % (
            best['d'].strftime('%m-%d'), int(best['n'])))
        lines.append('- 有记录的天数：%d 天' % len(days_active))

    notes = _q(
        'SELECT note_date, content FROM note WHERE deleted_at IS NULL AND created_at >= %s '
        'ORDER BY id DESC LIMIT 20', (since,))
    lines.append('')
    lines.append('这周的日记：%d 条' % len(notes))
    for r in notes[:3]:
        text = (r['content'] or '').strip().replace('\n', ' ')
        lines.append('- %s：%s' % (r['note_date'], text[:60]))

    tags = _q(
        'SELECT t.name, COUNT(*) AS n FROM media_tag mt '
        'JOIN tag t ON t.id = mt.tag_id JOIN media m ON m.id = mt.media_id '
        'WHERE m.owner_id = 1 AND m.deleted_at IS NULL AND m.captured_at >= %s '
        'GROUP BY t.name ORDER BY n DESC LIMIT 5', (since,))
    if tags:
        lines.append('')
        lines.append('关键词：' + '、'.join('%s(%d)' % (r['name'], int(r['n'])) for r in tags))

    if not total and not notes:
        lines.append('')
        lines.append('这周很安静，没有新内容。')

    return '\n'.join(lines)


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    text = build()
    stamp = datetime.now().strftime('%Y-%m-%d %H:%M')
    OUT.write_text('# 本周小结（%s）\n\n%s\n' % (stamp, text), encoding='utf-8')
    print(OUT.read_text(encoding='utf-8'))


if __name__ == '__main__':
    main()
