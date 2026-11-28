const shell = ["/","/style.css","/app.js","/icon.png","/icon-512.png","/manifest.webmanifest"];
const name = "zivra-companion-shell-v1";
self.addEventListener("install", e => e.waitUntil(caches.open(name).then(c => c.addAll(shell))));
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method === "GET" && url.origin === self.location.origin && !url.search && shell.includes(url.pathname))
    e.respondWith(fetch(e.request).catch(() => caches.open(name).then(c => c.match(url.pathname))));
});
