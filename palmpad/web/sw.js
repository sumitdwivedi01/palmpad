// Keeps the app on the phone, so it opens without internet, for example on a
// hotspot with no data. The laptop connection does not pass through here.

const VERSION = "development"; // replaced when published, see website/build.sh
const CACHE = `palmpad-${VERSION}`;
const FILES = [
  "./",
  "app.js",
  "contacts.js",
  "icon-192.png",
  "icon-512.png",
  "icon.svg",
  "keys.js",
  "link.js",
  "manifest.webmanifest",
  "pad.js",
  "scan.js",
  "sticky.js",
  "style.css",
  "systems.js",
  "typing.js",
];

self.addEventListener("install", (event) => {
  // All files of one version or none, so versions never mix.
  const fresh = FILES.map((file) => new Request(file, { cache: "reload" }));
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(fresh)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      for (const name of await caches.keys()) {
        if (name.startsWith("palmpad-") && name !== CACHE) await caches.delete(name);
      }
      await self.clients.claim();
    })(),
  );
});

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;
  event.respondWith(
    caches
      .open(CACHE)
      .then((cache) => cache.match(event.request, { ignoreSearch: true }))
      .then((saved) => saved ?? fetch(event.request)),
  );
});
