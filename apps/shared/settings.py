import os

MYSQL = dict(
    host=os.getenv('MYSQL_HOST', '127.0.0.1'),
    port=int(os.getenv('MYSQL_PORT', '13306')),
    user=os.getenv('MYSQL_USER', 'lss'),
    password=os.getenv('MYSQL_PASSWORD', ''),
    database=os.getenv('MYSQL_DB', 'lss'),
    charset='utf8mb4',
    autocommit=False,
    connect_timeout=3,
    read_timeout=10,
)

REDIS = dict(
    host=os.getenv('REDIS_HOST', '127.0.0.1'),
    port=int(os.getenv('REDIS_PORT', '6379')),
    password=os.getenv('REDIS_PASSWORD') or None,
    db=0,
    decode_responses=True,
    socket_timeout=1,
    socket_connect_timeout=1,
)
