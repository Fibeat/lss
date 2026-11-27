const LOCAL_KEY = 'huayue-gems-photos';
const photoGrid = document.getElementById('photoGrid');
const statusText = document.getElementById('statusText');
const uploadInput = document.getElementById('imageUpload');
const confirmMask = document.getElementById('confirmMask');
const confirmCancel = document.getElementById('confirmCancel');
const confirmOk = document.getElementById('confirmOk');
const SLOT_COUNT = 9;

let photos = [];
let pendingDelete = null;

function setStatus(message) {
    if (statusText) statusText.textContent = message || '';
}

function readLocalPhotos() {
    try {
        const saved = window.LSS_GUEST ? null : JSON.parse(localStorage.getItem(LOCAL_KEY));
        return Array.isArray(saved) ? saved : [];
    } catch (e) {
        return [];
    }
}

function saveLocalPhotos(list) {
    try {
        localStorage.setItem(LOCAL_KEY, JSON.stringify(list));
    } catch (e) {
        console.log('本地相册存储失败');
    }
}

function renderGrid(list) {
    photos = Array.isArray(list) ? list.slice() : [];
    if (!photoGrid) return;
    const cells = Math.max(SLOT_COUNT, Math.ceil(photos.length / 3) * 3 || SLOT_COUNT);
    photoGrid.innerHTML = '';
    for (let i = 0; i < cells; i++) {
        const cell = document.createElement('div');
        cell.className = 'grid-cell';
        const item = photos[i];
        if (item && item.src) {
            const img = document.createElement('img');
            img.loading = 'lazy';
            img.decoding = 'async';
            img.src = window.LSS_IMG ? window.LSS_IMG.thumb(item.src) : item.src;
            img.alt = '彩宝';
            img.addEventListener('error', function () {
                if (window.LSS_IMG) window.LSS_IMG.fallback(img, item.src);
            });
            cell.appendChild(img);
            const del = document.createElement('button');
            del.type = 'button';
            del.className = 'cell-delete';
            del.setAttribute('aria-label', '删除这张照片');
            del.innerHTML = '<i class="fas fa-trash-alt"></i>';
            del.addEventListener('click', function (event) {
                event.stopPropagation();
                askDelete(item);
            });
            cell.appendChild(del);
        } else {
            cell.classList.add('is-empty');
        }
        photoGrid.appendChild(cell);
    }
}

function readFilesAsPhotos(files) {
    return Promise.all(files.map(function (file) {
        return new Promise(function (resolve, reject) {
            const reader = new FileReader();
            reader.onload = function () {
                resolve({ name: 'Caibao', src: reader.result, title: 'Caibao' });
            };
            reader.onerror = reject;
            reader.readAsDataURL(file);
        });
    }));
}

async function loadPhotosFromServer() {
    setStatus('Loading…');
    try {
        const response = await fetch('/api/gems/photos');
        if (!response.ok) throw new Error('load failed');
        const serverPhotos = await response.json();
        if (Array.isArray(serverPhotos)) {
            renderGrid(serverPhotos);
            setStatus('');
            return;
        }
    } catch (e) {}
    const localPhotos = readLocalPhotos();
    renderGrid(localPhotos);
    setStatus('');
}

if (uploadInput) {
    uploadInput.addEventListener('change', async function () {
        const files = Array.from(uploadInput.files || []).filter(function (file) {
            return file.type.startsWith('image/');
        });
        if (!files.length) return;
        setStatus('Uploading…');
        const formData = new FormData();
        files.forEach(function (file) { formData.append('photo', file); });
        let uploadedToServer = false;
        try {
            const response = await fetch('/api/gems/upload', { method: 'POST', body: formData });
            const text = await response.text();
            let result = {};
            try { result = JSON.parse(text); } catch (err) {}
            if (response.ok && result.success) {
                uploadedToServer = true;
                await loadPhotosFromServer();
                if (window.showToast) showToast('Photo saved');
                setStatus('');
            }
        } catch (e) {}

        if (!uploadedToServer) {
            try {
                const newPhotos = await readFilesAsPhotos(files);
                const merged = photos.concat(newPhotos);
                saveLocalPhotos(merged);
                renderGrid(merged);
                if (window.showToast) showToast('Photo saved');
                setStatus('');
            } catch (e) {
                setStatus('Upload failed');
            }
        }
        uploadInput.value = '';
    });
}

function fileNameOf(item) {
    if (!item || !item.src) return '';
    try {
        return decodeURIComponent(String(item.src).split('/').pop().split('?')[0]);
    } catch (e) {
        return String(item.src).split('/').pop().split('?')[0];
    }
}

function closeConfirm() {
    pendingDelete = null;
    if (confirmMask) confirmMask.hidden = true;
}

function askDelete(item) {
    pendingDelete = item;
    if (confirmMask) confirmMask.hidden = false;
}

async function deletePhoto(item) {
    const src = item && item.src;
    if (!src) return;
    const filename = fileNameOf(item);
    const isLocal = src.indexOf('data:') === 0;
    if (!isLocal && filename) {
        try {
            const response = await fetch('/api/gems/delete', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ file: filename })
            });
            const result = await response.json();
            if (!response.ok || !result.success) {
                setStatus('删除失败');
                return;
            }
            await loadPhotosFromServer();
            if (window.showToast) showToast('已删除');
            return;
        } catch (e) {
            setStatus('删除失败');
            return;
        }
    }
    const next = photos.filter(function (photo) { return photo.src !== src; });
    saveLocalPhotos(next);
    renderGrid(next);
    if (window.showToast) showToast('已删除');
}

if (confirmCancel) confirmCancel.addEventListener('click', closeConfirm);
if (confirmOk) {
    confirmOk.addEventListener('click', async function () {
        const item = pendingDelete;
        closeConfirm();
        if (item) await deletePhoto(item);
    });
}
if (confirmMask) {
    confirmMask.addEventListener('click', function (event) {
        if (event.target === confirmMask) closeConfirm();
    });
}

loadPhotosFromServer();
