#!/usr/bin/env python3
"""连通性自测：MySQL / Redis / 时区 / 缓存往返。

用法（不需要先 source 环境变量，settings.py 会自己读 /etc/lss.env）：
    /opt/lss-venv/bin/python /usr/local/nginx/html/apps/tools/selftest.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shared import db, cache  # noqa: E402

fails = []


def check(name, fn):
    try:
        ok = fn()
    except Exception as exc:  # noqa: BLE001
        print('%-10s FAIL  %s: %s' % (name, type(exc).__name__, exc))
        fails.append(name)
        return
    print('%-10s %s' % (name, 'OK' if ok else 'FAIL'))
    if not ok:
        fails.append(name)


def db_time():
    with db.cursor() as cur:
        cur.execute('SELECT NOW() AS now')
        value = cur.fetchone()['now']
    print('%-10s %s' % ('db time', value))
    return True


def cache_roundtrip():
    cache.set_json('selftest:k', {'a': 1}, 60)
    got = cache.get_json('selftest:k')
    print('%-10s %s' % ('cache', got))
    return got == {'a': 1}


sys.stdout.write('---- 连通性自测 ----\n')
check('mysql', db.ping)
check('redis', cache.ping)
check('db_time', db_time)
check('cache', cache_roundtrip)
print('---- %s ----' % ('全部通过' if not fails else '失败: ' + ', '.join(fails)))
sys.exit(1 if fails else 0)
