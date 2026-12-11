// Service worker: a small script the browser keeps running for this website.
// It does two things:
//   1. It makes the app INSTALLABLE (browsers require a service worker).
//   2. It keeps a copy of the app's own files, so the app opens instantly and
//      still opens without a connection. Answers always need the internet:
//      requests to the API are never stored.

const CACHE = "veoporti-v1";

// When a new version of this file is published, take over right away.
self.addEventListener("install", () => self.skipWaiting());

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((names) => Promise.all(names.filter((name) => name !== CACHE).map((name) => caches.delete(name))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const sameSite = new URL(request.url).origin === self.location.origin;
  if (request.method !== "GET" || !sameSite) return;   // the API: let it pass

  // "Network first": use the newest file when online, the saved copy when not.
  event.respondWith(
    fetch(request)
      .then((response) => {
        if (response.ok) {
          const copy = response.clone();
          caches.open(CACHE).then((cache) => cache.put(request, copy));
        }
        return response;
      })
      .catch(() => caches.match(request).then((saved) => saved || caches.match("/")))
  );
});
