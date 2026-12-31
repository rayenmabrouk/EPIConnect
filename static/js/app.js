/*
 * EPIConnect front-end behaviour shared by every page.
 *
 * The Content-Security-Policy forbids inline handlers, so elements declare
 * what they do with data-* attributes. Everything here is an enhancement:
 * navigation, forms and menus work without it.
 */
(function () {
    'use strict';

    var root = document.documentElement;
    var csrf = document.querySelector('meta[name="csrf-token"]').content;

    function toast(text) {
        var node = document.getElementById('toast-template').content.cloneNode(true);
        node.querySelector('p').textContent = text;
        document.getElementById('toasts').appendChild(node);
    }

    // Confirmations leave on their own; errors stay until they are dismissed.
    document.querySelectorAll('.toast-success, .toast-info').forEach(function (el) {
        setTimeout(function () { el.remove(); }, 6000);
    });

    // --- Navigation drawer (small screens) ---------------------------------
    var opener = document.querySelector('[data-action="open-nav"]');
    function setNav(open) {
        if (!opener || root.classList.contains('nav-open') === open) return;
        root.classList.toggle('nav-open', open);
        opener.setAttribute('aria-expanded', String(open));
        if (open) document.querySelector('#sidebar [data-action="close-nav"]').focus();
        else opener.focus();
    }

    // --- Confirmation dialog -----------------------------------------------
    // <form data-confirm="Title" data-confirm-text="Consequence" data-confirm-label="Delete">
    var confirmDialog = document.getElementById('confirm-dialog');
    var accept = document.getElementById('confirm-accept');
    var pendingForm = null;

    document.addEventListener('submit', function (e) {
        var form = e.target;
        if (!form.matches('form[data-confirm]') || form.dataset.confirmed) return;
        e.preventDefault();
        pendingForm = form;
        document.getElementById('confirm-title').textContent = form.dataset.confirm;
        document.getElementById('confirm-text').textContent = form.dataset.confirmText || '';
        accept.textContent = form.dataset.confirmLabel || 'Confirm';
        accept.previousElementSibling.textContent = form.dataset.confirmDismiss || 'Cancel';
        accept.classList.toggle('btn-danger', form.hasAttribute('data-danger'));
        accept.classList.toggle('btn-primary', !form.hasAttribute('data-danger'));
        confirmDialog.showModal();
    });
    accept.addEventListener('click', function () {
        if (!pendingForm) return;
        pendingForm.dataset.confirmed = 'true';
        accept.disabled = true;
        pendingForm.requestSubmit();
    });

    // A slow connection must not turn a double click into two posts.
    document.addEventListener('submit', function (e) {
        if (e.defaultPrevented || e.target.method !== 'post') return;
        var form = e.target;
        setTimeout(function () {
            form.querySelectorAll('button[type="submit"]').forEach(function (b) { b.disabled = true; });
        }, 0);
    });
    // Restore them when the browser brings the page back from its cache.
    window.addEventListener('pageshow', function (e) {
        if (!e.persisted) return;
        document.querySelectorAll('form button[type="submit"]:disabled').forEach(function (b) {
            if (!b.hasAttribute('data-unavailable')) b.disabled = false;
        });
        document.querySelectorAll('form[data-confirmed]').forEach(function (f) { delete f.dataset.confirmed; });
        accept.disabled = false;
        if (confirmDialog.open) confirmDialog.close();
    });

    // --- Actions ------------------------------------------------------------
    var actions = {
        'toggle-theme': function () {
            var next = root.dataset.theme === 'dark' ? 'light' : 'dark';
            root.dataset.theme = next;
            try { localStorage.setItem('theme', next); } catch (err) { /* storage unavailable */ }
        },
        'open-nav': function () { setNav(true); },
        'close-nav': function () { setNav(false); },
        'close-dialog': function (el) { el.closest('dialog').close(); },
        'dismiss-toast': function (el) { el.closest('[data-toast]').remove(); },
        'toggle-like': toggleLike,
    };
    document.addEventListener('click', function (e) {
        var el = e.target.closest('[data-action]');
        if (el && actions[el.dataset.action]) actions[el.dataset.action](el, e);
        // Click on the backdrop closes a dialog
        if (e.target.matches('dialog')) e.target.close();
        document.querySelectorAll('details.menu[open]').forEach(function (menu) {
            if (!menu.contains(e.target)) menu.open = false;
        });
    });
    document.addEventListener('keydown', function (e) {
        if (e.key !== 'Escape') return;
        setNav(false);
        document.querySelectorAll('details.menu[open]').forEach(function (menu) {
            menu.open = false;
            menu.querySelector('summary').focus();
        });
    });

    // Selects that filter a list apply immediately
    document.querySelectorAll('form[data-autosubmit] select').forEach(function (select) {
        select.addEventListener('change', function () { select.form.requestSubmit(); });
    });

    // --- Likes ----------------------------------------------------------------
    function toggleLike(btn) {
        if (btn.disabled) return;
        btn.disabled = true;
        fetch(btn.dataset.url, {
            method: 'POST', credentials: 'same-origin',
            headers: { 'X-CSRFToken': csrf, 'Accept': 'application/json' },
        })
            .then(function (res) { return res.json(); })
            .then(function (data) {
                if (data.error) { toast(data.error); return; }
                btn.setAttribute('aria-pressed', String(data.liked));
                btn.querySelector('[data-like-count]').textContent = data.count;
            })
            .catch(function () { toast('The like was not saved. Check your connection and try again.'); })
            .finally(function () { btn.disabled = false; });
    }

    // --- Notifications menu ---------------------------------------------------
    var menu = document.querySelector('[data-notifications]');
    if (menu) {
        var icons = { message: 'messages-square', comment: 'message-square', like: 'heart', alert: 'info' };
        var list = document.getElementById('notification-list');
        var template = document.getElementById('notification-template');
        var note = function (text) {
            var p = document.createElement('p');
            p.className = 'palette-message';
            p.textContent = text;
            list.replaceChildren(p);
        };
        menu.addEventListener('toggle', function () {
            if (!menu.open) return;
            fetch(menu.dataset.notifications, { credentials: 'same-origin', headers: { Accept: 'application/json' } })
                .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
                .then(function (data) {
                    if (!data.notifications.length) { note('Nothing yet. Replies, messages and item updates appear here.'); return; }
                    // textContent only: notifications contain user-written titles
                    list.replaceChildren.apply(list, data.notifications.map(function (n) {
                        var row = template.content.cloneNode(true).firstElementChild;
                        row.href = n.link;
                        row.classList.toggle('is-unread', !n.is_read);
                        row.querySelector('p').textContent = n.content;
                        row.querySelector('time').textContent = n.time;
                        var use = row.querySelector('use');
                        use.setAttribute('href', use.getAttribute('href').split('#')[0] + '#' + (icons[n.type] || 'info'));
                        return row;
                    }));
                })
                .catch(function () { note('Notifications could not be loaded. Try again in a moment.'); });
        });
    }

    // --- Image fields: preview before uploading -------------------------------
    document.querySelectorAll('[data-preview-for]').forEach(function (img) {
        var input = document.getElementById(img.dataset.previewFor);
        var original = img.getAttribute('src');
        input.addEventListener('change', function () {
            var file = input.files[0];
            if (file && !file.type.startsWith('image/')) file = null;
            if (file) img.src = URL.createObjectURL(file);
            else if (original) img.src = original;
            img.hidden = !file && !original;
        });
    });

    // --- Local times ------------------------------------------------------------
    // The server renders campus time; show the reader's own time zone on hover and in chat.
    document.querySelectorAll('time[datetime]').forEach(function (el) {
        var date = new Date(el.getAttribute('datetime'));
        if (isNaN(date) || el.getAttribute('datetime').indexOf('T') < 0) return;
        el.title = date.toLocaleString([], { dateStyle: 'long', timeStyle: 'short' });
    });

    if (/Mac|iPhone|iPad/.test(navigator.platform)) {
        document.querySelectorAll('[data-shortcut]').forEach(function (el) { el.textContent = '⌘K'; });
    }

    window.EPIConnect = { toast: toast, csrf: csrf };
})();
