function escapeHtml(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (ch) {
        return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[ch];
    });
}

function createSvgDataURL(colorA, colorB, text) {
    const svg = "<svg xmlns='http://www.w3.org/2000/svg' width='900' height='640'>"
        + "<rect width='900' height='640' fill='#070b18'/>"
        + "<circle cx='120' cy='90' r='1.2' fill='white' opacity='0.8'/>"
        + "<circle cx='260' cy='140' r='0.9' fill='white' opacity='0.6'/>"
        + "<circle cx='420' cy='70' r='1.1' fill='white' opacity='0.7'/>"
        + "<circle cx='700' cy='120' r='1.0' fill='white' opacity='0.65'/>"
        + "<circle cx='820' cy='200' r='0.8' fill='white' opacity='0.5'/>"
        + "<g stroke='rgba(255,214,160,0.5)' fill='none' stroke-width='1.4'>"
        + "<polyline points='560,160 610,230 640,290'/>"
        + "<polyline points='640,290 690,250 720,270 750,310'/>"
        + "<polyline points='690,250 780,150'/>"
        + "</g>"
        + "<circle cx='640' cy='290' r='5' fill='#ffb56a'/>"
        + "<circle cx='560' cy='160' r='3' fill='#e7f0ff'/>"
        + "<circle cx='780' cy='150' r='2.6' fill='#d5e4ff'/>"
        + "<text x='90' y='250' font-family='KaiTi,Arial' font-size='42' fill='#f7d9a0'>" + text + "</text>"
        + "<text x='90' y='300' font-family='KaiTi,Arial' font-size='22' fill='rgba(247,217,160,0.8)'>金牛座</text>"
        + "</svg>";
    return 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
}

const PHOTO_ORDER = [
    '63a402ff-50e4-48b8-ba3b-ff0087fb8d56.jpg',
    '9871ce1e-8c2d-49fb-8497-7caee6dfe42e.jpg',
    '2f37bb00-17d3-42c2-afc7-d6e4f43fc9b5.jpg',
    '3c497338-e87e-4f7f-8d05-a1ddbd2dd958.jpg',
    '46c971f9-85ac-43d9-8f81-890c97ba1327.jpg',
    '100adfea-9f00-4352-8470-629b47566290.jpg',
    'f1bf50d1-c6ca-4657-bce4-1a3dbbef73ac.jpg',
    'cf29c664-0d18-41a8-ad39-d6230334bca4.jpg'
];

const LOCKED_PHOTOS = {
    '63a402ff-50e4-48b8-ba3b-ff0087fb8d56.jpg': true
};

const PHOTO_NAMES = {
    '63a402ff-50e4-48b8-ba3b-ff0087fb8d56.jpg': '湖边的她',
    '3c497338-e87e-4f7f-8d05-a1ddbd2dd958.jpg': '夜色骑行',
    '9871ce1e-8c2d-49fb-8497-7caee6dfe42e.jpg': '暖冬时刻',
    '2f37bb00-17d3-42c2-afc7-d6e4f43fc9b5.jpg': '帅气的你',
    '46c971f9-85ac-43d9-8f81-890c97ba1327.jpg': '美丽的旗袍',
    '100adfea-9f00-4352-8470-629b47566290.jpg': '好看的你',
    'f1bf50d1-c6ca-4657-bce4-1a3dbbef73ac.jpg': '温暖的阳光',
    'cf29c664-0d18-41a8-ad39-d6230334bca4.jpg': '浪漫之约'
};

function photoFileName(src) {
    return String(src || '').split('/').pop();
}

