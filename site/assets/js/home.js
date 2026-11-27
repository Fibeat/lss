const fallbackScenes = [
    {
        type: '月光篇章',
        title: '花好月圆',
        subtitle: '相约时光，赏一轮清辉',
        description: '把思念安放在静谧的夜色里，用月光照亮每一个温暖的日常。',
        tagDate: '2026 · 中秋',
        tagMoon: '月圆人团聚',
        icon: '✦ ☼ ✧',
        name: '花好月圆',
        dateTxt: '中秋佳节'
    }
];

const sceneType = document.getElementById('sceneType');
const sceneTitle = document.getElementById('sceneTitle');
const sceneSubtitle = document.getElementById('sceneSubtitle');
const sceneDescription = document.getElementById('sceneDescription');
const sceneDate = document.getElementById('sceneDate');
const sceneMoon = document.getElementById('sceneMoon');
const sceneIcon = document.getElementById('sceneIcon');
const sceneName = document.getElementById('sceneName');
const sceneDateTxt = document.getElementById('sceneDateTxt');
const dotPanel = document.getElementById('dotPanel');
const prevBtn = document.getElementById('prevBtn');
const nextBtn = document.getElementById('nextBtn');

let scenes = fallbackScenes.slice();
let currentIndex = 0;
let timer = null;

function renderScene(index) {
    const item = scenes[index];
    currentIndex = index;
    sceneType.textContent = item.type;
    sceneTitle.textContent = item.title;
    sceneSubtitle.textContent = item.subtitle;
    sceneDescription.textContent = item.description;
    sceneDate.textContent = item.tagDate;
    sceneMoon.textContent = item.tagMoon;
    sceneIcon.textContent = item.icon;
    sceneName.textContent = item.name;
    sceneDateTxt.textContent = item.dateTxt;
    Array.from(document.querySelectorAll('.dot')).forEach((dot, i) => {
        dot.classList.toggle('active', i === index);
    });
}

function nextScene() {
    renderScene((currentIndex + 1) % scenes.length);
}

function previousScene() {
    renderScene((currentIndex - 1 + scenes.length) % scenes.length);
}

function startAuto() {
    clearInterval(timer);
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduce || scenes.length < 2) return;
    timer = setInterval(nextScene, 5600);
}

function buildDots() {
    dotPanel.innerHTML = '';
    scenes.forEach((item, index) => {
        const dot = document.createElement('button');
        dot.className = 'dot' + (index === 0 ? ' active' : '');
        dot.type = 'button';
        dot.setAttribute('aria-label', '切换到' + item.title);
        dot.addEventListener('click', () => {
            renderScene(index);
            startAuto();
        });
        dotPanel.appendChild(dot);
    });
}

prevBtn.addEventListener('click', () => {
    previousScene();
    startAuto();
});
nextBtn.addEventListener('click', () => {
    nextScene();
    startAuto();
});

const moonPerson = document.getElementById('moonPerson');
const skyPerson = document.getElementById('skyPerson');
const moonUpload = document.getElementById('moonUpload');
const DEFAULT_MOON_PHOTO = '/uploads/gallery/63a402ff-50e4-48b8-ba3b-ff0087fb8d56.jpg';
const MOON_STORE = 'huayue-moon-photo';

function setMoonPhoto(src) {
    if (!src) return;
    const shown = window.LSS_IMG ? window.LSS_IMG.view(src) : src;
    if (moonPerson) {
        moonPerson.onerror = function () { if (window.LSS_IMG) window.LSS_IMG.fallback(moonPerson, src); };
        moonPerson.src = shown;
    }
    if (skyPerson) {
        skyPerson.onerror = function () { if (window.LSS_IMG) window.LSS_IMG.fallback(skyPerson, src); };
        skyPerson.src = shown;
    }
}

async function loadMoonPhoto() {
    try {
        const response = await fetch('/api/home/moon');
        if (response.ok) {
            const photo = await response.json();
            if (photo && photo.src) {
                setMoonPhoto(photo.src);
                return;
            }
        }
    } catch (e) {}
    const local = window.LSS_GUEST ? null : localStorage.getItem(MOON_STORE);
    setMoonPhoto(local || DEFAULT_MOON_PHOTO);
}

if (moonUpload) {
    moonUpload.addEventListener('change', async function () {
        const file = (moonUpload.files || [])[0];
        if (!file || !file.type.startsWith('image/')) return;
        const formData = new FormData();
        formData.append('photo', file);
        let done = false;
        try {
            const response = await fetch('/api/home/moon', { method: 'POST', body: formData });
            const result = await response.json();
            if (response.ok && result.success) {
                await loadMoonPhoto();
                done = true;
                if (window.showToast) showToast('已放到月亮上');
            }
        } catch (e) {}
        if (!done) {
            const reader = new FileReader();
            reader.onload = function () {
                localStorage.setItem(MOON_STORE, reader.result);
                setMoonPhoto(reader.result);
                if (window.showToast) showToast('已放到月亮上');
            };
            reader.readAsDataURL(file);
        }
        moonUpload.value = '';
    });
}

async function init() {
    try {
        const response = await fetch('/assets/data/scenes.json?v=20261008a');
        if (response.ok) {
            const data = await response.json();
            if (Array.isArray(data) && data.length) scenes = data;
        }
    } catch (e) {
        scenes = fallbackScenes.slice();
    }
    buildDots();
    renderScene(0);
    startAuto();
    loadMoonPhoto();
}

init();
