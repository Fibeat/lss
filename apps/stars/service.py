import random

from shared.httputil import send_json

# 金牛座相对坐标（0-1），含毕宿五与双角
TAURUS_STARS = [
    {'id': 'elnath', 'x': 0.58, 'y': 0.16, 'r': 2.8, 'color': '#e7f0ff'},
    {'id': 'tau', 'x': 0.64, 'y': 0.27, 'r': 1.7, 'color': '#dce6ff'},
    {'id': 'aldebaran', 'x': 0.70, 'y': 0.40, 'r': 3.8, 'color': '#ffb56a'},
    {'id': 'ain', 'x': 0.76, 'y': 0.32, 'r': 2.1, 'color': '#ffe1a8'},
    {'id': 'delta', 'x': 0.80, 'y': 0.36, 'r': 1.6, 'color': '#eef3ff'},
    {'id': 'gamma', 'x': 0.84, 'y': 0.44, 'r': 1.7, 'color': '#e8f1ff'},
    {'id': 'theta', 'x': 0.86, 'y': 0.35, 'r': 1.5, 'color': '#e8f1ff'},
    {'id': 'zeta', 'x': 0.92, 'y': 0.17, 'r': 2.4, 'color': '#d5e4ff'},
    {'id': 'lambda', 'x': 0.62, 'y': 0.48, 'r': 1.8, 'color': '#f0d4ff'},
]

TAURUS_LINES = [
    [0, 1], [1, 2], [2, 3], [3, 4], [4, 5], [3, 6], [6, 7], [2, 8]
]

PLEIADES = [
    [0.96, 0.12], [0.975, 0.10], [0.988, 0.14], [0.952, 0.15],
    [0.968, 0.16], [0.994, 0.11], [0.958, 0.11]
]


def _star_count(width):
    if width < 700:
        return 70
    if width < 1200:
        return 110
    return 150


def build_star_field(width=1600, height=900, count=None):
    count = count or _star_count(width)
    stars = []
    for i in range(count):
        speed = random.uniform(0.08, 0.32)
        stars.append({
            'x': round(random.random(), 4),
            'y': round(random.random(), 4),
            'r': round(random.uniform(0.6, 2.2), 2),
            'vx': round(speed * 0.55, 4),
            'vy': round(speed * 0.18 + random.uniform(-0.04, 0.04), 4),
            'alpha': round(random.uniform(0.35, 0.95), 2),
            'twinkle': round(random.uniform(0.6, 2.4), 2),
            'color': random.choice(['#f7f4ff', '#ffe9c4', '#dce8ff', '#fff7ea'])
        })
    return {
        'name': '金牛座星空',
        'constellation': 'Taurus',
        'stars': stars,
        'taurus': {
            'stars': TAURUS_STARS,
            'lines': TAURUS_LINES,
            'pleiades': PLEIADES,
            'label': {'x': 0.62, 'y': 0.56, 'text': '金牛座', 'sub': 'TAURUS'},
            'vx': 0.04,
            'vy': 0.012
        }
    }


def handle_field(handler):
    send_json(handler, 200, build_star_field())
