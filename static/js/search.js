/* Search dialog: opens with Ctrl/Cmd+K or "/", falls back to the /search/ page. */
(function () {
    'use strict';

    var dialog = document.getElementById('search-dialog');
    if (!dialog || !dialog.showModal) return;
    var input = dialog.querySelector('input');
    var form = dialog.querySelector('form');
    var results = document.getElementById('search-results');
    var timer = null;
    var request = null;
    var active = -1;

    function options() { return results.querySelectorAll('[role="option"]'); }

    function message(text) {
        var p = document.createElement('p');
        p.className = 'palette-message';
        p.textContent = text;
        results.replaceChildren(p);
        select(-1);
    }

    function select(index) {
        var all = options();
        active = index < 0 || !all.length ? -1 : index % all.length;
        all.forEach(function (el, i) { el.setAttribute('aria-selected', String(i === active)); });
        input.setAttribute('aria-expanded', String(all.length > 0));
        if (active >= 0) {
            input.setAttribute('aria-activedescendant', all[active].id);
            all[active].scrollIntoView({ block: 'nearest' });
        } else {
            input.removeAttribute('aria-activedescendant');
        }
    }

    function render(groups) {
        var nodes = [];
        var n = 0;
        groups.forEach(function (group) {
            var label = document.createElement('p');
            label.className = 'palette-label';
            label.textContent = group.label;
            nodes.push(label);
            group.results.forEach(function (item) {
                var a = document.createElement('a');
                a.className = 'palette-option';
                a.id = 'search-option-' + n++;
                a.href = item.url;
                a.setAttribute('role', 'option');
                [item.title, item.detail].forEach(function (text) {
                    var span = document.createElement('span');
                    span.textContent = text;
                    a.appendChild(span);
                });
                nodes.push(a);
            });
        });
        results.replaceChildren.apply(results, nodes);
        select(0);
    }

    function run() {
        var query = input.value.trim();
        if (request) request.abort();
        if (query.length < 2) { message('Type at least two characters.'); return; }
        request = new AbortController();
        fetch(form.action + '?q=' + encodeURIComponent(query), {
            headers: { Accept: 'application/json' }, credentials: 'same-origin', signal: request.signal,
        })
            .then(function (res) { return res.json().then(function (data) { if (!res.ok) throw new Error(data.error); return data; }); })
            .then(function (data) {
                if (data.groups.length) render(data.groups);
                else message('Nothing matches “' + query + '”.');
            })
            .catch(function (err) {
                if (err.name !== 'AbortError') message(err.message || 'Search is unavailable. Try again in a moment.');
            });
    }

    function open() {
        if (dialog.open) return;
        dialog.showModal();
        input.select();
        run();
    }

    input.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(run, 160); });
    input.addEventListener('keydown', function (e) {
        if (e.key === 'ArrowDown') { e.preventDefault(); if (options().length) select(active + 1); }
        else if (e.key === 'ArrowUp') { e.preventDefault(); if (options().length) select(active <= 0 ? options().length - 1 : active - 1); }
        else if (e.key === 'Enter' && active >= 0) { e.preventDefault(); options()[active].click(); }
    });

    document.addEventListener('click', function (e) {
        var trigger = e.target.closest('[data-action="open-search"]');
        if (!trigger || e.ctrlKey || e.metaKey) return;
        e.preventDefault();
        open();
    });
    document.addEventListener('keydown', function (e) {
        var typing = e.target.closest('input, textarea, select, [contenteditable]');
        if ((e.key.toLowerCase() === 'k' && (e.ctrlKey || e.metaKey)) || (e.key === '/' && !typing)) {
            e.preventDefault();
            open();
        }
    });
})();
