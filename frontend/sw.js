/* ══════════════════════════════════════════════════════════════════════════
   Facturador FL · sw.js (service worker)
   Permite instalar la app en el celular. Estrategia "red primero":
   siempre pide la versión nueva al servidor y solo usa la copia guardada
   si no hay internet. Nunca guarda respuestas de la API (datos de pacientes).
   ══════════════════════════════════════════════════════════════════════════ */
const VERSION = "fl-v1";                       // cambiar para renovar la caché
const BASICOS = ["/", "/app.css", "/ui.css", "/shell.js", "/manifest.json",
                 "/icons/icon-192.png", "/icons/icon-512.png", "/icons/favicon-32.png"];

// Instalación: guarda los archivos básicos de la interfaz
self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll(BASICOS)).then(() => self.skipWaiting()));
});

// Activación: borra cachés de versiones anteriores
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys()
    .then((ks) => Promise.all(ks.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

// Peticiones: red primero; copia guardada solo sin conexión. La API nunca pasa por la caché.
self.addEventListener("fetch", (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api/")) return;
  e.respondWith(
    fetch(req)
      .then((res) => {
        if (res.ok) { const copia = res.clone(); caches.open(VERSION).then((c) => c.put(req, copia)); }
        return res;
      })
      .catch(() => caches.match(req).then((r) => r || caches.match("/")))
  );
});
