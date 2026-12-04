"""视频转码 worker：从 Redis 队列取任务，用 ffmpeg 生成 HLS（720p）与封面。

独立 systemd 服务 Lss-worker 运行，不占用网关请求线程。
队列：lss:video:jobs（LPUSH / BRPOP）
"""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

APPS = Path('/usr/local/nginx/html/apps')
sys.path.insert(0, str(APPS))

from shared import cache, db  # noqa: E402
from shared.settings import REDIS  # noqa: E402

import redis  # noqa: E402

# 共享配置里 socket_timeout=1，用 BRPOP 长轮询会超时，这里单独放宽
QUEUE = redis.Redis(**dict(REDIS, socket_timeout=None, socket_connect_timeout=5))

ROOT = Path('/usr/local/nginx/html')
QUEUE_KEY = 'lss:video:jobs'
QUEUE_BACKUP = 'lss:video:failed'


def log(message):
    sys.stdout.write('[%s] %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), message))
    sys.stdout.flush()


def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return 'ffmpeg'


def probe(text):
    duration = None
    size = None
    match = re.search(r'Duration: (\d+):(\d+):(\d+\.?\d*)', text or '')
    if match:
        h, m, s = match.groups()
        duration = int(h) * 3600 + int(m) * 60 + float(s)
    match = re.search(r'Video: .*?(\d{2,5})x(\d{2,5})', text or '')
    if match:
        size = (int(match.group(1)), int(match.group(2)))
    return duration, size


def transcode(src, folder, video_id):
    ffmpeg = ffmpeg_exe()
    playlist = folder / 'index.m3u8'
    segment = folder / 'seg_%03d.ts'
    poster = folder / 'poster.jpg'
    cmd = [
        ffmpeg, '-y', '-hide_banner', '-i', str(src),
        '-vf', "scale='min(1280,iw)':-2",
        '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23',
        '-c:a', 'aac', '-b:a', '128k', '-ac', '2',
        '-hls_time', '6', '-hls_playlist_type', 'vod',
        '-hls_segment_filename', str(segment), str(playlist),
    ]
    log('video#%s ffmpeg start %s' % (video_id, src.name))
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    full = proc.stderr or ''
    stderr = full[-4000:]
    if proc.returncode != 0 or not playlist.is_file():
        raise RuntimeError('ffmpeg 失败：' + (stderr.strip().splitlines() or ['未知错误'])[-1][:200])

    # Duration / 分辨率在输出开头，必须用完整输出解析
    duration, size = probe(full)

    poster_cmd = [
        ffmpeg, '-y', '-hide_banner', '-ss', '1', '-i', str(src),
        '-frames:v', '1', '-vf', 'scale=640:-2', '-q:v', '4', str(poster),
    ]
    subprocess.run(poster_cmd, capture_output=True, text=True, timeout=120)
    return duration, size, playlist, poster


def process(video_id):
    with db.cursor() as cur:
        cur.execute(
            'SELECT id, owner_id, filename, rel_path, url, title, status '
            'FROM video WHERE id = %s', (video_id,),
        )
        row = cur.fetchone()
    if not row:
        log('video#%s 不存在，跳过' % video_id)
        return
    if row['status'] == 'ready':
        return
    src = ROOT / row['rel_path']
    if not src.is_file():
        _fail(video_id, '源文件已丢失')
        return
    folder = src.parent
    try:
        duration, size, playlist, poster = transcode(src, folder, video_id)
    except Exception as exc:
        log('video#%s 失败 %r' % (video_id, exc))
        _fail(video_id, str(exc)[:250])
        return

    rel = playlist.relative_to(ROOT).as_posix()
    hls = '/' + rel
    poster_url = None
    if poster.is_file():
        poster_url = '/' + poster.relative_to(ROOT).as_posix()
    seconds = round(duration, 1) if duration else None
    with db.cursor() as cur:
        cur.execute(
            'UPDATE video SET duration = %s, width = %s, height = %s, poster = %s, '
            "hls_path = %s, status = 'ready', error = NULL WHERE id = %s",
            (seconds, size[0] if size else None, size[1] if size else None,
             poster_url, hls, video_id),
        )
        cur.execute(
            "UPDATE media SET duration = %s, poster = %s, hls_path = %s, status = 'ready' "
            "WHERE source = 'video' AND source_id = %s",
            (seconds, poster_url, hls, video_id),
        )
    log('video#%s done %ss %s' % (video_id, seconds, hls))


def _fail(video_id, message):
    with db.cursor() as cur:
        cur.execute("UPDATE video SET status = 'failed', error = %s WHERE id = %s",
                    (message, video_id))
        cur.execute("UPDATE media SET status = 'failed' WHERE source = 'video' AND source_id = %s",
                    (video_id,))


def main():
    log('worker 启动，队列 %s' % QUEUE_KEY)
    while True:
        try:
            item = QUEUE.brpop(QUEUE_KEY, timeout=5)
        except Exception as exc:
            log('Redis 异常 %r，5 秒后重试' % (exc,))
            time.sleep(5)
            continue
        if not item:
            continue
        try:
            process(int(item[1]))
        except Exception as exc:
            log('任务异常 %r' % (exc,))


if __name__ == '__main__':
    main()
