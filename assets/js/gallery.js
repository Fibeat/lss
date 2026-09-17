function escapeHtml(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (ch) {
        return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[ch];
    });
}

function createSvgDataURL(colorA, colorB, text) {
    const svg = "<svg xmlns='http://www.w3.org/2000/svg' width='900' height='640'>"
        + "<defs><linearGradient id='g' x1='0' x2='1' y1='0' y2='1'><stop offset='0' stop-color='" + colorA + "'/><stop offset='1' stop-color='" + colorB + "'/></linearGradient></defs>"
        + "<rect width='900' height='640' fill='url(#g)'/>"
        + "<circle cx='730' cy='120' r='90' fill='rgba(255,255,250,0.92)'/>"
        + "<text x='120' y='270' font-family='KaiTi,Arial' font-size='50' fill='white'>" + text + "</text>"
        + "</svg>";
    return 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
}

const defaultScenes = [{
    name: '花月故事',
    src: createSvgDataURL('#f3b968', '#3c556e', '花月故事'),
    title: '花好月圆',
    text: '每一次相遇，都是一页温柔的日记；每一张照片，都是一段被记住的时间。',
    date: '2026 · 记忆',
    mood: '永远陪伴',
    memories: [
        { date: '2026.09.10', text: '第一次说“我喜欢你”' },
        { date: '2026.09.11', text: '一起吃了那顿很晚的夜宵' },
        { date: '以后', text: '继续写下我们的每一天' }
    ]
}];

const galleryPhoto = document.getElementById('galleryPhoto');
const galleryPhotoNext = document.getElementById('galleryPhotoNext');
const photoName = document.getElementById('photoName');
const photoCounter = document.getElementById('photoCounter');
const galleryTitle = document.getElementById('galleryTitle');
const storyText = document.getElementById('storyText');
const storyDate = document.getElementById('storyDate');
const storyMood = document.getElementById('storyMood');
const memoryList = document.getElementById('memoryList');
const statusText = document.getElementById('statusText');
const prevPhoto = document.getElementById('prevPhoto');
const nextPhoto = document.getElementById('nextPhoto');
const uploadInput = document.getElementById('imageUpload');

let photos = defaultScenes.slice();
let currentIndex = 0;
let timer = null;
let frontLayer = galleryPhoto;
let backLayer = galleryPhotoNext;
let transitionToken = 0;

function setStatus(message) {
    if (statusText) statusText.textContent = message || '';
}

function applyPhotoMeta(item) {
    photoName.textContent = item.name || '花月故事';
    galleryTitle.textContent = item.title || '花好月圆';
    storyText.textContent = item.text || '每一次相遇，都是一页温柔的日记。';
    storyDate.textContent = item.date || '2026 · 记忆';
    storyMood.textContent = item.mood || '永远陪伴';
    const memories = Array.isArray(item.memories) && item.memories.length
        ? item.memories
        : [{ date: '以后', text: '继续写下我们的每一天' }];
    memoryList.innerHTML = memories.map(function (m) {
        return '<li><span class="memory-date">' + escapeHtml(m.date || '回忆')
            + '</span><span class="memory-text">' + escapeHtml(m.text || '') + '</span></li>';
    }).join('');
    photoCounter.textContent = (currentIndex + 1) + ' / ' + photos.length;
}

function revealIncoming(incoming, current, instant) {
    applyPhotoMeta(photos[currentIndex]);
    if (instant) {
        incoming.style.transition = 'none';
        current.style.transition = 'none';
    }
    incoming.classList.add('is-active');
    current.classList.remove('is-active');
    if (instant) {
        incoming.offsetHeight;
        incoming.style.transition = '';
        current.style.transition = '';
    }
    frontLayer = incoming;
    backLayer = current;
}

function renderPhoto(index, instant) {
    if (!photos.length) return;
    currentIndex = (index + photos.length) % photos.length;
    const item = photos[currentIndex];
    const token = ++transitionToken;
    const incoming = backLayer;
    const current = frontLayer;
    const show = function () {
        if (token !== transitionToken) return;
        revealIncoming(incoming, current, instant);
    };
    incoming.onload = null;
    incoming.onerror = null;
    if (incoming.getAttribute('src') === item.src) {
        show();
        return;
    }
    incoming.onload = function () {
        incoming.onload = null;
        incoming.onerror = null;
        show();
    };
    incoming.onerror = function () {
        incoming.onload = null;
        incoming.onerror = null;
        show();
    };
    incoming.src = item.src;
    if (incoming.complete && incoming.naturalWidth) {
        incoming.onload = null;
        incoming.onerror = null;
        show();
    }
}

async function loadPhotosFromServer() {
    setStatus('正在读取相册…');
    try {
        const response = await fetch('/api/gallery/photos');
        if (!response.ok) throw new Error('load failed');
        const serverPhotos = await response.json();
        if (Array.isArray(serverPhotos) && serverPhotos.length) {
            photos = serverPhotos.map(function (item, i) {
                return {
                    name: item.name || '相册照片 ' + (i + 1),
                    src: item.src,
                    title: item.title || '花好月圆',
                    text: item.text || '每一张照片都记住了我们一起走过的那个温柔瞬间。',
                    date: item.date || '2026 · 记忆',
                    mood: item.mood || '永远陪伴',
                    memories: Array.isArray(item.memories) && item.memories.length ? item.memories : [
                        { date: '以后', text: '继续把每一个温柔瞬间记下来' }
                    ]
                };
            });
            setStatus('已从服务器载入 ' + photos.length + ' 张照片');
        } else {
            photos = defaultScenes.slice();
            setStatus('还没有上传照片，先看看默认画面');
        }
    } catch (e) {
        photos = defaultScenes.slice();
        setStatus('相册服务暂不可用，已显示默认画面');
    }
    currentIndex = 0;
    renderPhoto(currentIndex, true);
}

function nextPhotoSlide() {
    renderPhoto(currentIndex + 1);
}

function prevPhotoSlide() {
    renderPhoto(currentIndex - 1);
}

function startTimer() {
    clearInterval(timer);
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches || photos.length < 2) return;
    timer = setInterval(nextPhotoSlide, 4200);
}

nextPhoto.addEventListener('click', function () {
    nextPhotoSlide();
    startTimer();
});
prevPhoto.addEventListener('click', function () {
    prevPhotoSlide();
    startTimer();
});

uploadInput.addEventListener('change', async function () {
    const files = Array.from(uploadInput.files || []).filter(function (file) {
        return file.type.startsWith('image/');
    });
    if (!files.length) return;
    const formData = new FormData();
    files.forEach(function (file) { formData.append('photo', file); });
    setStatus('正在上传…');
    try {
        const response = await fetch('/api/gallery/upload', { method: 'POST', body: formData });
        const result = await response.json();
        if (!response.ok || !result.success) {
            const msg = result.message || '上传失败';
            setStatus(msg);
            if (window.showToast) showToast(msg);
            return;
        }
        await loadPhotosFromServer();
        startTimer();
        if (window.showToast) showToast('上传成功');
        setStatus('上传成功');
    } catch (e) {
        setStatus('上传失败');
        if (window.showToast) showToast('上传失败');
    }
    uploadInput.value = '';
});

loadPhotosFromServer().then(startTimer);
