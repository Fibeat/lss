#!/usr/bin/env python3
"""API gateway. Add a new app by importing it and appending ROUTES."""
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
from shared.httputil import send_json

HOST = '172.17.0.1'
PORT = 8080

ROUTES = {
    ('GET', '/api/health'): lambda h: send_json(h, 200, {'ok': True}),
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
    # 兼容旧前端路径
    ('GET', '/photos'): gallery.handle_photos,
    ('POST', '/upload'): gallery.handle_upload,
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
        try:
            handler(self)
        except Exception:
            sys.stderr.write('handler error: %s\n' % sys.exc_info()[1])
            send_json(self, 500, {'success': False, 'message': 'Server error'})

    def do_GET(self):
        self._dispatch('GET')

    def do_POST(self):
        self._dispatch('POST')


if __name__ == '__main__':
    server = ThreadingHTTPServer((HOST, PORT), ApiHandler)
    print('API gateway at http://%s:%s' % (HOST, PORT), flush=True)
    server.serve_forever()
