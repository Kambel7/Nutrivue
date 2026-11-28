// Minimal service worker: it makes the app installable on the home screen.
// It caches nothing, so every new deployment is picked up immediately and the
// journal always shows the latest data.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));
self.addEventListener("fetch", (event) => {
  const request = event.request;
  // Only the app's own pages and files; API calls and uploads go straight to the network.
  if (request.method !== "GET" || new URL(request.url).origin !== self.location.origin) return;
  event.respondWith(fetch(request));
});
