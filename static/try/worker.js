// The worker of the try page: it holds the checker (a WebAssembly module) and its library, and checks the text it is given.
// Everything stays in this worker: the text is not sent to any server, and nothing is fetched after the first check but
// the two files below, which are this site's own.
import { Tree, run } from "./wasi.js";

const WASM = "antt.wasm.gz";
const PACK = "std.bin.gz";
const CACHE_NAME = "antt-checker-v1";

let loaded = null;

/** The bytes of a file of this site that is packed with gzip, kept in the browser's own cache so that the next visit needs no network.
 *  If the server has already unpacked it on the way (a header can say so), the bytes are not packed any more, and are taken as they are. */
async function fetchPacked(name, version, onBytes) {
  const url = new URL(name, import.meta.url);
  url.searchParams.set("v", version);
  let cache = null;
  try { cache = await caches.open(CACHE_NAME); } catch { /* a private window may have none */ }
  let response = cache ? await cache.match(url) : undefined;
  if (!response) {
    response = await fetch(url);
    if (!response.ok) throw new Error(`${name}: ${response.status}`);
    if (cache) { try { await cache.put(url, response.clone()); } catch { /* a full disk */ } }
  }
  const parts = [];
  let size = 0;
  const reader = response.body.getReader();
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    parts.push(value);
    size += value.length;
    onBytes(value.length);
  }
  const packed = new Uint8Array(size);
  let at = 0;
  for (const p of parts) { packed.set(p, at); at += p.length; }
  if (packed[0] !== 0x1f || packed[1] !== 0x8b) return packed;
  const out = new Blob([packed]).stream().pipeThrough(new DecompressionStream("gzip"));
  return new Uint8Array(await new Response(out).arrayBuffer());
}

function unpack(bytes) {
  const buffer = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
  const view = new DataView(buffer);
  const head = new TextDecoder().decode(new Uint8Array(buffer, 0, 8));
  if (head !== "ANTTPACK") throw new Error("the library file is not what was expected");
  const count = view.getUint32(8, true);
  let at = 12;
  const files = [];
  for (let i = 0; i < count; i++) {
    const length = view.getUint16(at, true);
    const path = new TextDecoder().decode(new Uint8Array(buffer, at + 2, length));
    const size = view.getUint32(at + 2 + length, true);
    files.push([path, size]);
    at += 2 + length + 4;
  }
  return files.map(([path, size]) => {
    const bytes = new Uint8Array(buffer, at, size);
    at += size;
    return [path, bytes];
  });
}

async function load(version, post) {
  if (loaded) return loaded;
  let total = 0;
  const count = (n) => { total += n; post({ type: "loading", bytes: total }); };
  const wasm = fetchPacked(WASM, version, count).then((bytes) => WebAssembly.compile(bytes));
  const pack = fetchPacked(PACK, version, count).then(unpack);
  const [module, files] = await Promise.all([wasm, pack]);
  loaded = { module, files };
  return loaded;
}

const decoder = new TextDecoder();

async function check(message) {
  const { module, files } = await load(message.version, (m) => postMessage(m));
  postMessage({ type: "checking" });
  const tree = new Tree();
  for (const [path, bytes] of files) tree.put(path, bytes.slice());
  tree.put("try/src/Try.antt", new TextEncoder().encode(message.source));
  const chunks = [];
  const take = (parts) => { for (const p of parts) chunks.push(p); };
  const started = performance.now();
  const result = await run(module, {
    tree,
    args: ["antt", "check", ...(message.flags ?? []), "try/src/Try.antt"],
    env: { ANTT_CACHE_DIR: "/cache", ANTT_STACK_KIB: String(message.stackKiB ?? 900) },
    out: take,
    err: take,
  });
  const text = decoder.decode(await new Blob(chunks).arrayBuffer());
  return { ...result, text, ms: Math.round(performance.now() - started) };
}

onmessage = async ({ data }) => {
  if (data.type !== "check") return;
  try {
    const result = await check(data);
    postMessage({ type: "done", id: data.id, ...result });
  } catch (e) {
    postMessage({ type: "done", id: data.id, status: null, trap: String(e && e.message ? e.message : e), text: "", ms: 0, failedToLoad: true });
  }
};
