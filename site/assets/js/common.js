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
