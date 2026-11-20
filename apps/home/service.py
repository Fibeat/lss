from pathlib import Path

from shared import access
from shared import photodb
from shared.httputil import list_images, read_multipart_files, save_image_files, send_json

ROOT = Path('/usr/local/nginx/html')
UPLOAD_DIR = ROOT / 'uploads' / 'home'
URL_PREFIX = '/uploads/home'


def handle_moon(handler):
    if access.empty_object(handler):
        return
    photos = list_images(UPLOAD_DIR, URL_PREFIX)
    payload = photos[0] if photos else {}
    send_json(handler, 200, payload)


def handle_upload(handler):
    if access.guard_write(handler):
        return
    files, error = read_multipart_files(handler)
    if error:
        send_json(handler, 400, {'success': False, 'message': error})
        return
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    for old in UPLOAD_DIR.iterdir():
        if old.is_file():
            old.unlink()
    uploaded = save_image_files(files or [], UPLOAD_DIR, URL_PREFIX)
    if not uploaded:
        send_json(handler, 400, {'success': False, 'message': '没有可保存的图片'})
        return
    photodb.replace_single('home', Path(uploaded[0]['src']).name, '月亮')
    send_json(handler, 200, {'success': True, 'files': uploaded})
