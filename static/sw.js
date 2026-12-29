/* InboxLoop service worker — caches the app shell so the UI loads offline.
   Data still lives in the local SQLite database served by the Flask app. */
const CACHE = 'inboxloop-v1';
const SHELL = ['/', '/static/style.css', '/static/app.js', '/static/manifest.json',
               '/integrations', '/rituals', '/stats', '/focus', '/team', '/settings', '/help'];
self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).catch(() => {}));
  self.skipWaiting();
});
self.addEventListener('fetch', (e) => {
  if (e.request.method !== 'GET') return;
  e.respondWith(
    caches.match(e.request).then((hit) => hit || fetch(e.request).then((res) => {
      const copy = res.clone();
      caches.open(CACHE).then((c) => c.put(e.request, copy)).catch(() => {});
      return res;
    }).catch(() => caches.match('/')))
  );
});
