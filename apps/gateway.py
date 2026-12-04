#!/usr/bin/env python3
"""API gateway. Add a new app by importing it and appending ROUTES."""
import os
import sys
from pathlib import Path
from urllib.parse import urlparse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

APPS_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(APPS_ROOT))

from gallery import service as gallery
from snow import service as snow
from stars import service as stars
from gems import service as gems
from home import service as home
from accounts import service as accounts
from shared import auth
from shared.httputil import send_json
from personal import service as personal
from media import service as media
from video import service as video
from agent import proxy as agent_proxy
from admin import service as admin

HOST = '172.17.0.1'
PORT = 8080

AUTH_MODE = os.getenv('AUTH_MODE', 'off').strip().lower()
PUBLIC_ROUTES = {
    ('GET', '/api/health'),
    ('POST', '/api/auth/login'),
    ('POST', '/api/auth/register'),
    ('POST', '/api/auth/logout'),
    ('GET', '/api/auth/me'),
    ('GET', '/api/auth/check'),
}

ROUTES = {
    ('GET', '/api/health'): lambda h: send_json(h, 200, {'ok': True}),
    ('POST', '/api/auth/login'): accounts.handle_login,
    ('POST', '/api/auth/register'): accounts.handle_register,
    ('POST', '/api/auth/logout'): accounts.handle_logout,
    ('GET', '/api/auth/me'): accounts.handle_me,
    ('GET', '/api/auth/check'): accounts.handle_check,
    ('GET', '/api/admin/users'): admin.handle_users,
    ('GET', '/api/admin/user'): admin.handle_user,
    ('GET', '/api/gallery/photos'): gallery.handle_photos,
    ('POST', '/api/gallery/upload'): gallery.handle_upload,
    ('POST', '/api/gallery/photos/delete'): gallery.handle_photo_delete,
    ('POST', '/api/gallery/photos/restore'): gallery.handle_photo_restore,
    ('GET', '/api/gallery/photos/archive'): gallery.handle_photos_archive,
    ('GET', '/api/gallery/photos/backup'): gallery.handle_photo_backup,
    ('GET', '/api/gallery/notes'): gallery.handle_notes_get,
    ('GET', '/api/gallery/notes/archive'): gallery.handle_notes_archive,
    ('POST', '/api/gallery/notes'): gallery.handle_notes_post,
    ('GET', '/api/snow/background'): snow.handle_background,
    ('POST', '/api/snow/upload'): snow.handle_upload,
    ('GET', '/api/stars/field'): stars.handle_field,
    ('GET', '/api/gems/photos'): gems.handle_photos,
    ('POST', '/api/gems/upload'): gems.handle_upload,
    ('POST', '/api/gems/delete'): gems.handle_delete,
    ('GET', '/api/home/moon'): home.handle_moon,
    ('POST', '/api/home/moon'): home.handle_upload,
    ('GET', '/api/media'): media.handle_list,
    ('GET', '/api/media/tags'): media.handle_tags,
    ('POST', '/api/media/tags'): media.handle_tag,
    ('POST', '/api/media/tags/remove'): media.handle_untag,
    ('GET', '/api/media/albums'): media.handle_albums,
    ('POST', '/api/media/albums'): media.handle_album_save,
    ('POST', '/api/media/albums/delete'): media.handle_album_delete,
    # 视频：分片上传 + 转码 + 播放
    ('GET', '/api/video/list'): video.handle_list,
    ('GET', '/api/video'): video.handle_get,
    ('POST', '/api/video/init'): video.handle_init,
    ('PUT', '/api/video/chunk'): video.handle_chunk,
    ('POST', '/api/video/complete'): video.handle_complete,
    ('POST', '/api/video/delete'): video.handle_delete,
    # 助手（转发给 127.0.0.1:8091 的 Lss-agent）
    ('POST', '/api/agent/ask'): agent_proxy.handle_ask,
    ('GET', '/api/agent/health'): agent_proxy.handle_health,
    ('GET', '/api/agent/summary'): agent_proxy.handle_summary,
    # 兼容旧前端路径
    ('GET', '/photos'): gallery.handle_photos,
    ('POST', '/upload'): gallery.handle_upload,
}

PERSONAL_ROUTES = {
    ('GET', '/api/gallery/photos'): personal.handle_photos,
    ('POST', '/api/gallery/upload'): personal.handle_upload,
    ('POST', '/api/gallery/photos/delete'): personal.handle_photo_delete,
    ('POST', '/api/gallery/photos/restore'): personal.handle_photo_restore,
    ('GET', '/api/gallery/photos/archive'): personal.handle_photos_archive,
    ('GET', '/api/gallery/notes'): personal.handle_notes_get,
    ('GET', '/api/gallery/notes/archive'): personal.handle_notes_archive,
    ('POST', '/api/gallery/notes'): personal.handle_notes_post,
    ('GET', '/api/snow/background'): personal.handle_snow_background,
    ('POST', '/api/snow/upload'): personal.handle_snow_upload,
    ('GET', '/api/home/moon'): personal.handle_home_moon,
    ('POST', '/api/home/moon'): personal.handle_home_upload,
    ('GET', '/api/gems/photos'): personal.handle_gems_photos,
    ('POST', '/api/gems/upload'): personal.handle_gems_upload,
    ('POST', '/api/gems/delete'): personal.handle_gems_delete,
}


class ApiHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write('%s - %s\n' % (self.address_string(), fmt % args))

    def _dispatch(self, method):
        path = urlparse(self.path).path.rstrip('/') or '/'
        if path != '/api/health':
            # keep /api/health as-is; others already without trailing issues
            pass
        handler = ROUTES.get((method, path))
        if handler is None and path != '/':
            handler = ROUTES.get((method, path + '/'))
        if handler is None:
            send_json(self, 404, {'success': False, 'message': 'Not found'})
            return
        if AUTH_MODE != 'off' and (method, path) not in PUBLIC_ROUTES:
            session = auth.session_from(self)
            self.lss_session = session
            if session is None:
                if AUTH_MODE == 'warn':
                    sys.stderr.write('auth-warn: %s %s\n' % (method, path))
                else:
                    send_json(self, 401, {
                        'success': False,
                        'message': '请先登录',
                        'auth': True,
                    })
                    return
        try:
            role = str((getattr(self, 'lss_session', None) or {}).get('role') or '')
            alt = PERSONAL_ROUTES.get((method, path))
            wants_user = 'user=' in (urlparse(self.path).query or '')
            if alt is not None and (role == 'member' or (role == 'owner' and wants_user)):
                alt(self)
                return
            handler(self)
        except Exception:
            sys.stderr.write('handler error: %s\n' % sys.exc_info()[1])
            send_json(self, 500, {'success': False, 'message': 'Server error'})

    def do_GET(self):
        self._dispatch('GET')

    def do_POST(self):
        self._dispatch('POST')

    def do_PUT(self):
        self._dispatch('PUT')


if __name__ == '__main__':
    server = ThreadingHTTPServer((HOST, PORT), ApiHandler)
    print('API gateway at http://%s:%s' % (HOST, PORT), flush=True)
    server.serve_forever()
