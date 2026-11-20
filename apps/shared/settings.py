import os

# 本机手跑脚本时 systemd 的 EnvironmentFile 不会生效，这里兜底读一次。
# 已有环境变量优先（systemd 注入的值不会被覆盖）。
_ENV_FILE = os.getenv('LSS_ENV_FILE', '/etc/lss.env')


def _load_env_file(path):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                key, value = line.split('=', 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value
    except OSError:
        pass


_load_env_file(_ENV_FILE)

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
