function escapeHtml(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (ch) {
        return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[ch];
    });
}

const journalForm = document.getElementById('journalForm');
const journalDate = document.getElementById('journalDate');
const journalText = document.getElementById('journalText');
const memoryList = document.getElementById('memoryList');
const archiveList = document.getElementById('archiveList');
const photoArchiveList = document.getElementById('photoArchiveList');
const confirmMask = document.getElementById('confirmMask');
const confirmOk = document.getElementById('confirmOk');
const confirmCancel = document.getElementById('confirmCancel');
const JOURNAL_STORE = 'huayue-journal-notes';
const JOURNAL_ARCHIVE = 'huayue-journal-archive';

function todayValue() {
    const now = new Date();
    const month = String(now.getMonth() + 1).padStart(2, '0');
    const day = String(now.getDate()).padStart(2, '0');
    return now.getFullYear() + '-' + month + '-' + day;
}

function setLocalNotes(notes) {
    localStorage.setItem(JOURNAL_STORE, JSON.stringify(notes || []));
}

function readLocalNotes() {
    if (window.LSS_GUEST) return [];
    try {
        const data = JSON.parse(localStorage.getItem(JOURNAL_STORE) || '[]');
        return Array.isArray(data) ? data : [];
    } catch (e) {
        return [];
    }
}

function setLocalArchive(notes) {
    localStorage.setItem(JOURNAL_ARCHIVE, JSON.stringify(notes || []));
}

function readLocalArchive() {
    if (window.LSS_GUEST) return [];
    try {
        const data = JSON.parse(localStorage.getItem(JOURNAL_ARCHIVE) || '[]');
        return Array.isArray(data) ? data : [];
    } catch (e) {
        return [];
    }
}

function renderNotes(notes) {
    if (!memoryList) return;
    if (!notes.length) {
        memoryList.innerHTML = (window.LSS_GUEST
            ? '<li class="note-empty">访客账号看不到日记内容。</li>'
            : '<li class="note-empty">还没有写下日常，从今天开始记一笔吧。</li>');
        return;
    }
    memoryList.innerHTML = notes.map(function (item) {
        return '<li>'
            + '<span class="letter-date-label">' + escapeHtml(item.date || '今天') + '</span>'
            + '<button type="button" class="note-remove" data-id="' + escapeHtml(item.id || '') + '" aria-label="删除">×</button>'
            + '<span class="letter-text">' + escapeHtml(item.text || '') + '</span>'
            + '</li>';
    }).join('');
}

function renderArchive(notes) {
    if (!archiveList) return;
    if (!notes.length) {
        archiveList.innerHTML = '<li class="note-empty">还没有被拿下来的备份。</li>';
        return;
    }
    archiveList.innerHTML = notes.map(function (item) {
        return '<li>'
            + '<span class="letter-date-label">' + escapeHtml(item.date || '今天') + '</span>'
            + '<button type="button" class="note-restore" data-id="' + escapeHtml(item.id || '') + '">放回去</button>'
            + '<span class="letter-text">' + escapeHtml(item.text || '') + '</span>'
            + '</li>';
    }).join('');
}

function applyLists(notes, archive) {
    if (Array.isArray(notes)) {
        setLocalNotes(notes);
        renderNotes(notes);
    }
    if (Array.isArray(archive)) {
        setLocalArchive(archive);
        renderArchive(archive);
    }
}

function renderPhotoArchive(photos) {
    if (!photoArchiveList) return;
    if (!photos.length) {
        photoArchiveList.innerHTML = '<li class="note-empty">相册里还没有被拿下来的照片。</li>';
        return;
    }
    photoArchiveList.innerHTML = photos.map(function (item) {
        return '<li>'
            + '<img src="' + escapeHtml(item.src || '') + '" alt="' + escapeHtml(item.name || '相册照片') + '">'
            + '<span class="letter-date-label">' + escapeHtml(item.name || '相册照片') + '</span>'
            + '<button type="button" class="note-restore" data-file="' + escapeHtml(item.file || '') + '">放回相册</button>'
            + '</li>';
    }).join('');
}

async function loadPhotoArchive() {
    try {
        const response = await fetch('/api/gallery/photos/archive');
        if (response.ok) {
            const photos = await response.json();
            if (Array.isArray(photos)) {
                renderPhotoArchive(photos);
                return;
            }
        }
    } catch (e) {}
    renderPhotoArchive([]);
}

