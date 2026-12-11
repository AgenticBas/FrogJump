// Frog Jump service worker: keeps the game playable offline.
const CACHE = "frogjump-v47";
const FILES = ["./", "index.html", "manifest.webmanifest", "thumb.jpg",
  "icons/icon-192.png", "icons/icon-512.png", "icons/icon-maskable-512.png", "icons/apple-touch-icon.png", "impressum.html", "datenschutz.html",
  "mp/config.js", "mp/net.js", "mp/ui.js", "mp/leaderboard.js"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(FILES)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
// network first (so updates arrive), cache as fallback when offline.
// Own files skip the browser's HTTP cache (GitHub Pages allows 10 minutes), so a
// fresh deploy shows up on the next start instead of a mix of old and new files.
self.addEventListener("fetch", e => {
  if (e.request.method !== "GET") return;
  const own = new URL(e.request.url).origin === self.location.origin;
  e.respondWith(
    fetch(e.request, own ? { cache: "no-cache" } : undefined).then(r => {
      const copy = r.clone();
      caches.open(CACHE).then(c => c.put(e.request, copy));
      return r;
    }).catch(() => caches.match(e.request).then(r => r || caches.match("index.html")))
  );
});
