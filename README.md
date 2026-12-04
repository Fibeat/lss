# Lss · 部署与运维

个人站点：相册、日记、彩宝、雪景、月亮。后端是 Python 标准库写的 API 网关，数据在 MySQL，会话在 Redis；前端是静态页面，由 nginx 反代并做登录保护。

```
浏览器 → nginx（静态页 + 反代 /api、保护 /uploads）→ gateway.py → MySQL / Redis
```

## 目录

| 路径 | 说明 |
|---|---|
| `apps/` | 后端；`gateway.py` 是唯一入口，其余按功能分目录 |
| `apps/shared/` | 公共模块：请求/响应、鉴权、权限、图片、数据库、缓存 |
| `apps/tools/` | 运维脚本 |
| `apps/db/` | 建表与迁移 SQL（001 起顺序执行） |
| `site/` | 前端页面与静态资源 |
| `uploads/` | 图片与派生图（运行时数据，不入库） |

## 环境

- Linux（Rocky 9 / CentOS 9 均可），2 核 2G 起步
- Python 3.9+
- Docker 与 Docker Compose
- MySQL 8、Redis 7、nginx（建议容器化）
- Python 依赖：`PyMySQL`、`redis`、`DBUtils`、`pillow`

## 部署

```bash
# 1. 取代码
git clone <repo> /usr/local/nginx/html
cd /usr/local/nginx/html

# 2. 起 MySQL / Redis（compose 文件与密码由部署者自行准备，不要提交仓库）
docker compose up -d

# 3. Python 虚拟环境
python3 -m venv /opt/lss-venv
/opt/lss-venv/bin/pip install -U pip
/opt/lss-venv/bin/pip install PyMySQL redis DBUtils pillow

# 4. 建表（首次）
cp apps/db/*.sql /opt/lss/init/
bash /opt/lss/migrate.sh

# 5. 环境变量（模板见下节，权限 600）
vi /etc/lss.env

# 6. 系统服务
systemctl enable --now Lss-api
systemctl status Lss-api --no-pager

# 7. 建第一个账号
cd apps && /opt/lss-venv/bin/python tools/create_user.py \
  --username Lss --password '<你的密码>' --role owner

# 8. 自检
/opt/lss-venv/bin/python tools/selftest.py
```

系统服务名：`Lss-api.service`，工作目录 `apps/`，用虚拟环境的 Python 启动 `gateway.py`，环境变量由 `EnvironmentFile=/etc/lss.env` 注入。

nginx 需要：静态页指向 `site/`，`/uploads/` 指向 `uploads/`，`/api/` 反代到网关；`/uploads/`、页面加登录校验，`/assets/` 与登录页放行。具体配置随环境不同，**不写进仓库**。

## 配置项（`/etc/lss.env`）

| 变量 | 作用 |
|---|---|
| `MYSQL_HOST` `MYSQL_PORT` `MYSQL_USER` `MYSQL_PASSWORD` `MYSQL_DB` | 数据库连接 |
| `REDIS_HOST` `REDIS_PORT` `REDIS_PASSWORD` | 会话与限流 |
| `PHOTO_SOURCE` | `db` 读数据库，`file` 读文件（回滚用） |
| `NOTES_SOURCE` | 同上 |
| `AUTH_MODE` | `on` 强制登录 / `warn` 只记日志 / `off` 关闭 |
| `AUTH_SESSION_TTL` | 会话有效期（秒） |
| `AUTH_COOKIE_SECURE` | 仅 HTTPS 传 Cookie 时设 `1` |
| `AUTH_REGISTER_CODE` | 邀请码；留空即关闭注册 |

密码、邀请码等只保存在服务器上，不要写进文档或提交仓库。

## 账号与权限

| 角色 | 能力 |
|---|---|
| `owner` | 全部功能 + 管理后台（可查看/代管其他账号） |
| `family` | 全部功能，无管理后台入口 |
| `member` | 自己的相册、日记、彩宝、雪景、月亮，互不可见 |

- 新用户用邀请码在登录页注册，默认 `member`。
- 改角色后需让该用户重新登录（会话里存的是角色快照），必要时清 Redis 里对应的会话键。

## 日常更新

```bash
cd /usr/local/nginx/html
git pull

# 前端：改过 css/js/页面就把 html 里的 ?v= 递增一位，并保证文件可读
chmod 644 site/*.html site/assets/js/*.js site/assets/css/*.css

# 后端
/opt/lss-venv/bin/python -m py_compile apps/gateway.py apps/*/service.py
systemctl restart Lss-api

curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8080/api/health
```

数据库变更：新增 `apps/db/007_xxx.sql` → 拷到 `/opt/lss/init/` → `bash /opt/lss/migrate.sh`。迁移只追加，不改历史文件。

## 工具脚本（`apps/tools/`）

