const canvas = document.getElementById('snowCanvas');
const ctx = canvas.getContext('2d');
const flakes = [];
const rememberBtn = document.getElementById('snowButton');
const fileInput = document.getElementById('snowImageUpload');
const remembered = document.getElementById('rememberedText');

function flakeCount() {
    return window.innerWidth < 700 ? 48 : 110;
}

function resizeCanvas() {
    canvas.width = window.innerWidth;
    canvas.height = window.innerHeight;
    flakes.length = 0;
    const total = flakeCount();
    for (let i = 0; i < total; i++) {
        flakes.push({
            x: Math.random() * canvas.width,
            y: Math.random() * canvas.height,
            radius: Math.random() * 2.4 + 1,
            speed: Math.random() * 1.5 + 0.8,
            wind: Math.random() * 0.4 - 0.2
        });
    }
}

function drawSnow() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const light = window.innerWidth < 700;
    for (let i = 0; i < flakes.length; i++) {
        const flake = flakes[i];
        flake.x += flake.wind;
        flake.y += flake.speed;
        if (flake.y > canvas.height + 4) {
            flake.y = -4;
            flake.x = Math.random() * canvas.width;
        }
        if (flake.x > canvas.width + 4) flake.x = -4;
        if (flake.x < -4) flake.x = canvas.width + 4;
        ctx.beginPath();
        ctx.fillStyle = 'rgba(255,255,255,0.8)';
        if (!light) {
            ctx.shadowColor = 'rgba(255,255,255,0.9)';
            ctx.shadowBlur = 8;
        }
        ctx.arc(flake.x, flake.y, flake.radius, 0, Math.PI * 2);
        ctx.fill();
        ctx.shadowBlur = 0;
    }
    requestAnimationFrame(drawSnow);
}

function applyBackground(src) {
    if (!src) return;
    document.body.style.backgroundImage =
        "linear-gradient(120deg, rgba(2,35,50,0.55), rgba(12,67,92,0.28)), url('" + src + "')";
    document.body.style.backgroundSize = 'cover';
    document.body.style.backgroundPosition = 'center';
    document.body.style.backgroundRepeat = 'no-repeat';
}

async function loadBackgroundFromServer() {
    try {
        const response = await fetch('/api/snow/background');
        if (!response.ok) return;
        const photo = await response.json();
        if (photo && photo.src) applyBackground(photo.src);
    } catch (e) {}
}

function showRemembered() {
    const saved = localStorage.getItem('huayue-snow-moment');
    if (saved && remembered) remembered.textContent = '已记住：' + saved;
}

rememberBtn.addEventListener('click', function () {
    const now = new Date();
    const stamp = now.getFullYear() + '.' + String(now.getMonth() + 1).padStart(2, '0') + '.'
        + String(now.getDate()).padStart(2, '0') + ' '
        + String(now.getHours()).padStart(2, '0') + ':' + String(now.getMinutes()).padStart(2, '0');
    localStorage.setItem('huayue-snow-moment', stamp);
    rememberBtn.innerHTML = '<i class="fas fa-heart"></i> 已记住';
    showRemembered();
    if (window.showToast) showToast('这一刻已经收下');
});

fileInput.addEventListener('change', async function () {
    const files = Array.from(fileInput.files || []).filter(function (file) {
        return file.type.startsWith('image/');
    });
    if (!files.length) return;
    const formData = new FormData();
    files.forEach(function (file) { formData.append('photo', file); });
    try {
        const response = await fetch('/api/snow/upload', { method: 'POST', body: formData });
        const result = await response.json();
        if (!response.ok || !result.success) {
            if (window.showToast) showToast(result.message || '上传失败');
            return;
        }
        await loadBackgroundFromServer();
        if (window.showToast) showToast('背景已更新');
    } catch (e) {
        if (window.showToast) showToast('上传失败');
    }
    fileInput.value = '';
});

window.addEventListener('resize', resizeCanvas);
resizeCanvas();
if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    drawSnow();
}
loadBackgroundFromServer();
showRemembered();