async function restorePhoto(file) {
    if (!file) return;
    try {
        const response = await fetch('/api/gallery/photos/restore', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ file: file })
        });
        const result = await response.json();
        if (response.ok && result.success) {
            renderPhotoArchive(Array.isArray(result.archive) ? result.archive : []);
            if (window.showToast) showToast('已放回相册');
            return;
        }
    } catch (e) {}
    if (window.showToast) showToast('放回失败');
}

async function loadArchive() {
    try {
        const response = await fetch('/api/gallery/notes/archive');
        if (response.ok) {
            const notes = await response.json();
            if (Array.isArray(notes)) {
                setLocalArchive(notes);
                renderArchive(notes);
                return;
            }
        }
    } catch (e) {}
    renderArchive(readLocalArchive());
}

async function loadNotes() {
    try {
        const response = await fetch('/api/gallery/notes');
        if (response.ok) {
            const notes = await response.json();
            if (Array.isArray(notes)) {
                const local = readLocalNotes();
                if (notes.length || !local.length) {
                    setLocalNotes(notes);
                    renderNotes(notes);
                } else {
                    renderNotes(local);
                }
                await loadArchive();
                await loadPhotoArchive();
                return;
            }
        }
    } catch (e) {}
    renderNotes(readLocalNotes());
    renderArchive(readLocalArchive());
    await loadPhotoArchive();
}

async function saveNote(date, text) {
    const localNote = { id: 'local-' + Date.now(), date: date, text: text };
    const notes = readLocalNotes();
    notes.unshift(localNote);
    setLocalNotes(notes);
    renderNotes(notes);
    try {
        const response = await fetch('/api/gallery/notes', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ date: date, text: text })
        });
        const result = await response.json();
        if (response.ok && result.success && Array.isArray(result.notes)) {
            applyLists(result.notes, result.archive);
            if (window.showToast) showToast('已记下，并做了备份');
            return;
        }
    } catch (e) {}
    if (window.showToast) showToast('已先记在这台电脑上');
}

function askDeleteConfirm() {
    return new Promise(function (resolve) {
        if (!confirmMask) {
            resolve(window.confirm('确定删除这条日记？原文会留在备份里。'));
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

async function removeNote(id) {
    if (!id) return;
    const sure = await askDeleteConfirm();
    if (!sure) return;
    const current = readLocalNotes();
    const removed = current.filter(function (item) { return String(item.id) === String(id); });
    const notes = current.filter(function (item) { return String(item.id) !== String(id); });
    const archive = removed.concat(readLocalArchive());
    setLocalNotes(notes);
    setLocalArchive(archive);
    renderNotes(notes);
    renderArchive(archive);
    try {
        const response = await fetch('/api/gallery/notes', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action: 'remove', id: id })
        });
        const result = await response.json();
        if (response.ok && result.success && Array.isArray(result.notes)) {
            applyLists(result.notes, result.archive);
        }
    } catch (e) {}
}

async function restoreNote(id) {
    if (!id) return;
    try {
        const response = await fetch('/api/gallery/notes', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action: 'restore', id: id })
        });
        const result = await response.json();
        if (response.ok && result.success && Array.isArray(result.notes)) {
            applyLists(result.notes, result.archive);
            if (window.showToast) showToast('已放回日记');
            return;
        }
    } catch (e) {}
    if (window.showToast) showToast('恢复失败');
}

if (journalDate) journalDate.value = todayValue();
loadNotes();

if (journalForm) {
    journalForm.addEventListener('submit', function (event) {
        event.preventDefault();
        const text = (journalText && journalText.value || '').trim();
        if (!text) {
            if (window.showToast) showToast('先写一点日常再记下');
            return;
        }
        saveNote((journalDate && journalDate.value) || todayValue(), text);
        if (journalText) journalText.value = '';
    });
}

if (memoryList) {
    memoryList.addEventListener('click', function (event) {
        const button = event.target.closest('.note-remove');
        if (!button) return;
        removeNote(button.getAttribute('data-id'));
    });
}

if (archiveList) {
    archiveList.addEventListener('click', function (event) {
        const button = event.target.closest('.note-restore');
        if (!button) return;
        restoreNote(button.getAttribute('data-id'));
    });
}

if (photoArchiveList) {
    photoArchiveList.addEventListener('click', function (event) {
        const button = event.target.closest('.note-restore');
        if (!button) return;
        restorePhoto(button.getAttribute('data-file'));
    });
}
