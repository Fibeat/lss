const starCanvas = document.getElementById('starCanvas');

function localStarField() {
    const count = window.innerWidth < 700 ? 70 : 130;
    const stars = [];
    for (let i = 0; i < count; i++) {
        const speed = 0.08 + Math.random() * 0.24;
        stars.push({
            x: Math.random(),
            y: Math.random(),
            r: 0.6 + Math.random() * 1.6,
            vx: speed * 0.55,
            vy: speed * 0.18 + (Math.random() * 0.08 - 0.04),
            alpha: 0.35 + Math.random() * 0.6,
            twinkle: 0.6 + Math.random() * 1.8,
            color: ['#f7f4ff', '#ffe9c4', '#dce8ff', '#fff7ea'][i % 4]
        });
    }
    return {
        stars: stars,
        taurus: {
            stars: [
                { x: 0.58, y: 0.16, r: 2.8, color: '#e7f0ff' },
                { x: 0.64, y: 0.27, r: 1.7, color: '#dce6ff' },
                { x: 0.70, y: 0.40, r: 3.8, color: '#ffb56a' },
                { x: 0.76, y: 0.32, r: 2.1, color: '#ffe1a8' },
                { x: 0.80, y: 0.36, r: 1.6, color: '#eef3ff' },
                { x: 0.84, y: 0.44, r: 1.7, color: '#e8f1ff' },
                { x: 0.86, y: 0.35, r: 1.5, color: '#e8f1ff' },
                { x: 0.92, y: 0.17, r: 2.4, color: '#d5e4ff' },
                { x: 0.62, y: 0.48, r: 1.8, color: '#f0d4ff' }
            ],
            lines: [[0, 1], [1, 2], [2, 3], [3, 4], [4, 5], [3, 6], [6, 7], [2, 8]],
            pleiades: [
                [0.96, 0.12], [0.975, 0.10], [0.988, 0.14], [0.952, 0.15],
                [0.968, 0.16], [0.994, 0.11], [0.958, 0.11]
            ],
            label: { x: 0.62, y: 0.56, text: '金牛座', sub: 'TAURUS' },
            vx: 0.04,
            vy: 0.012
        }
    };
}

function wrap(v) {
    if (v > 1.12) return v - 1.24;
    if (v < -0.12) return v + 1.24;
    return v;
}

function startStarFlow(field) {
    if (!starCanvas || !starCanvas.getContext) return;
    const ctx = starCanvas.getContext('2d');
    const stars = (field.stars || []).map(function (s) {
        return Object.assign({}, s);
    });
    const taurus = field.taurus || localStarField().taurus;
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let tick = 0;

    function resize() {
        starCanvas.width = window.innerWidth;
        starCanvas.height = window.innerHeight;
    }

    function drawStar(x, y, r, color, alpha) {
        ctx.globalAlpha = alpha;
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(x, y, r, 0, Math.PI * 2);
        ctx.fill();
    }

    function paint() {
        const w = starCanvas.width;
        const h = starCanvas.height;
        ctx.clearRect(0, 0, w, h);
        ctx.fillStyle = '#040714';
        ctx.fillRect(0, 0, w, h);
        tick += 0.016;

        for (let i = 0; i < stars.length; i++) {
            const star = stars[i];
        if (!reduced) {
            star.x = wrap(star.x + star.vx / 520);
            star.y = wrap(star.y + star.vy / 520);
        }
            const pulse = 0.55 + 0.45 * Math.sin(tick * star.twinkle + i);
            drawStar(star.x * w, star.y * h, star.r, star.color, star.alpha * pulse);
        }

        if (!reduced) {
            taurus.groupX = (taurus.groupX || 0) + (taurus.vx || 0.04) / 720;
            taurus.groupY = (taurus.groupY || 0) + (taurus.vy || 0.012) / 720;
            if (taurus.groupX > 0.22) taurus.groupX = -0.78;
            if (taurus.groupY > 0.18) taurus.groupY = -0.12;
        }
        const sx = taurus.groupX || 0;
        const sy = taurus.groupY || 0;
        const points = (taurus.stars || []).map(function (p) {
            return { x: (p.x + sx) * w, y: (p.y + sy) * h, r: p.r, color: p.color };
        });

        ctx.globalAlpha = 0.78;
        ctx.strokeStyle = 'rgba(255, 210, 122, 0.7)';
        ctx.lineWidth = 1.6;
        ctx.lineCap = 'round';
        (taurus.lines || []).forEach(function (pair) {
            const a = points[pair[0]];
            const b = points[pair[1]];
            if (!a || !b) return;
            if (Math.abs(a.x - b.x) > w * 0.55 || Math.abs(a.y - b.y) > h * 0.55) return;
            ctx.beginPath();
            ctx.moveTo(a.x, a.y);
            ctx.lineTo(b.x, b.y);
            ctx.stroke();
        });

        points.forEach(function (p) {
            if (p.r > 3) {
                ctx.globalAlpha = 0.28;
                ctx.fillStyle = p.color;
                ctx.beginPath();
                ctx.arc(p.x, p.y, p.r * 4.2, 0, Math.PI * 2);
                ctx.fill();
            }
            drawStar(p.x, p.y, p.r, p.color, 1);
        });

        (taurus.pleiades || []).forEach(function (p) {
            drawStar((p[0] + sx) * w, (p[1] + sy) * h, 1.3, '#f7fbff', 0.9);
        });

        const label = taurus.label || {};
        ctx.globalAlpha = 0.9;
        ctx.fillStyle = '#f7d9a0';
        ctx.font = '28px KaiTi, STKaiti, serif';
        ctx.fillText(label.text || '金牛座', (label.x || 0.62) * w + sx * w, (label.y || 0.56) * h + sy * h);
        ctx.font = '12px Segoe UI, sans-serif';
        ctx.fillStyle = 'rgba(247,217,160,0.8)';
        ctx.fillText(label.sub || 'TAURUS', (label.x || 0.62) * w + sx * w, (label.y || 0.56) * h + sy * h + 20);
        ctx.globalAlpha = 1;

        if (!reduced) requestAnimationFrame(paint);
    }

    resize();
    window.addEventListener('resize', resize);
    paint();
}

async function loadStarFlow() {
    let field = null;
    try {
        const response = await fetch('/api/stars/field');
        if (response.ok) field = await response.json();
    } catch (e) {}
    if (!field || !Array.isArray(field.stars) || !field.stars.length) {
        field = localStarField();
    }
    startStarFlow(field);
}

loadStarFlow();
