// Routes requests under app/ (except static files) to the Pyodide worker
// owned by the demo page, so the app behaves as if served over HTTP.
const APP = new URL("app/", self.registration.scope);
const STATIC = new URL("static/", APP).href;

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

self.addEventListener("fetch", (event) => {
  const { url } = event.request;
  if (url.startsWith(APP.href) && !url.startsWith(STATIC)) {
    event.respondWith(forward(event.request));
  }
});

async function forward(request) {
  const clients = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
  const shell = clients.find((client) => !client.url.startsWith(APP.href));
  if (!shell) return Response.redirect(self.registration.scope, 302);

  const { port1, port2 } = new MessageChannel();
  const reply = new Promise((resolve) => (port1.onmessage = (event) => resolve(event.data)));
  shell.postMessage(
    {
      method: request.method,
      url: request.url,
      headers: [["host", APP.host], ...request.headers],
      body: ["GET", "HEAD"].includes(request.method) ? null : await request.arrayBuffer(),
      rootPath: APP.pathname.replace(/\/$/, ""),
    },
    [port2],
  );
  const { status, headers, body } = await reply;
  return new Response(body, { status, headers });
}
