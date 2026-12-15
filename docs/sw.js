/*
 * Service Worker der SBF-See-PWA: speichert alle Dateien der App auf dem Gerät,
 * damit sie ohne Internet läuft.
 *
 * f1a49d473a23 und [
  "./",
  "api.js",
  "data/app.enc.json",
  "icons/apple-touch-icon.png",
  "icons/icon-192.png",
  "icons/icon-512.png",
  "icons/icon-maskable-512.png",
  "index.html",
  "login.html",
  "manifest.webmanifest",
  "pruefung.html",
  "questions.html",
  "quiz.html",
  "results.html",
  "stats.html",
  "style.css"
] setzt build_pwa.py ein. Ändert sich eine Datei,
 * ändert sich die Version: Das Gerät lädt dann beim nächsten Online-Start alles neu.
 */
const CACHE = 'sbf-see-f1a49d473a23';
const FILES = [
  "./",
  "api.js",
  "data/app.enc.json",
  "icons/apple-touch-icon.png",
  "icons/icon-192.png",
  "icons/icon-512.png",
  "icons/icon-maskable-512.png",
  "index.html",
  "login.html",
  "manifest.webmanifest",
  "pruefung.html",
  "questions.html",
  "quiz.html",
  "results.html",
  "stats.html",
  "style.css"
];

self.addEventListener('install', event => {
    event.waitUntil(
        caches.open(CACHE)
            .then(cache => cache.addAll(FILES))
            .then(() => self.skipWaiting())
    );
});

self.addEventListener('activate', event => {
    event.waitUntil(
        caches.keys()
            .then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
            .then(() => self.clients.claim())
    );
});

// Cache zuerst (offline), sonst Netz. Query-Strings (quiz.html?category=...) ignorieren.
self.addEventListener('fetch', event => {
    if (event.request.method !== 'GET') return;
    event.respondWith(
        caches.match(event.request, {ignoreSearch: true}).then(cached => cached || fetch(event.request))
    );
});
