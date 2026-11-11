import pymysql
from dbutils.pooled_db import PooledDB
from contextlib import contextmanager
from shared.settings import MYSQL

# 池子大小要 ≤ MySQL 的 max_connections，也要 ≥ 并发线程数
_pool = PooledDB(
    creator=pymysql,
    maxconnections=15, mincached=2, maxcached=5,
    blocking=True,          # 池满时等待而不是抛异常
    ping=1,                 # 取连接前 ping，自动重连
    **MYSQL,
)

@contextmanager
def cursor(dict_rows=True):
    """with cursor() as cur: cur.execute(...)  → 正常退出自动 commit，异常回滚"""
    conn = _pool.connection()
    try:
        cur_cls = pymysql.cursors.DictCursor if dict_rows else pymysql.cursors.Cursor
        with conn.cursor(cur_cls) as cur:
            yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()        # PooledDB：归还到池，不是真关

def ping():
    try:
        with cursor() as cur:
            cur.execute('SELECT 1 AS ok')
            return cur.fetchone()['ok'] == 1
    except Exception:
        return False
