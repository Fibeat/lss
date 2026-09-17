from pathlib import Path

from shared.httputil import list_images, read_multipart_files, save_image_files, send_json

ROOT = Path('/usr/local/nginx/html')
UPLOAD_DIR = ROOT / 'uploads' / 'gallery'
URL_PREFIX = '/uploads/gallery'

PHOTO_EXTRA = {
    'title': '花好月圆',
    'text': '每一张照片都记住了我们一起走过的那个温柔瞬间。',
    'date': '2026 · 记忆',
    'mood': '永远陪伴',
    'memories': [
        {'date': '2026.09.10', 'text': '和你一起写下第一份回忆'},
        {'date': '以后', 'text': '继续把每一个温柔瞬间记下来'}
    ]
}


def handle_photos(handler):
    send_json(handler, 200, list_images(UPLOAD_DIR, URL_PREFIX, PHOTO_EXTRA))


def handle_upload(handler):
    files, error = read_multipart_files(handler)
    if error:
        send_json(handler, 400, {'success': False, 'message': error})
        return
    uploaded = save_image_files(files or [], UPLOAD_DIR, URL_PREFIX)
    if not uploaded:
        send_json(handler, 400, {'success': False, 'message': '没有可保存的图片'})
        return
    send_json(handler, 200, {'success': True, 'files': uploaded})
