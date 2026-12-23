// A WASI "preview 1" host for the checker: a file system that lives in memory, standard output and error that are
// collected, one clock, no network, no second process. It is all the checker needs to run in a browser tab, and it
// sends nothing anywhere: the files are byte arrays in this page's memory.
//
// Written for this page. Apache 2.0, like the rest of the site.

const ESUCCESS = 0, EBADF = 8, EEXIST = 20, EINVAL = 28, EIO = 29, EISDIR = 31, ENOENT = 44, ENOSYS = 52, ENOTDIR = 54, ENOTEMPTY = 55, ESPIPE = 70, ENAMETOOLONG = 37, EPERM = 63;
const DIR = 3, FILE = 4, CHAR = 2;
const CREAT = 1, DIRECTORY = 2, EXCL = 4, TRUNC = 8;
const APPEND = 1;

/** The code of the last `proc_exit`. Cleanup code in the module runs while the exit unwinds it and may trap; the code the module ended with still counts. */
let lastExit = null;

/** Thrown by `proc_exit`: the code the module ended with. */
export class Exit {
  constructor(code) { this.code = code; }
}

let nextInode = 1n;

class File {
  constructor(bytes = new Uint8Array(0)) {
    this.data = bytes; this.size = bytes.length; this.mtime = now(); this.ino = nextInode++; this.links = 1;
  }
  get type() { return FILE; }
  reserve(n) {
    if (n > this.data.length) {
      const grown = new Uint8Array(Math.max(n, this.data.length * 2, 64));
      grown.set(this.data.subarray(0, this.size));
      this.data = grown;
    }
  }
  truncate(n) {
    if (n > this.size) { this.reserve(n); this.data.fill(0, this.size, n); }
    this.size = n; this.mtime = now();
  }
}

class Dir {
  constructor() { this.entries = new Map(); this.mtime = now(); this.ino = nextInode++; this.links = 1; }
  get type() { return DIR; }
}

function now() { return BigInt(Date.now()) * 1000000n; }

/** A tree of files: `put("a/b.txt", bytes)`, `get`, `list`. The module sees it under the preopened folder "/". */
export class Tree {
  constructor() { this.root = new Dir(); }
  walk(path, make = false) {
    let at = this.root;
    for (const part of path.split("/").filter((p) => p && p !== ".")) {
      let next = at.entries.get(part);
      if (!next) {
        if (!make) return null;
        next = new Dir(); at.entries.set(part, next);
      }
      if (next.type !== DIR) return null;
      at = next;
    }
    return at;
  }
  put(path, bytes) {
    const parts = path.split("/").filter(Boolean);
    const name = parts.pop();
    const dir = this.walk(parts.join("/"), true);
    dir.entries.set(name, new File(bytes));
  }
  get(path) {
    const parts = path.split("/").filter(Boolean);
    const name = parts.pop();
    const dir = this.walk(parts.join("/"));
    const file = dir && dir.entries.get(name);
    return file && file.type === FILE ? file.data.subarray(0, file.size) : null;
  }
  /** Every file below `path`, as [path, bytes]. */
  files(path = "") {
    const out = [];
    const go = (dir, prefix) => {
      for (const [name, node] of [...dir.entries].sort((a, b) => (a[0] < b[0] ? -1 : 1))) {
        if (node.type === DIR) go(node, prefix + name + "/");
        else out.push([prefix + name, node.data.subarray(0, node.size)]);
      }
    };
    const start = this.walk(path);
    if (start) go(start, path ? path.replace(/\/?$/, "/") : "");
    return out;
  }
}

/**
 * The imports of a module.  `tree` holds its files (the module's "/" is `tree.root`); `args` and `env` are what it is
 * started with; `out` is called with each piece of text written to standard output (fd 1) and `err` for fd 2.
 * `host.memory` is set once the module is instantiated.
 */
