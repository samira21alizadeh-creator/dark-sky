// کش برای کار آفلاین: پوسته‌ی اپ و داده‌ها همیشه، پیش‌بینی آخرین نسخه، کاشی‌های نقشه تا سقف مشخص
const V = 'astro-v2', TILES = 'astro-tiles-v1', MAXT = 2500;
const SHELL = ['./', 'index.html', 'manifest.webmanifest', 'icon-192.png', 'icon-512.png', 'light.js', 'osm.js',
  'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css',
  'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js',
  'https://cdnjs.cloudflare.com/ajax/libs/suncalc/1.9.0/suncalc.min.js',
  'https://cdn.jsdelivr.net/npm/vazirmatn@33.0.3/Vazirmatn-font-face.css'];
self.addEventListener('install', e => e.waitUntil(caches.open(V).then(c => Promise.all(SHELL.map(u => c.add(u).catch(() => {})))).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== V && k !== TILES).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET') return;
  if (u.hostname.includes('open-meteo.com')) {            // اول شبکه، اگر نبود آخرین پیش‌بینی
    e.respondWith(fetch(e.request).then(r => { const c = r.clone(); caches.open(V).then(x => x.put(e.request, c)); return r; }).catch(() => caches.match(e.request)));
  } else if (/tile\.|tiles\.maps\.eox/.test(u.hostname)) { // کاشی‌ها: اول کش
    e.respondWith(caches.open(TILES).then(async c => {
      const hit = await c.match(e.request); if (hit) return hit;
      const r = await fetch(e.request);
      if (r.ok) { c.put(e.request, r.clone()); c.keys().then(k => { if (k.length > MAXT) k.slice(0, 300).forEach(x => c.delete(x)); }); }
      return r;
    }));
  } else if (u.origin === location.origin && /\/(index\.html)?$/.test(u.pathname)) { // صفحه: اول شبکه تا نسخه‌ی جدید برسد
    e.respondWith(fetch(e.request).then(r => { const c = r.clone(); caches.open(V).then(x => x.put(e.request, c)); return r; }).catch(() => caches.match(e.request)));
  } else {
    e.respondWith(caches.match(e.request).then(h => h || fetch(e.request).then(r => { if (r.ok && (u.origin === location.origin || /cdnjs|jsdelivr/.test(u.hostname))) { const c = r.clone(); caches.open(V).then(x => x.put(e.request, c)); } return r; })));
  }
});
