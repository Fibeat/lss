import json
import redis as _redis
from shared.settings import REDIS

r = _redis.Redis(**REDIS)

def get_json(key):
    try:
        raw = r.get(key)
        return json.loads(raw) if raw else None
    except Exception:
        return None              # Redis 挂了就当没缓存

def set_json(key, value, ttl=60):
    try:
        r.setex(key, ttl, json.dumps(value, ensure_ascii=False))
    except Exception:
        pass

def delete(*keys):
    try:
        if keys:
            r.delete(*keys)
    except Exception:
        pass

def ping():
    try:
        return bool(r.ping())
    except Exception:
        return False
# shared/cache.py 再加一个
def allow(key, limit, window):
    try:
        n = r.incr(key)
        if n == 1:
            r.expire(key, window)
        return n <= limit
    except Exception:
        return True          # Redis 挂了不阻断业务

