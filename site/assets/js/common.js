/* ---- LSS 角色识别：决定访客版 / 完整版 ---- */
(function () {
    function readCookie(name) {
        var match = document.cookie.match(new RegExp('(?:^|;\\s*)' + name + '=([^;]*)'));
        return match ? decodeURIComponent(match[1]) : '';
    }
    var role = readCookie('lss_role');
    var guest = role === 'member';
    window.LSS_ROLE = role;
    window.LSS_GUEST = guest;
    document.documentElement.className += guest ? ' is-guest' : ' is-member';
    if (guest) {
        try {
            ['huayue-journal-notes', 'huayue-journal-archive', 'huayue-gems-photos',
             'huayue-moon-photo', 'huayue-snow-moment'].forEach(function (key) {
                localStorage.removeItem(key);
            });
        } catch (e) {}
    }
})();

(function () {
    const path = location.pathname.replace(/\/index\.html$/, '/') || '/';
    document.querySelectorAll('.nav a[href]').forEach(function (link) {
        const href = link.getAttribute('href');
        if (!href || href === '#') return;
        const normalized = href.replace(/\/index\.html$/, '/') || '/';
        if (normalized === path || (path === '/' && normalized === '/')) {
            link.classList.add('active');
        }
    });
})();

window.showToast = function (message) {
    let el = document.getElementById('siteToast');
    if (!el) {
        el = document.createElement('div');
        el.id = 'siteToast';
        el.className = 'toast';
        document.body.appendChild(el);
    }
    el.textContent = message;
    el.classList.add('show');
    clearTimeout(el._timer);
    el._timer = setTimeout(function () {
        el.classList.remove('show');
    }, 2400);
};

/* ---- LSS 登录守卫 ---- */
(function () {
    if (window.__LSS_AUTH__) return;
    window.__LSS_AUTH__ = true;

    const originalFetch = window.fetch ? window.fetch.bind(window) : null;
    if (originalFetch) {
        window.fetch = function (input, init) {
            const url = typeof input === 'string' ? input : (input && input.url) || '';
            return originalFetch(input, init).then(function (response) {
                if (response.status === 401 && url.indexOf('/api/auth/') === -1) {
                    const next = encodeURIComponent(location.pathname + location.search);
                    location.href = '/login.html?next=' + next;
                }
                return response;
            });
        };
    }

    function addLogout() {
        const nav = document.querySelector('.nav');
        if (!nav || nav.querySelector('.nav-logout')) return;
        originalFetch('/api/auth/me', { credentials: 'same-origin' })
            .then(function (response) { return response.ok ? response.json() : null; })
            .then(function (data) {
                if (!data || !data.user) return;
                const link = document.createElement('a');
                link.href = '#';
                link.className = 'nav-logout';
                link.textContent = '退出';
                link.title = '当前登录：' + data.user.username;
                link.addEventListener('click', function (event) {
                    event.preventDefault();
                    originalFetch('/api/auth/logout', { method: 'POST', credentials: 'same-origin' })
                        .then(function () { location.href = '/login.html'; })
                        .catch(function () { location.href = '/login.html'; });
                });
                nav.appendChild(link);
            })
            .catch(function () {});
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', addLogout);
    } else {
        addLogout();
    }
})();

/* ---- 访客版：member 账号看到独立的「私人空间」整页 ---- */
(function () {
    if (!window.LSS_GUEST) return;
    if (/\/login\.html?$/.test(location.pathname)) return;

    function mount() {
        if (document.getElementById('guestScreen')) return;
        Array.prototype.slice.call(document.body.children).forEach(function (el) {
            if (el.tagName === 'SCRIPT' || el.tagName === 'STYLE' || el.tagName === 'LINK') return;
            el.style.display = 'none';
        });
        var wrap = document.createElement('section');
        wrap.id = 'guestScreen';
        wrap.innerHTML =
            '<div class="guest-card">' +
            '<div class="guest-mark">&#10022;</div>' +
            '<h1>私人空间</h1>' +
            '<p>这里是 Lss 的相册与日记，只对主人账号开放。</p>' +
            '<p class="guest-sub">当前账号：访客 · 只读</p>' +
            '<a class="guest-link" href="/login.html">用主人账号登录</a>' +
            '<a class="guest-link guest-link-quiet" href="#" id="guestLogout">退出</a>' +
            '</div>';
        document.body.appendChild(wrap);
        var out = document.getElementById('guestLogout');
        if (out) {
            out.addEventListener('click', function (e) {
                e.preventDefault();
                fetch('/api/auth/logout', { method: 'POST', credentials: 'same-origin' })
                    .then(function () { location.href = '/login.html'; })
                    .catch(function () { location.href = '/login.html'; });
            });
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', mount);
    } else {
        mount();
    }
})();
