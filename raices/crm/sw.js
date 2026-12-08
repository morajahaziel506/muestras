/* Raíces CRM: recibe fotos compartidas desde WhatsApp u otras apps (Android). */
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));
function guardar(files) {
  return new Promise((res, rej) => {
    const r = indexedDB.open("raices-crm", 1);
    r.onupgradeneeded = () => r.result.createObjectStore("kv");
    r.onerror = () => rej(r.error);
    r.onsuccess = () => {
      const tx = r.result.transaction("kv", "readwrite"), st = tx.objectStore("kv"), g = st.get("compartidas");
      g.onsuccess = () => { st.put([...(g.result || []), ...files], "compartidas"); };
      tx.oncomplete = () => res(); tx.onerror = () => rej(tx.error);
    };
  });
}
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "POST" || !u.pathname.endsWith("/compartir")) return;
  e.respondWith((async () => {
    try {
      const fd = await e.request.formData();
      const files = fd.getAll("fotos").filter(f => f && typeof f === "object" && f.size).map(f => ({name: f.name || "foto.jpg", type: f.type || "image/jpeg", blob: f}));
      if (files.length) await guardar(files);
    } catch (err) {}
    return Response.redirect(new URL("./?compartido=" + Date.now() + "#subir", self.registration.scope).href, 303);
  })());
});
