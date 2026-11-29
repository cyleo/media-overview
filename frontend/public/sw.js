// Bump the version to purge old caches. v1 served "/" cache-first forever, so the home
// page stayed on the build from install time (2026-11-24: no + button on home).
const CACHE_NAME = "media-overview-v3";

self.addEventListener("install", (event) => {
  event.waitUntil(
    // No precache: "/" behind Authelia could store the login page as the offline fallback.
    self.skipWaiting()
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET" || req.url.includes("/api/")) return;

  // Pages: network first, so a deploy shows up at once; the cache is only the offline fallback.
  if (req.mode === "navigate") {
    event.respondWith(
      fetch(req)
        .then((res) => {
          if (res.ok && !res.redirected) { // a redirect here is the Authelia login, not the page
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, copy));
          }
          return res;
        })
        .catch(() => caches.match(req).then((hit) => hit || caches.match("/")))
    );
    return;
  }

  // Hashed build assets never change under the same URL: cache first. Icons like /logo.svg
  // have no hash, so they go to the network like everything else.
  if (req.url.includes("/_next/static/")) {
    event.respondWith(
      caches.match(req).then(
        (hit) =>
          hit ||
          fetch(req).then((res) => {
            if (res.ok) {
              const copy = res.clone();
              caches.open(CACHE_NAME).then((cache) => cache.put(req, copy));
            }
            return res;
          })
      )
    );
  }
});
