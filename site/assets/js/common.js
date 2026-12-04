/* ---- LSS 角色识别：决定访客版 / 完整版 ---- */
(function () {
    function readCookie(name) {
        var match = document.cookie.match(new RegExp('(?:^|;\\s*)' + name + '=([^;]*)'));
        return match ? decodeURIComponent(match[1]) : '';
    }
    var role = readCookie('lss_role');
    var known = role === 'owner' || role === 'family' || role === 'member';
    var guest = !known;
    window.LSS_ROLE = role;
    window.LSS_GUEST = guest;
    document.documentElement.className += guest ? ' is-guest' : ' is-member';
    if (role !== 'owner' && role !== 'family') {
        try {
            ['lss-journal-notes', 'lss-journal-archive', 'lss-gems-photos',
             'lss-moon-photo', 'lss-snow-moment'].forEach(function (key) {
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

    /* ---- 代管模式：owner 从 ?user=<uid> 进入时，把 user 透传给 /api/* ---- */
    const viewUser = (function () {
        try {
            const uid = new URLSearchParams(location.search).get('user');
            return uid && /^\d+$/.test(uid) ? uid : '';
        } catch (e) { return ''; }
    })();
    const viewing = !!viewUser && window.LSS_ROLE === 'owner';

    function withUser(input) {
        if (!viewing || typeof input !== 'string') return input;
        if (input.indexOf('/api/') !== 0) return input;
        if (input.indexOf('/api/admin/') === 0 || input.indexOf('/api/auth/') === 0) return input;
        if (/[?&]user=/.test(input)) return input;
        return input + (input.indexOf('?') === -1 ? '?' : '&') + 'user=' + encodeURIComponent(viewUser);
    }

    function addViewBanner(name) {
        if (!viewing || document.getElementById('lssViewBanner')) return;
        const bar = document.createElement('div');
        bar.id = 'lssViewBanner';
        bar.className = 'lss-view-banner';
        const label = document.createElement('span');
        label.textContent = '正在查看 ' + (name || ('UID ' + viewUser)) + ' 的内容，你的操作会写进他的账号';
        const back = document.createElement('a');
        back.href = '/admin.html';
        back.textContent = '返回账号列表';
        bar.appendChild(label);
        bar.appendChild(back);
        document.body.insertBefore(bar, document.body.firstChild);
    }

    if (viewing) {
        if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', function () { addViewBanner(null); });
        } else {
            addViewBanner(null);
        }
        originalFetch('/api/admin/user?user=' + encodeURIComponent(viewUser), { credentials: 'same-origin' })
            .then(function (response) { return response.ok ? response.json() : null; })
            .then(function (user) {
                const bar = document.getElementById('lssViewBanner');
                if (user && user.username && bar) {
                    bar.firstChild.textContent = '正在查看 ' + user.username
                        + ' 的内容，你的操作会写进他的账号';
                }
            })
            .catch(function () {});
    }

    if (originalFetch) {
        window.fetch = function (input, init) {
            const url = typeof input === 'string' ? input : (input && input.url) || '';
            return originalFetch(withUser(input), init).then(function (response) {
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
        if (nav && !nav.querySelector('a[href="/media.html"]')) {
            const mediaLink = document.createElement('a');
            mediaLink.href = '/media.html';
            mediaLink.textContent = '媒体';
            nav.appendChild(mediaLink);
        }
        if (nav && !nav.querySelector('a[href="/video.html"]')) {
            const videoLink = document.createElement('a');
            videoLink.href = '/video.html';
            videoLink.textContent = '视频';
            nav.appendChild(videoLink);
        }
        if (nav && !nav.querySelector('a[href="/agent.html"]')) {
            const agentLink = document.createElement('a');
            agentLink.href = '/agent.html';
            agentLink.textContent = '助手';
            nav.appendChild(agentLink);
        }
        if (document.querySelector('.nav-account')) return;
        // admin/profile 页面自带 #userChip，避免出现两个账号胶囊
        if (document.getElementById('userChip')) return;
        originalFetch('/api/auth/me', { credentials: 'same-origin' })
            .then(function (response) { return response.ok ? response.json() : null; })
            .then(function (data) {
                if (!data || !data.user) return;
                const chip = document.createElement('span');
                chip.className = 'nav-account';
                chip.title = '当前登录：' + data.user.username;

                const avatar = document.createElement('i');
                avatar.className = 'nav-avatar';
                avatar.textContent = (data.user.username || '?').charAt(0).toUpperCase();

                const name = document.createElement('span');
                name.className = 'nav-user';
                name.textContent = data.user.username;

                const self = document.createElement('a');
                self.className = 'nav-self';
                self.href = data.user.role === 'owner'
                    ? '/admin.html'
                    : '/profile.html?user=' + encodeURIComponent(data.user.uid);
                self.title = data.user.role === 'owner' ? '管理后台' : '我的个人信息';
                self.appendChild(avatar);
                self.appendChild(name);
                chip.appendChild(self);

                if (data.user.role === 'owner') {
                    const admin = document.createElement('a');
                    admin.href = '/admin.html';
                    admin.className = 'nav-admin';
                    admin.textContent = '管理';
                    chip.appendChild(admin);
                }

                const link = document.createElement('a');
                link.href = '#';
                link.className = 'nav-logout';
                link.textContent = '退出';
                link.addEventListener('click', function (event) {
                    event.preventDefault();
                    originalFetch('/api/auth/logout', { method: 'POST', credentials: 'same-origin' })
                        .then(function () { location.href = '/login.html'; })
                        .catch(function () { location.href = '/login.html'; });
                });
                chip.appendChild(link);

                if (nav) {
                    nav.appendChild(chip);
                } else {
                    chip.classList.add('nav-account-fixed');
                    document.body.appendChild(chip);
                }
            })
            .catch(function () {});
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', addLogout);
    } else {
        addLogout();
    }
})();


/* ---- 图片派生版本：thumbs（列表）/ view（展示） ---- */
(function () {
    function variant(src, kind) {
        var m = /^(\/uploads\/.*\/)([^\/]+?)(\.[A-Za-z0-9]+)?$/.exec(String(src || ''));
        if (!m) return src;
        return m[1] + kind + '/' + m[2] + '.jpg';
    }
    window.LSS_IMG = {
        thumb: function (src) { return variant(src, 'thumbs'); },
        view: function (src) { return variant(src, 'view'); },
        fallback: function (img, src) {
            if (!img || !src || img.getAttribute('src') === src) return;
            img.onerror = null;
            img.src = src;
        }
    };
})();

/* topbar-fixed-space */
(function () {
    function syncTopbarSpace() {
        var bar = document.querySelector('.topbar');
        if (!bar) return;
        var height = bar.getBoundingClientRect().height;
        if (height > 0) {
            var px = Math.round(height) + 'px';
            document.body.style.paddingTop = px;
            document.documentElement.style.setProperty('--topbar-h', px);
        }
    }
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', syncTopbarSpace);
    } else {
        syncTopbarSpace();
    }
    window.addEventListener('load', syncTopbarSpace);
    window.addEventListener('resize', syncTopbarSpace);
})();
