/* One conversation: send without reloading, poll for new messages every 3 s. */
(function () {
    'use strict';

    var chat = document.getElementById('chat');
    var log = document.getElementById('chat-log');
    var form = document.getElementById('chat-form');
    var text = form.elements.content;
    var file = form.elements.image;
    var send = form.querySelector('.btn-primary');
    var attachment = document.getElementById('chat-attachment');
    var state = document.getElementById('chat-state');
    var template = document.getElementById('msg-template');
    var POLL_MS = 3000;

    function lastId() {
        var all = log.querySelectorAll('[data-id]');
        return all.length ? all[all.length - 1].dataset.id : 0;
    }
    function toBottom() { log.scrollTop = log.scrollHeight; }
    function atBottom() { return log.scrollHeight - log.scrollTop - log.clientHeight < 80; }

    // Server time is campus time; show the reader's own clock.
    function localTime(iso) {
        var date = new Date(iso);
        var today = date.toDateString() === new Date().toDateString();
        return date.toLocaleString([], today
            ? { hour: '2-digit', minute: '2-digit' }
            : { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
    }

    // Keep this conversation's line in the list in step with the thread.
    function preview(msg) {
        var last = document.querySelector('.conv[aria-current="page"] .conv-last');
        if (last) last.textContent = (msg.is_mine ? 'You: ' : '') + (msg.content || 'Photo');
    }

    function append(msg) {
        if (log.querySelector('[data-id="' + msg.id + '"]')) return;
        var follow = msg.is_mine || atBottom();
        document.getElementById('chat-first').hidden = true;
        var el = template.content.cloneNode(true).firstElementChild;
        el.dataset.id = msg.id;
        el.classList.toggle('is-mine', msg.is_mine);
        if (msg.image_url) {
            var link = el.querySelector('a');
            link.href = msg.image_url;
            link.hidden = false;
            var img = link.querySelector('img');
            img.src = msg.image_url;
            if (follow) img.addEventListener('load', toBottom);
        } else {
            el.querySelector('a').remove();
        }
        if (msg.content) {
            var p = el.querySelector('p');
            p.textContent = msg.content;
            p.hidden = false;
        }
        var time = el.querySelector('time');
        time.dateTime = msg.sent_at;
        time.textContent = localTime(msg.sent_at);
        log.appendChild(el);
        if (follow) toBottom();
        preview(msg);
    }

    function resize() {
        text.style.height = 'auto';
        text.style.height = Math.min(text.scrollHeight + 2, 160) + 'px';
    }

    function showAttachment() {
        var picked = file.files[0];
        attachment.hidden = !picked;
        if (!picked) return;
        attachment.querySelector('img').src = URL.createObjectURL(picked);
        attachment.querySelector('span').textContent = picked.name;
    }
    file.addEventListener('change', showAttachment);
    attachment.querySelector('button').addEventListener('click', function () { file.value = ''; showAttachment(); text.focus(); });

    form.addEventListener('submit', function (e) {
        e.preventDefault();
        if (send.disabled || (!text.value.trim() && !file.files.length)) return;
        var body = new FormData(form);
        if (!file.files.length) body.delete('image');
        send.disabled = true;
        fetch(chat.dataset.send, {
            method: 'POST', body: body, credentials: 'same-origin',
            headers: { 'X-CSRFToken': window.EPIConnect.csrf, Accept: 'application/json' },
        })
            .then(function (res) { return res.json(); })
            .then(function (data) {
                if (data.error) { window.EPIConnect.toast(data.error); return; }
                // Cleared only once the server has it, so a failure never loses the text
                form.reset();
                showAttachment();
                resize();
                append(data);
            })
            .catch(function () { window.EPIConnect.toast('The message was not sent. Check your connection and try again.'); })
            .finally(function () { send.disabled = false; text.focus(); });
    });

    text.addEventListener('input', resize);
    text.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); }
    });

    function poll() {
        if (document.hidden) { setTimeout(poll, POLL_MS); return; }
        fetch(chat.dataset.fetch + '?after=' + lastId(), { credentials: 'same-origin', headers: { Accept: 'application/json' } })
            .then(function (res) { if (!res.ok) throw new Error(res.status); return res.json(); })
            .then(function (data) { state.hidden = true; data.messages.forEach(append); })
            .catch(function () { state.hidden = false; })
            .finally(function () { setTimeout(poll, POLL_MS); });
    }

    log.querySelectorAll('time').forEach(function (el) { el.textContent = localTime(el.dateTime); });
    log.querySelectorAll('img').forEach(function (img) { img.addEventListener('load', toBottom); });
    toBottom();
    if (matchMedia('(pointer: fine)').matches) text.focus();
    setTimeout(poll, POLL_MS);
})();
