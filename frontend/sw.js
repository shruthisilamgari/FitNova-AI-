/* The server fills in VERSION and FILES when it sends this file (see service_worker in backend/app/main.py). */
const VERSION = '__VERSION__';
const FILES = '__FILES__';
const SHELL = `fitnova-${VERSION}`, EXTRA = 'fitnova-extra-1';

self.addEventListener('install', e => {
  e.waitUntil(caches.open(SHELL).then(c => c.addAll(['/', ...FILES].map(u => new Request(u, { cache: 'reload' })))));
});
self.addEventListener('message', e => { if (e.data === 'activate') self.skipWaiting(); });
self.addEventListener('activate', e => {
  e.waitUntil((async () => {
    for (const k of await caches.keys()) if (k !== SHELL && k !== EXTRA) await caches.delete(k);
    await self.clients.claim();
  })());
});
self.addEventListener('fetch', e => {
  const { request } = e, url = new URL(request.url);
  // Exercise videos go straight to the browser's own player, which asks for them piece by piece.
  // API answers are kept per member in IndexedDB by the app and removed at sign-out, so they are never cached here.
  if (request.method !== 'GET' || url.origin !== location.origin || /^\/(api|videos)\//.test(url.pathname)) return;
  if (request.mode === 'navigate') {
    e.respondWith(fetch(request).catch(() => caches.match('/', { cacheName: SHELL })));
    return;
  }
  e.respondWith((async () => {
    const hit = await caches.match(request, { cacheName: SHELL }) ?? await caches.match(request, { cacheName: EXTRA });
    if (hit) return hit;
    const fresh = await fetch(request);
    if (fresh.ok && /^\/(vendor|assets)\//.test(url.pathname)) (await caches.open(EXTRA)).put(request, fresh.clone());
    return fresh;
  })());
});
self.addEventListener('push', e => {
  let d = {};
  try { d = e.data.json(); } catch { /* an empty push still shows something useful */ }
  e.waitUntil(self.registration.showNotification(d.title || 'FitNova AI', { body: d.body || '', icon: '/assets/icons/icon-192.png', badge: '/assets/icons/badge.png', tag: d.tag, data: { link: d.url || '/app' } }));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  const link = new URL(e.notification.data?.link || '/app', location.origin);
  if (link.origin !== location.origin) return;
  e.waitUntil(self.clients.matchAll({ type: 'window' }).then(async open => {
    if (!open.length) return self.clients.openWindow(link.href);
    await open[0].focus();
    return open[0].navigate(link.href);
  }));
});
