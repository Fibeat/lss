#!/usr/bin/env python3
"""把 photo / personal_photo 中缺失的记录补进 media（幂等）。

用法：
    /opt/lss-venv/bin/python apps/tools/media_sync.py [--dry-run]
"""
import sys
from pathlib import Path

APPS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APPS))

from shared import db  # noqa: E402

PHOTO_MISSING = """
SELECT COUNT(*) AS n FROM photo p
WHERE NOT EXISTS (SELECT 1 FROM media m WHERE m.source = 'photo' AND m.source_id = p.id)
"""

PERSONAL_MISSING = """
SELECT COUNT(*) AS n FROM personal_photo pp
WHERE NOT EXISTS (SELECT 1 FROM media m WHERE m.source = 'personal_photo' AND m.source_id = pp.id)
"""

FILL_PHOTO = """
INSERT INTO media (owner_id, source, source_id, kind, app, filename, url, title, caption, captured_at, deleted_at, created_at)
SELECT 1, 'photo', p.id, 'photo', p.app, p.filename, p.url, p.title, p.caption,
       p.uploaded_at, p.deleted_at, COALESCE(p.uploaded_at, NOW())
FROM photo p
ON DUPLICATE KEY UPDATE app = VALUES(app), filename = VALUES(filename), url = VALUES(url),
  title = VALUES(title), caption = VALUES(caption), captured_at = VALUES(captured_at),
  deleted_at = VALUES(deleted_at)
"""

FILL_PERSONAL = """
INSERT INTO media (owner_id, source, source_id, kind, app, filename, url, title, caption, captured_at, deleted_at, created_at)
SELECT pp.owner_id, 'personal_photo', pp.id, 'photo', pp.app, pp.filename, pp.url, pp.title, pp.caption,
       pp.uploaded_at, pp.deleted_at, COALESCE(pp.uploaded_at, NOW())
FROM personal_photo pp
ON DUPLICATE KEY UPDATE owner_id = VALUES(owner_id), app = VALUES(app), filename = VALUES(filename),
  url = VALUES(url), title = VALUES(title), caption = VALUES(caption),
  captured_at = VALUES(captured_at), deleted_at = VALUES(deleted_at)
"""

ORPHANS = """
SELECT m.id FROM media m
WHERE (m.source = 'photo' AND NOT EXISTS (SELECT 1 FROM photo p WHERE p.id = m.source_id))
   OR (m.source = 'personal_photo' AND NOT EXISTS (SELECT 1 FROM personal_photo pp WHERE pp.id = m.source_id))
"""


def main():
    dry = '--dry-run' in sys.argv[1:]
    prune = '--prune' in sys.argv[1:]
    with db.cursor() as cur:
        cur.execute(PHOTO_MISSING)
        photo_missing = int(cur.fetchone()['n'])
        cur.execute(PERSONAL_MISSING)
        personal_missing = int(cur.fetchone()['n'])
        cur.execute('SELECT COUNT(*) AS n FROM media')
        before = int(cur.fetchone()['n'])

    print('media 现有：%d 条' % before)
    print('缺 photo：%d 条，缺 personal_photo：%d 条' % (photo_missing, personal_missing))

    if dry:
        print('dry-run，未写入')
        return 0

    with db.cursor() as cur:
        cur.execute(FILL_PHOTO)
        cur.execute(FILL_PERSONAL)
        cur.execute('SELECT COUNT(*) AS n FROM media')
        after = int(cur.fetchone()['n'])
        cur.execute(ORPHANS)
        orphans = cur.fetchall()

    print('同步完成：media 现在 %d 条（新增 %d）' % (after, after - before))
    if orphans:
        print('孤儿行 %d 个：%s' % (len(orphans), ', '.join(str(r['id']) for r in orphans[:20])))
        if prune:
            ids = [int(r['id']) for r in orphans]
            with db.cursor() as cur:
                cur.executemany('DELETE FROM media WHERE id = %s', [(mid,) for mid in ids])
                cur.executemany('DELETE FROM media_tag WHERE media_id = %s', [(mid,) for mid in ids])
                cur.executemany('DELETE FROM album_media WHERE media_id = %s', [(mid,) for mid in ids])
            print('已清理孤儿行 %d 个' % len(ids))
        else:
            print('（加 --prune 可清理）')
    else:
        print('孤儿行 0 个')
    return 0


if __name__ == '__main__':
    sys.exit(main())