export function wasi({ tree, args = [], env = {}, out = () => {}, err = () => {}, random = (a) => crypto.getRandomValues(a) }) {
  const host = { memory: null };
  const encoder = new TextEncoder();
  const view = () => new DataView(host.memory.buffer);
  const bytes = () => new Uint8Array(host.memory.buffer);
  const text = (ptr, len) => new TextDecoder().decode(bytes().subarray(ptr, ptr + len));
  const argv = args.map((a) => encoder.encode(a + "\0"));
  const environ = Object.entries(env).map(([k, v]) => encoder.encode(`${k}=${v}\0`));
  const start = performance.now();

  // The open things. 0, 1, 2 are the standard streams; 3 is the folder "/".
  const fds = new Map();
  fds.set(0, { kind: "stdin" });
  fds.set(1, { kind: "out", write: out });
  fds.set(2, { kind: "out", write: err });
  fds.set(3, { kind: "node", node: tree.root, pre: "/", pos: 0, flags: 0, dirPos: 0 });
  let top = 4;

  const fail = (code) => code;

  /** The node that `path` names below the folder `base`, and what is left of the path when one step is missing. */
  function resolve(base, path, { parent = false } = {}) {
    if (path.length > 4096) return { code: ENAMETOOLONG };
    const parts = path.split("/").filter((p) => p !== "" && p !== ".");
    let at = base; const trail = [];
    let name = null;
    if (parent) { name = parts.pop() ?? null; }
    for (const part of parts) {
      if (at.type !== DIR) return { code: ENOTDIR };
      if (part === "..") { at = trail.pop() ?? at; continue; }
      const next = at.entries.get(part);
      if (!next) return { code: ENOENT };
      trail.push(at); at = next;
    }
    if (parent) {
      if (at.type !== DIR) return { code: ENOTDIR };
      return { dir: at, name, code: ESUCCESS };
    }
    return { node: at, code: ESUCCESS };
  }

  function stat(node, at) {
    const v = view();
    v.setBigUint64(at, 0n, true);
    v.setBigUint64(at + 8, node.ino ?? 0n, true);
    v.setUint8(at + 16, node.type);
    v.setBigUint64(at + 24, BigInt(node.links ?? 1), true);
    v.setBigUint64(at + 32, node.type === FILE ? BigInt(node.size) : 4096n, true);
    const t = node.mtime ?? 0n;
    v.setBigUint64(at + 40, t, true);
    v.setBigUint64(at + 48, t, true);
    v.setBigUint64(at + 56, t, true);
  }

  function iovecs(ptr, count) {
    const v = view(), list = [];
    for (let i = 0; i < count; i++) list.push([v.getUint32(ptr + i * 8, true), v.getUint32(ptr + i * 8 + 4, true)]);
    return list;
  }

  function readInto(file, pos, list, ret) {
    const mem = bytes();
    let done = 0;
    for (const [buf, len] of list) {
      const n = Math.max(0, Math.min(len, file.size - (pos + done)));
      if (n > 0) mem.set(file.data.subarray(pos + done, pos + done + n), buf);
      done += n;
      if (n < len) break;
    }
    view().setUint32(ret, done, true);
    return done;
  }

  function writeFrom(file, pos, list, ret) {
    const mem = bytes();
    let total = 0;
    for (const [, len] of list) total += len;
    file.reserve(pos + total);
    if (pos > file.size) file.data.fill(0, file.size, pos);
    let at = pos;
    for (const [buf, len] of list) { file.data.set(mem.subarray(buf, buf + len), at); at += len; }
    if (at > file.size) file.size = at;
    file.mtime = now();
    view().setUint32(ret, total, true);
    return total;
  }

  const imports = {
    args_sizes_get(count, size) {
      const v = view(); v.setUint32(count, argv.length, true); v.setUint32(size, argv.reduce((s, a) => s + a.length, 0), true);
      return ESUCCESS;
    },
    args_get(ptrs, buf) {
      const v = view(), m = bytes(); let at = buf;
      argv.forEach((a, i) => { v.setUint32(ptrs + i * 4, at, true); m.set(a, at); at += a.length; });
      return ESUCCESS;
    },
    environ_sizes_get(count, size) {
      const v = view(); v.setUint32(count, environ.length, true); v.setUint32(size, environ.reduce((s, a) => s + a.length, 0), true);
      return ESUCCESS;
    },
    environ_get(ptrs, buf) {
      const v = view(), m = bytes(); let at = buf;
      environ.forEach((a, i) => { v.setUint32(ptrs + i * 4, at, true); m.set(a, at); at += a.length; });
      return ESUCCESS;
    },
    clock_res_get(id, ret) { view().setBigUint64(ret, 1000n, true); return ESUCCESS; },
    clock_time_get(id, precision, ret) {
      const t = id === 0 ? now() : BigInt(Math.round(performance.now() * 1e6));
      view().setBigUint64(ret, t, true);
      return ESUCCESS;
    },
    random_get(ptr, len) {
      const m = bytes();
      for (let at = 0; at < len; at += 65536) random(m.subarray(ptr + at, ptr + Math.min(len, at + 65536)));
      return ESUCCESS;
    },
    sched_yield() { return ESUCCESS; },
    proc_exit(code) { lastExit = code; throw new Exit(code); },
    proc_raise() { return ENOSYS; },
    poll_oneoff(inp, outp, n, ret) {
      // A clock wait and nothing else is asked of a module that has one thread: it is over at once.
      view().setUint32(ret, 0, true);
      return ESUCCESS;
    },

    fd_prestat_get(fd, ret) {
      const f = fds.get(fd);
      if (!f || !f.pre) return EBADF;
      const v = view(); v.setUint8(ret, 0); v.setUint32(ret + 4, f.pre.length, true);
      return ESUCCESS;
    },
    fd_prestat_dir_name(fd, ptr, len) {
      const f = fds.get(fd);
      if (!f || !f.pre) return EBADF;
      bytes().set(encoder.encode(f.pre).subarray(0, len), ptr);
      return ESUCCESS;
    },
    fd_close(fd) { return fds.delete(fd) ? ESUCCESS : EBADF; },
    fd_renumber(from, to) {
      const f = fds.get(from); if (!f) return EBADF;
      fds.set(to, f); fds.delete(from); return ESUCCESS;
    },
    fd_sync(fd) { return fds.has(fd) ? ESUCCESS : EBADF; },
    fd_datasync(fd) { return fds.has(fd) ? ESUCCESS : EBADF; },
    fd_advise(fd) { return fds.has(fd) ? ESUCCESS : EBADF; },
    fd_allocate(fd, offset, len) {
      const f = fds.get(fd); if (!f || f.kind !== "node" || f.node.type !== FILE) return EBADF;
      const end = Number(offset + len);
      if (end > f.node.size) f.node.truncate(end);
      return ESUCCESS;
    },
    fd_fdstat_get(fd, ret) {
      const f = fds.get(fd); if (!f) return EBADF;
      const v = view();
      const type = f.kind === "node" ? f.node.type : CHAR;
      v.setUint8(ret, type); v.setUint8(ret + 1, 0); v.setUint16(ret + 2, f.flags ?? 0, true);
      v.setBigUint64(ret + 8, 0x1fffffffn, true); v.setBigUint64(ret + 16, 0x1fffffffn, true);
      return ESUCCESS;
    },
    fd_fdstat_set_flags(fd, flags) { const f = fds.get(fd); if (!f) return EBADF; f.flags = flags; return ESUCCESS; },
    fd_fdstat_set_rights(fd) { return fds.has(fd) ? ESUCCESS : EBADF; },
    fd_filestat_get(fd, ret) {
      const f = fds.get(fd); if (!f) return EBADF;
      if (f.kind !== "node") {
        const v = view(); for (let i = 0; i < 64; i += 8) v.setBigUint64(ret + i, 0n, true);
        v.setUint8(ret + 16, CHAR); return ESUCCESS;
      }
      stat(f.node, ret); return ESUCCESS;
    },
    fd_filestat_set_size(fd, size) {
      const f = fds.get(fd); if (!f || f.kind !== "node" || f.node.type !== FILE) return EBADF;
      f.node.truncate(Number(size)); return ESUCCESS;
    },
    fd_filestat_set_times(fd) { return fds.has(fd) ? ESUCCESS : EBADF; },
    fd_seek(fd, offset, whence, ret) {
      const f = fds.get(fd); if (!f) return EBADF;
      if (f.kind !== "node" || f.node.type !== FILE) return ESPIPE;
      let at = whence === 0 ? Number(offset) : whence === 1 ? f.pos + Number(offset) : f.node.size + Number(offset);
      if (at < 0) return EINVAL;
      f.pos = at; view().setBigUint64(ret, BigInt(at), true);
      return ESUCCESS;
    },
    fd_tell(fd, ret) {
      const f = fds.get(fd); if (!f) return EBADF;
      if (f.kind !== "node" || f.node.type !== FILE) return ESPIPE;
      view().setBigUint64(ret, BigInt(f.pos), true); return ESUCCESS;
    },
    fd_read(fd, iov, count, ret) {
      const f = fds.get(fd); if (!f) return EBADF;
      if (f.kind === "stdin") { view().setUint32(ret, 0, true); return ESUCCESS; }
      if (f.kind !== "node") return EBADF;
      if (f.node.type === DIR) return EISDIR;
      f.pos += readInto(f.node, f.pos, iovecs(iov, count), ret);
      return ESUCCESS;
    },
    fd_pread(fd, iov, count, offset, ret) {
      const f = fds.get(fd); if (!f || f.kind !== "node") return EBADF;
      if (f.node.type === DIR) return EISDIR;
      readInto(f.node, Number(offset), iovecs(iov, count), ret); return ESUCCESS;
    },
    fd_write(fd, iov, count, ret) {
      const f = fds.get(fd); if (!f) return EBADF;
      const list = iovecs(iov, count);
      if (f.kind === "out") {
        const m = bytes(); let total = 0;
        const parts = list.map(([b, l]) => { total += l; return m.slice(b, b + l); });
        f.write(parts);
        view().setUint32(ret, total, true); return ESUCCESS;
      }
      if (f.kind !== "node") return EBADF;
      if (f.node.type === DIR) return EISDIR;
      if (f.flags & APPEND) f.pos = f.node.size;
      f.pos += writeFrom(f.node, f.pos, list, ret);
      return ESUCCESS;
    },
    fd_pwrite(fd, iov, count, offset, ret) {
      const f = fds.get(fd); if (!f || f.kind !== "node") return EBADF;
      if (f.node.type === DIR) return EISDIR;
      writeFrom(f.node, Number(offset), iovecs(iov, count), ret); return ESUCCESS;
    },
    fd_readdir(fd, buf, len, cookie, ret) {
      const f = fds.get(fd); if (!f || f.kind !== "node") return EBADF;
      if (f.node.type !== DIR) return ENOTDIR;
      const names = [".", "..", ...[...f.node.entries.keys()].sort()];
      const m = bytes(), v = view();
      let used = 0;
      for (let i = Number(cookie); i < names.length; i++) {
        const name = names[i];
        const raw = encoder.encode(name);
        const node = i < 2 ? f.node : f.node.entries.get(name);
        const head = new ArrayBuffer(24), h = new DataView(head);
        h.setBigUint64(0, BigInt(i + 1), true); h.setBigUint64(8, node.ino ?? 0n, true);
        h.setUint32(16, raw.length, true); h.setUint8(20, node.type);
        const entry = new Uint8Array(24 + raw.length);
        entry.set(new Uint8Array(head), 0); entry.set(raw, 24);
        const room = len - used;
        m.set(entry.subarray(0, Math.min(entry.length, room)), buf + used);
        used += Math.min(entry.length, room);
        if (entry.length > room) break;
      }
      v.setUint32(ret, used, true);
      return ESUCCESS;
    },

    path_open(fd, dirflags, path, pathLen, oflags, rightsBase, rightsInh, fdflags, ret) {
      const base = fds.get(fd); if (!base || base.kind !== "node") return EBADF;
      const name = text(path, pathLen);
      const r = resolve(base.node, name, { parent: true });
      if (r.code) return r.code;
      let node;
      if (r.name === null) node = r.dir;
      else {
        node = r.name === ".." ? null : r.dir.entries.get(r.name);
        if (r.name === ".." ) { const t = resolve(base.node, name); if (t.code) return t.code; node = t.node; }
        if (node) {
          if (oflags & CREAT && oflags & EXCL) return EEXIST;
        } else {
          if (!(oflags & CREAT)) return ENOENT;
          node = oflags & DIRECTORY ? new Dir() : new File();
          r.dir.entries.set(r.name, node); r.dir.mtime = now();
        }
      }
      if (oflags & DIRECTORY && node.type !== DIR) return ENOTDIR;
      if (oflags & TRUNC && node.type === FILE) node.truncate(0);
      const id = top++;
      fds.set(id, { kind: "node", node, pos: 0, flags: fdflags, dirPos: 0 });
      view().setUint32(ret, id, true);
      return ESUCCESS;
    },
    path_filestat_get(fd, flags, path, pathLen, ret) {
      const base = fds.get(fd); if (!base || base.kind !== "node") return EBADF;
      const r = resolve(base.node, text(path, pathLen));
      if (r.code) return r.code;
      stat(r.node, ret); return ESUCCESS;
    },
    path_filestat_set_times() { return ESUCCESS; },
    path_create_directory(fd, path, pathLen) {
      const base = fds.get(fd); if (!base || base.kind !== "node") return EBADF;
      const r = resolve(base.node, text(path, pathLen), { parent: true });
      if (r.code) return r.code;
      if (r.name === null || r.dir.entries.has(r.name)) return EEXIST;
      r.dir.entries.set(r.name, new Dir()); r.dir.mtime = now();
      return ESUCCESS;
    },
    path_remove_directory(fd, path, pathLen) {
      const base = fds.get(fd); if (!base || base.kind !== "node") return EBADF;
      const r = resolve(base.node, text(path, pathLen), { parent: true });
      if (r.code) return r.code;
      const node = r.name === null ? null : r.dir.entries.get(r.name);
      if (!node) return ENOENT;
      if (node.type !== DIR) return ENOTDIR;
      if (node.entries.size) return ENOTEMPTY;
      r.dir.entries.delete(r.name); return ESUCCESS;
    },
    path_unlink_file(fd, path, pathLen) {
      const base = fds.get(fd); if (!base || base.kind !== "node") return EBADF;
      const r = resolve(base.node, text(path, pathLen), { parent: true });
      if (r.code) return r.code;
      const node = r.name === null ? null : r.dir.entries.get(r.name);
      if (!node) return ENOENT;
      if (node.type === DIR) return EISDIR;
      node.links -= 1; r.dir.entries.delete(r.name); return ESUCCESS;
    },
    path_rename(fd, path, pathLen, toFd, to, toLen) {
      const a = fds.get(fd), b = fds.get(toFd);
      if (!a || !b || a.kind !== "node" || b.kind !== "node") return EBADF;
      const from = resolve(a.node, text(path, pathLen), { parent: true });
      if (from.code) return from.code;
      const into = resolve(b.node, text(to, toLen), { parent: true });
      if (into.code) return into.code;
      const node = from.name === null ? null : from.dir.entries.get(from.name);
      if (!node || into.name === null) return ENOENT;
      const there = into.dir.entries.get(into.name);
      if (there) {
        if (there.type === DIR && (node.type !== DIR || there.entries.size)) return there.type === DIR ? ENOTEMPTY : EISDIR;
        if (there.type !== DIR && node.type === DIR) return ENOTDIR;
      }
      from.dir.entries.delete(from.name);
      into.dir.entries.set(into.name, node);
      return ESUCCESS;
    },
    path_link(fd, flags, path, pathLen, toFd, to, toLen) {
      const a = fds.get(fd), b = fds.get(toFd);
      if (!a || !b || a.kind !== "node" || b.kind !== "node") return EBADF;
      const from = resolve(a.node, text(path, pathLen));
      if (from.code) return from.code;
      if (from.node.type === DIR) return EPERM;
      const into = resolve(b.node, text(to, toLen), { parent: true });
      if (into.code) return into.code;
      if (into.name === null || into.dir.entries.has(into.name)) return EEXIST;
      from.node.links += 1; into.dir.entries.set(into.name, from.node);
      return ESUCCESS;
    },
    path_readlink() { return EINVAL; },
    path_symlink() { return ENOSYS; },
    sock_accept() { return ENOSYS; },
    sock_recv() { return ENOSYS; },
    sock_send() { return ENOSYS; },
    sock_shutdown() { return ENOSYS; },
  };
  void start; void fail; void EIO;
  return { imports: { wasi_snapshot_preview1: imports }, host };
}

/**
 * Runs `module` (a compiled WebAssembly.Module) with `args`, over `tree`. Resolves to
 * `{ status, trap }`: `status` is the code the module ended with by itself (`null` when it did not),
 * `trap` is why it stopped otherwise (a trap of the module itself, such as memory it could not get), or `null`.
 * A module that did not end by itself has given NO verdict, whatever it printed.
 */
export async function run(module, { tree, args, env, out, err }) {
  const { imports, host } = wasi({ tree, args, env, out, err });
  let instance;
  try {
    instance = await WebAssembly.instantiate(module, imports);
  } catch (e) {
    return { status: null, trap: `could not start: ${e && e.message ? e.message : e}` };
  }
  host.memory = instance.exports.memory;
  lastExit = null;
  try {
    instance.exports._start();
    return { status: 0, trap: null };
  } catch (e) {
    if (e instanceof Exit) return { status: e.code, trap: null };
    if (lastExit !== null) return { status: lastExit, trap: null };
    return { status: null, trap: String(e && e.message ? e.message : e) };
  }
}