function sortGalleryPhotos(list) {
    const rank = {};
    PHOTO_ORDER.forEach(function (name, index) {
        rank[name] = index;
    });
    return list.slice().sort(function (a, b) {
        const fileA = photoFileName(a.src);
        const fileB = photoFileName(b.src);
        const indexA = Object.prototype.hasOwnProperty.call(rank, fileA) ? rank[fileA] : 1000 + list.indexOf(a);
        const indexB = Object.prototype.hasOwnProperty.call(rank, fileB) ? rank[fileB] : 1000 + list.indexOf(b);
        return indexA - indexB;
    });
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
const statusText = document.getElementById('statusText');
const prevPhoto = document.getElementById('prevPhoto');
const nextPhoto = document.getElementById('nextPhoto');
const uploadInput = document.getElementById('imageUpload');
const deletePhoto = document.getElementById('deletePhoto');
const confirmMask = document.getElementById('confirmMask');
const confirmOk = document.getElementById('confirmOk');
const confirmCancel = document.getElementById('confirmCancel');

let photos = defaultScenes.slice();
let currentIndex = 0;
let timer = null;
let frontLayer = galleryPhoto;
let backLayer = galleryPhotoNext;
let transitionToken = 0;

function setStatus(message) {
    if (statusText) statusText.textContent = message || '';
}

function showGuestState() {
    var stage = document.querySelector('.photo-stage');
    if (stage) stage.style.display = '';
    var mine = window.LSS_ROLE === 'member';
    if (photoName) photoName.textContent = '还没有照片';
    if (galleryTitle) galleryTitle.textContent = '还没有照片';
    if (storyText) storyText.textContent = mine
        ? '点「上传照片」，把喜欢的瞬间放进来。'
        : '主人还没有上传照片，这里暂时是空的。';
    if (storyDate) storyDate.textContent = '';
    if (storyMood) storyMood.textContent = '';
    if (photoCounter) photoCounter.textContent = '0 / 0';
    ['prevPhoto', 'nextPhoto', 'deletePhoto'].forEach(function (id) {
        var el = document.getElementById(id);
        if (el) el.hidden = true;
    });
    setStatus('');
}

function applyPhotoMeta(item) {
    const storyName = item.name || '花月故事';
    photoName.textContent = storyName;
    galleryTitle.textContent = storyName;
    if (storyText) storyText.textContent = item.text || '每一次相遇，都是一页温柔的日记。';
    storyDate.textContent = item.date || '2026 · 记忆';
    storyMood.textContent = item.mood || '永远陪伴';
    photoCounter.textContent = (currentIndex + 1) + ' / ' + photos.length;
    if (deletePhoto) {
        const locked = isLockedPhoto(item);
        deletePhoto.hidden = locked;
        deletePhoto.disabled = locked;
    }
}

let referenceSize = { w: 1279, h: 1706 };

function fitPhotoFrame(img) {
    const stage = document.querySelector('.photo-stage');
    const panel = document.querySelector('.photo-panel');
    if (!stage) return;
    referenceSize = { w: 1279, h: 1706 };
    const maxW = Math.max(180, Math.min(420, (panel ? panel.clientWidth : 420) - 16));
    const maxH = Math.max(220, Math.min(620, Math.floor(window.innerHeight * 0.68)));
    const scale = Math.min(maxW / referenceSize.w, maxH / referenceSize.h);
    stage.style.width = Math.round(referenceSize.w * scale) + 'px';
    stage.style.height = Math.round(referenceSize.h * scale) + 'px';
    stage.style.aspectRatio = referenceSize.w + ' / ' + referenceSize.h;
    if (img) {
        img.style.width = '100%';
        img.style.height = '100%';
        img.style.maxWidth = 'none';
        img.style.maxHeight = 'none';
        img.style.objectFit = 'contain';
        img.style.objectPosition = 'center center';
    }
}

function revealIncoming(incoming, current, instant) {
    applyPhotoMeta(photos[currentIndex]);
    fitPhotoFrame(incoming);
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
    var fullSrc = item.src;
    var viewSrc = window.LSS_IMG ? window.LSS_IMG.view(fullSrc) : fullSrc;
    var retried = false;
    if (incoming.getAttribute('src') === viewSrc) {
        show();
        return;
    }
    incoming.onload = function () {
        incoming.onload = null;
        incoming.onerror = null;
        show();
    };
    incoming.onerror = function () {
        if (!retried && viewSrc !== fullSrc) {
            retried = true;
            incoming.src = fullSrc;
            return;
        }
        incoming.onload = null;
        incoming.onerror = null;
        show();
    };
    incoming.src = viewSrc;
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
            photos = sortGalleryPhotos(serverPhotos).map(function (item, i) {
                const fileName = photoFileName(item.src);
                const storyName = PHOTO_NAMES[fileName] || item.name || '相册照片 ' + (i + 1);
                return {
                    name: storyName,
                    src: item.src,
                    title: storyName,
                    text: item.text || '每一张照片都记住了我们一起走过的那个温柔瞬间。',
                    date: item.date || '2026 · 记忆',
                    mood: item.mood || '永远陪伴',
                    memories: Array.isArray(item.memories) && item.memories.length ? item.memories : [
                        { date: '以后', text: '继续把每一个温柔瞬间记下来' }
                    ]
                };
            });
            setStatus('已从服务器载入 ' + photos.length + ' 张照片');
        } else if (window.LSS_GUEST || window.LSS_ROLE === 'member') {
            photos = [];
        } else {
            photos = defaultScenes.slice();
            setStatus('还没有上传照片，先看看默认画面');
        }
    } catch (e) {
        photos = (window.LSS_GUEST || window.LSS_ROLE === 'member') ? [] : defaultScenes.slice();
        setStatus('相册服务暂不可用，已显示默认画面');
    }
    currentIndex = 0;
    if ((window.LSS_GUEST || window.LSS_ROLE === 'member') && !photos.length) {
        showGuestState();
        return;
    }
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

