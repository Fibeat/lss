# 花月故事后端

静态页由 Nginx 提供。本目录只跑 API，方便以后加程序。

## 启动

```bash
python3 /usr/local/nginx/html/apps/gateway.py
```

监听 `172.17.0.1:8080`（Docker 网桥），Nginx 将 `/api/` 反代到这里。

## 现有接口

| 方法 | 路径 | 程序 |
|------|------|------|
| GET | `/api/health` | 探活 |
| GET | `/api/gallery/photos` | 相册列表 |
| POST | `/api/gallery/upload` | 相册上传 |
| GET | `/api/snow/background` | 雪景最新背景 |
| POST | `/api/snow/upload` | 雪景背景上传 |

上传目录：`/usr/local/nginx/html/uploads/gallery` 与 `uploads/snow`。

## 添加新程序

1. 新建 `apps/你的程序/service.py`，实现处理函数
2. 在 `gateway.py` 的 `ROUTES` 里加 `('/api/你的程序/...', handler)`
3. 如需独立上传目录，放在 `uploads/你的程序/`
4. 前端页面放到 `pages/`，静态资源放到 `assets/`
