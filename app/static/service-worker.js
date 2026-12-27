importScripts("/static/js/offline-store.js");

// Revise together with the public intake templates or any precached asset.
const CACHE = "reliefcoord-intake-11.1";
const SHELL = "/offline/";
const ASSETS = [SHELL, SHELL + "?mode=voice", "/static/css/offline.css", "/static/js/app.js",
  "/static/js/offline-store.js", "/static/js/voice.js", "/static/js/location-capture.js",
  "/static/manifest.json", "/static/pwa/icon-192.png", "/static/pwa/icon-512.png"];

self.addEventListener("install", event => event.waitUntil((async () => {
  const cache = await caches.open(CACHE);
  await cache.addAll(ASSETS.map(path => new Request(path, {credentials: "omit", cache: "reload"})));
  await self.skipWaiting();
})()));
self.addEventListener("activate", event => event.waitUntil((async () => {
  for (const name of await caches.keys()) {
    if (name.startsWith("reliefcoord-intake-") && name !== CACHE) await caches.delete(name);
  }
  await self.clients.claim();
})()));
self.addEventListener("fetch", event => {
  const {request} = event;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  if (request.mode === "navigate") {
    if (!["/", "/requests/new", SHELL].includes(url.pathname)) return;
    event.respondWith((async () => {
      try {
        const response = await fetch(request);
        if (response.status < 500) return response;
      } catch { /* The prepared intake shell is available without a server. */ }
      const key = url.searchParams.get("mode") === "voice" ? SHELL + "?mode=voice" : SHELL;
      return (await caches.open(CACHE)).match(key);
    })());
  } else if (ASSETS.includes(url.pathname + url.search)) {
    event.respondWith((async () => (await (await caches.open(CACHE)).match(request)) || fetch(request))());
  }
});
self.addEventListener("sync", event => {
  if (event.tag !== "reliefcoord-reports") return;
  event.waitUntil(ReliefQueue.synchronize(null, async () => {
    for (const client of await self.clients.matchAll()) client.postMessage({type: "reliefcoord-queue-updated"});
  }));
});
