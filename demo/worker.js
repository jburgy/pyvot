// Runs pyvot's FastAPI app under Pyodide; requests arrive via the service worker.
const params = new URL(self.location).searchParams;
const PYODIDE =
  params.get("pyodide") || "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
async function fetchBytes(url, gunzip = false) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${url}: ${response.status}`);
  const body = gunzip
    ? response.body.pipeThrough(new DecompressionStream("gzip"))
    : response.body;
  return new Uint8Array(await new Response(body).arrayBuffer());
}

const ready = (async () => {
  const { loadPyodide } = await import(PYODIDE + "pyodide.mjs");
  const [pyodide, pyvot, db, bridge] = await Promise.all([
    loadPyodide({ indexURL: PYODIDE }),
    fetchBytes("pyvot.zip"),
    fetchBytes("elections.db.gz", true),
    fetchBytes("bridge.py"),
  ]);
  await pyodide.loadPackage(["fastapi", "jinja2"]);
  pyodide.FS.chdir("/home/pyodide");
  pyodide.unpackArchive(pyvot, "zip");
  pyodide.FS.writeFile("elections.db", db);
  pyodide.FS.writeFile("bridge.py", bridge);
  return pyodide.pyimport("bridge").handle;
})();

self.onmessage = async ({ data, ports: [port] }) => {
  if (data.type === "ready") {
    ready.then(
      () => port.postMessage({}),
      (error) => port.postMessage({ error: String(error) }),
    );
    return;
  }
  try {
    const handle = await ready;
    const result = await handle(
      data.method,
      data.url,
      JSON.stringify(data.headers),
      data.body ? new Uint8Array(data.body) : null,
      data.rootPath,
    );
    const [meta, body] = result.toJs();
    result.destroy();
    port.postMessage({ ...JSON.parse(meta), body });
  } catch (error) {
    port.postMessage({
      status: 500,
      headers: [["content-type", "text/plain"]],
      body: new TextEncoder().encode(String(error)),
    });
  }
};
