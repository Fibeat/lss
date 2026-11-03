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