function isLockedPhoto(item) {
    const fileName = photoFileName(item && item.src);
    return Boolean(LOCKED_PHOTOS[fileName] || (item && item.name === '湖边的她'));
}

function isServerPhoto(item) {
    return item && String(item.src || '').indexOf('/uploads/gallery/') === 0;
}

function askDeleteConfirm() {
    return new Promise(function (resolve) {
        if (!confirmMask) {
            resolve(window.confirm('确定从相册拿掉这张照片？原图会留在备份里。'));
            return;
        }
        confirmMask.hidden = false;
        function finish(ok) {
            confirmMask.hidden = true;
            confirmOk.removeEventListener('click', onOk);
            confirmCancel.removeEventListener('click', onCancel);
            confirmMask.removeEventListener('click', onMask);
            resolve(ok);
        }
        function onOk() { finish(true); }
        function onCancel() { finish(false); }
        function onMask(event) {
            if (event.target === confirmMask) finish(false);
        }
        confirmOk.addEventListener('click', onOk);
        confirmCancel.addEventListener('click', onCancel);
        confirmMask.addEventListener('click', onMask);
    });
}

if (deletePhoto) {
    deletePhoto.addEventListener('click', async function () {
        const item = photos[currentIndex];
        if (isLockedPhoto(item)) {
            if (window.showToast) showToast('「湖边的她」不能删除');
            return;
        }
        if (!isServerPhoto(item)) {
            if (window.showToast) showToast('这张是默认画面，不用删');
            return;
        }
        const sure = await askDeleteConfirm();
        if (!sure) return;
        setStatus('正在从相册拿掉…');
        try {
            const response = await fetch('/api/gallery/photos/delete', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ file: photoFileName(item.src) })
            });
            const result = await response.json();
            if (!response.ok || !result.success) {
                setStatus(result.message || '删除失败');
                return;
            }
            await loadPhotosFromServer();
            startTimer();
            if (window.showToast) showToast('已拿掉，备份在回忆页');
            setStatus('已放入备份，可在回忆页放回去');
        } catch (e) {
            setStatus('删除失败');
        }
    });
}

window.addEventListener('resize', function () {
    if (frontLayer) fitPhotoFrame(frontLayer);
});

loadPhotosFromServer().then(startTimer);
