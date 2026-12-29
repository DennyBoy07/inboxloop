/* InboxLoop — global UI: command bar (Ctrl/⌘K), dark mode, keyboard shortcuts. */
(function () {
  var cmdk = document.getElementById('cmdk');
  var input = document.getElementById('cmdkInput');
  var preview = document.getElementById('cmdkPreview');
  var btn = document.getElementById('cmdkBtn');
  var darkBtn = document.getElementById('darkBtn');

  // theme
  var saved = localStorage.getItem('il-theme');
  if (saved) document.documentElement.setAttribute('data-theme', saved);
  // offline: register the service worker (caches the app shell)
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/static/sw.js').catch(function () {});
  }
  function toggleDark() {
    var next = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    localStorage.setItem('il-theme', next);
  }
  if (darkBtn) darkBtn.addEventListener('click', toggleDark);

  function openCmdk() { cmdk.classList.remove('hidden'); input.focus(); }
  function closeCmdk() { cmdk.classList.add('hidden'); input.value = ''; preview.textContent = ''; }
  if (btn) btn.addEventListener('click', openCmdk);
  var closeBtn = document.getElementById('cmdkClose');
  if (closeBtn) closeBtn.addEventListener('click', closeCmdk);
  cmdk.addEventListener('click', function (e) { if (e.target === cmdk) closeCmdk(); });

  var debounce;
  input.addEventListener('input', function () {
    clearTimeout(debounce);
    var v = input.value.trim();
    if (v.length < 4) { preview.textContent = ''; return; }
    debounce = setTimeout(function () {
      fetch('/api/parse', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: v }) })
        .then(function (r) { return r.json(); })
        .then(function (p) {
          preview.textContent = '→ "' + p.title + '"' +
            (p.date ? ' · ' + p.date : '') +
            (p.time ? ' · ' + p.time[0] + ':' + String(p.time[1]).padStart(2, '0') : '') +
            ' · ' + p.duration_min + ' min' +
            (p.project ? ' · #' + p.project : '') +
            (p.tags.length ? ' · @' + p.tags.join(' @') : '') +
            (p.priority ? ' · P' + p.priority : '') +
            (p.recurrence ? ' · 🔁 ' + p.recurrence : '');
        }).catch(function () {});
    }, 200);
  });

  async function addFromCmdk() {
    var v = input.value.trim();
    if (!v) return;
    if (v === 'plan' || v === 'ritual' || v === 'focus' || v === 'stats') {
      window.location.href = v === 'ritual' ? '/rituals' : v === 'focus' ? '/focus' : v === 'stats' ? '/stats' : '/';
      return;
    }
    await fetch('/api/tasks', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: v }) });
    closeCmdk();
    if (window.renderAll) window.renderAll();
  }
  document.getElementById('cmdkAdd').addEventListener('click', addFromCmdk);
  input.addEventListener('keydown', function (e) { if (e.key === 'Enter') addFromCmdk(); });

  document.addEventListener('keydown', function (e) {
    var typing = /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName);
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); openCmdk(); return; }
    if (e.key === 'Escape') { closeCmdk(); return; }
    if (typing) return;
    if (e.key === 'n' || e.key === 'N') { openCmdk(); }
    if (e.key === '/') { e.preventDefault(); var q = document.getElementById('quickAdd'); if (q) q.focus(); }
    if (e.key === '?') { window.location.href = '/help'; }
    if (e.key === 'ArrowLeft' && window.shiftDay) { window.shiftDay(-1); }
    if (e.key === 'ArrowRight' && window.shiftDay) { window.shiftDay(1); }
    if (e.key === 'g') {
      var once = function (ev) {
        if (ev.key === 'd' || ev.key === 'D') { if (window.goToday) window.goToday(); }
        document.removeEventListener('keydown', once);
      };
      document.addEventListener('keydown', once);
    }
  });
})();