| 脚本 | 用途 |
|---|---|
| `selftest.py` | 检查数据库、Redis、时间、缓存 |
| `create_user.py` | 建号 / 重置密码 / 改角色 |
| `import_uploads.py` | 把已有图片登记进数据库（`--dry-run` 预览，可重复执行） |
| `reconcile.py` | 文件与数据库对账（数量、校验和、孤儿、URL） |
| `make_thumbs.py` | 为已有图片补生成缩略图与展示图 |
| `notes_compare.py` / `shadow_compare.py` | 切换数据源前的「文件 vs 数据库」比对 |

```bash
cd /usr/local/nginx/html/apps
/opt/lss-venv/bin/python tools/selftest.py
```

## 视频

上传走分片（4MB/片），避开 nginx 的请求体上限；转码由独立的 `Lss-worker` 服务完成，不占用网关线程。

- 依赖：`pip install imageio-ffmpeg`（自带静态 ffmpeg，不需要系统装 ffmpeg）
- 上传：浏览器 → `POST /api/video/init` → 多片 `PUT /api/video/chunk` → `POST /api/video/complete`
- 转码：`ffmpeg` 输出 HLS（长边 1280、6 秒切片）+ `poster.jpg`，回写 `video` 与 `media` 表
- 播放：`/video.html` 用 hls.js 播放；媒体库里的视频显示封面与「▶」入口
- 队列：Redis `lss:video:jobs`；查看进度 `journalctl -u Lss-worker -f`
- 单文件上限 3GB；转码中状态 `processing`，失败会写 `error` 字段

```bash
systemctl status Lss-worker --no-pager
journalctl -u Lss-worker -n 50 --no-pager
```

## 助手（agent）

用 [openai-agents-python](https://github.com/openai/openai-agents-python) 做的私人助手，独立进程、只读自己的数据。

- 运行环境：`python3.11 -m venv /opt/agent-venv`，装 `openai-agents`、`pymysql`、`redis`、`DBUtils`（3.9 的主程序跑不了这个 SDK）
- 服务：`Lss-agent`，只监听 `127.0.0.1:8091`；网关鉴权后转发 `/api/agent/*`
- 页面：`/agent.html`；接口 `POST /api/agent/ask`、`GET /api/agent/health`、`GET /api/agent/summary`
- 工具（都只读、按 owner 过滤）：`search_media`、`recent_notes`、`media_stats`、`timeline`、`tag_cloud`
- 配置（写在 `/etc/lss.env`）：

| 变量 | 作用 |
|---|---|
| `AGENT_API_KEY` | 模型密钥，留空则助手返回 503 并提示未配置 |
| `AGENT_BASE_URL` | 默认 `https://api.deepseek.com/v1`，换模型厂商只改这里 |
| `AGENT_MODEL` | 默认 `deepseek-chat` |
| `AGENT_INTERNAL_TOKEN` | 网关到助手的内部令牌，随机生成 |

```bash
systemctl status Lss-agent --no-pager
journalctl -u Lss-agent -n 50 --no-pager
```

每周摘要由 cron 生成：周一 08:00 跑 `apps/agent/weekly.py`，结果写到 `apps/agent/data/weekly.md`，页面/接口读取同一个文件。

## 备份

目前没有自动备份，建议定期手工执行：

```bash
STAMP=$(date +%F)
docker exec <mysql容器> sh -c 'exec mysqldump -uroot -p"$MYSQL_ROOT_PASSWORD" --single-transaction --databases lss' \
  | gzip > /root/backup/lss-db-$STAMP.sql.gz
tar -czf /root/backup/lss-uploads-$STAMP.tar.gz -C /usr/local/nginx/html uploads
```

恢复时反向操作即可；图片解包回 `uploads/`，数据库导入后重启服务。

## 排错

| 现象 | 处理 |
|---|---|
| 全站 502 | `systemctl status Lss-api`，看是否缺文件、依赖或 venv 路径不对 |
| 数据库连不上 | 确认 `/etc/lss.env` 存在且被服务读取；密码错误会提示 `using password: NO` |
| 页面 403 | 静态文件权限不对，`chmod 644` |
| 上传 413 | nginx 与后端的体积上限要同时调大 |
| 登录后仍跳登录页 | Cookie 与访问域名不一致，换用正式域名访问 |
| 注册提示未开放 | `AUTH_REGISTER_CODE` 为空 |
| 图片 404 | 派生图未生成，跑 `tools/make_thumbs.py` |

日志：

```bash
journalctl -u Lss-api -n 100 --no-pager
docker logs --tail 100 <nginx容器>
```

## 注意

- 上传单文件上限默认 50MB；大 GIF 不建议，浏览器解码会卡。
- 图片在本地磁盘，无对象存储；视频等大文件需另行接入云存储。
- 单进程网关，适合小范围使用，不适合高并发。
- 删除账号不会自动让已发出的会话失效，需同时清理 Redis 会话。
