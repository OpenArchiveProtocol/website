// Offline conformance verifier for OAP v0.5 core & v0.6 profile vectors (Node.js ESM, zero external deps).
import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const MIN_SAFE_BIG = -9007199254740991n;
const MAX_SAFE_BIG = 9007199254740991n;

const CHK_LEAF = Buffer.from("OAP-CHK-LEAF-v0.5\x00", "utf8");
const CHK_NODE = Buffer.from("OAP-CHK-NODE-v0.5\x00", "utf8");
const CHK_COMMIT = Buffer.from("OAP-CHK-COMMIT-v0.5\x00", "utf8");
const KEYSET_PREFIX = Buffer.from("OAP-KEYSET-v0.5\x00", "utf8");
const KEYSET_ID_PREFIX = Buffer.from("OAP-KEYSET-ID-v0.5\x00", "utf8");
const REC_KEY_PREFIX = Buffer.from("OAP-REC-KEY-v0.5\x00", "utf8");
const TREE_LEAF_PREFIX = Buffer.from("OAP-TREE-LEAF-v0.5\x00", "utf8");
const TREE_NODE_PREFIX = Buffer.from("OAP-TREE-NODE-v0.5\x00", "utf8");

const ALLOWED_SIG_ALGS = new Set(["ed25519", "ml-dsa-65", "slh-dsa-sha2-128s", "secp256k1-schnorr"]);
const PQ_POLICIES = new Set(["hybrid_required", "pq_only"]);

// --- Pure-JS BLAKE3 (256-bit default output) ---
const B3_IV = new Uint32Array([
  0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
  0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
]);
const B3_PERM = [2, 6, 3, 10, 7, 0, 4, 13, 1, 11, 12, 5, 9, 14, 15, 8];
const CHUNK_START = 1, CHUNK_END = 2, PARENT = 4, ROOT = 8;

function rotr32(x, n) {
  return ((x >>> n) | (x << (32 - n))) >>> 0;
}

function b3G(s, a, b, c, d, mx, my) {
  s[a] = (s[a] + s[b] + mx) >>> 0;
  s[d] = rotr32(s[d] ^ s[a], 16);
  s[c] = (s[c] + s[d]) >>> 0;
  s[b] = rotr32(s[b] ^ s[c], 12);
  s[a] = (s[a] + s[b] + my) >>> 0;
  s[d] = rotr32(s[d] ^ s[a], 8);
  s[c] = (s[c] + s[d]) >>> 0;
  s[b] = rotr32(s[b] ^ s[c], 7);
}

function b3Compress(cv, words, counterBig, blockLen, flags) {
  const s = new Uint32Array([
    cv[0], cv[1], cv[2], cv[3], cv[4], cv[5], cv[6], cv[7],
    B3_IV[0], B3_IV[1], B3_IV[2], B3_IV[3],
    Number(counterBig & 0xffffffffn), Number((counterBig >> 32n) & 0xffffffffn), blockLen >>> 0, flags >>> 0,
  ]);
  let m = Uint32Array.from(words);
  for (let r = 0; r < 7; r++) {
    b3G(s, 0, 4, 8, 12, m[0], m[1]);
    b3G(s, 1, 5, 9, 13, m[2], m[3]);
    b3G(s, 2, 6, 10, 14, m[4], m[5]);
    b3G(s, 3, 7, 11, 15, m[6], m[7]);
    b3G(s, 0, 5, 10, 15, m[8], m[9]);
    b3G(s, 1, 6, 11, 12, m[10], m[11]);
    b3G(s, 2, 7, 8, 13, m[12], m[13]);
    b3G(s, 3, 4, 9, 14, m[14], m[15]);
    if (r < 6) {
      const next = new Uint32Array(16);
      for (let i = 0; i < 16; i++) next[i] = m[B3_PERM[i]];
      m = next;
    }
  }
  for (let i = 0; i < 8; i++) {
    s[i] = (s[i] ^ s[i + 8]) >>> 0;
    s[i + 8] = (s[i + 8] ^ cv[i]) >>> 0;
  }
  return s;
}

function b3Chunk(chunkBuf, counterBig) {
  let cv = Uint32Array.from(B3_IV);
  const total = chunkBuf.length;
  if (total === 0) {
    return { cv, words: new Uint32Array(16), counterBig, blen: 0, flags: CHUNK_START | CHUNK_END };
  }
  const blocks = Math.ceil(total / 64);
  for (let idx = 0; idx < blocks; idx++) {
    const sub = chunkBuf.subarray(idx * 64, (idx + 1) * 64);
    const padded = Buffer.alloc(64);
    sub.copy(padded);
    const words = new Uint32Array(16);
    for (let w = 0; w < 16; w++) words[w] = padded.readUInt32LE(w * 4);
    const flags = (idx === 0 ? CHUNK_START : 0) | (idx === blocks - 1 ? CHUNK_END : 0);
    if (idx === blocks - 1) return { cv, words, counterBig, blen: sub.length, flags };
    cv = b3Compress(cv, words, counterBig, sub.length, flags).subarray(0, 8);
  }
}

function wordsToBuf(w8) {
  const out = Buffer.alloc(32);
  for (let i = 0; i < 8; i++) out.writeUInt32LE(w8[i], i * 4);
  return out;
}

function blake3(dataBuf) {
  if (dataBuf.length <= 1024) {
    const c = b3Chunk(dataBuf, 0n);
    return wordsToBuf(b3Compress(c.cv, c.words, c.counterBig, c.blen, c.flags | ROOT).subarray(0, 8));
  }
  const stack = [];
  const numChunks = Math.ceil(dataBuf.length / 1024);
  for (let idx = 0; idx < numChunks; idx++) {
    const ch = dataBuf.subarray(idx * 1024, (idx + 1) * 1024);
    const c = b3Chunk(ch, BigInt(idx));
    let newCv = b3Compress(c.cv, c.words, c.counterBig, c.blen, c.flags).subarray(0, 8);
    let totalChunks = idx + 1;
    if (idx < numChunks - 1) {
      while ((totalChunks & 1) === 0) {
        const left = stack.pop();
        const combined = new Uint32Array(16);
        combined.set(left, 0);
        combined.set(newCv, 8);
        newCv = b3Compress(B3_IV, combined, 0n, 64, PARENT).subarray(0, 8);
        totalChunks >>= 1;
      }
      stack.push(newCv);
    } else {
      let cur = newCv;
      while (stack.length > 1) {
        const left = stack.pop();
        const combined = new Uint32Array(16);
        combined.set(left, 0);
        combined.set(cur, 8);
        cur = b3Compress(B3_IV, combined, 0n, 64, PARENT).subarray(0, 8);
      }
      const left = stack.pop();
      const combined = new Uint32Array(16);
      combined.set(left, 0);
      combined.set(cur, 8);
      return wordsToBuf(b3Compress(B3_IV, combined, 0n, 64, PARENT | ROOT).subarray(0, 8));
    }
  }
}

const sha256 = (b) => crypto.createHash("sha256").update(b).digest();
const sha3_256 = (b) => crypto.createHash("sha3-256").update(b).digest();
const sha1 = (b) => crypto.createHash("sha1").update(b).digest();

function hashAlg(alg, data) {
  if (alg === "blake3") return blake3(data);
  if (alg === "sha256") return sha256(data);
  if (alg === "sha3-256") return sha3_256(data);
  throw new Error(`unsupported hash alg ${alg}`);
}

// --- Strict Integer-Only RFC 8785 JCS Parser & Serializer ---
function hasLoneSurrogate(str) {
  for (let i = 0; i < str.length; i++) {
    const c = str.charCodeAt(i);
    if (c >= 0xd800 && c <= 0xdbff) {
      if (i + 1 >= str.length) return true;
      const d = str.charCodeAt(i + 1);
      if (d < 0xdc00 || d > 0xdfff) return true;
      i++;
    } else if (c >= 0xdc00 && c <= 0xdfff) {
      return true;
    }
  }
  return false;
}

function parseStrictJSON(text) {
  let pos = 0;
  const n = text.length;
  const skipWS = () => {
    while (pos < n && (text[pos] === " " || text[pos] === "\t" || text[pos] === "\n" || text[pos] === "\r")) pos++;
  };
  const readHex4 = () => {
    if (pos + 4 > n) throw new Error("truncated unicode escape");
    const sub = text.slice(pos, pos + 4);
    if (!/^[0-9a-fA-F]{4}$/.test(sub)) throw new Error("invalid unicode hex");
    pos += 4;
    return parseInt(sub, 16);
  };
  const parseString = () => {
    if (text[pos] !== '"') throw new Error("expected '\"'");
    pos++;
    let out = "";
    while (pos < n) {
      const ch = text[pos];
      if (ch === '"') {
        pos++;
        if (hasLoneSurrogate(out)) throw new Error("lone surrogate");
        return out;
      }
      const code = text.charCodeAt(pos);
      if (code < 0x20) throw new Error("unescaped control byte");
      if (ch !== "\\") {
        out += ch;
        pos++;
        continue;
      }
      pos++;
      if (pos >= n) throw new Error("truncated escape");
      const esc = text[pos++];
      if (esc === '"' || esc === "\\" || esc === "/") out += esc;
      else if (esc === "b") out += "\b";
      else if (esc === "f") out += "\f";
      else if (esc === "n") out += "\n";
      else if (esc === "r") out += "\r";
      else if (esc === "t") out += "\t";
      else if (esc === "u") {
        const u1 = readHex4();
        if (u1 >= 0xd800 && u1 <= 0xdbff) {
          if (text.slice(pos, pos + 2) !== "\\u") throw new Error("unpaired high surrogate");
          pos += 2;
          const u2 = readHex4();
          if (u2 < 0xdc00 || u2 > 0xdfff) throw new Error("invalid low surrogate");
          out += String.fromCharCode(u1, u2);
        } else if (u1 >= 0xdc00 && u1 <= 0xdfff) {
          throw new Error("unpaired low surrogate");
        } else {
          out += String.fromCharCode(u1);
        }
      } else {
        throw new Error(`invalid escape \\${esc}`);
      }
    }
    throw new Error("unterminated string");
  };
  const parseNumber = () => {
    const start = pos;
    if (text[pos] === "-") {
      pos++;
      if (pos >= n) throw new Error("truncated number");
    }
    if (text[pos] < "0" || text[pos] > "9") throw new Error("invalid number");
    if (text[pos] === "0") {
      pos++;
      if (pos < n && text[pos] >= "0" && text[pos] <= "9") throw new Error("leading zero");
    } else {
      while (pos < n && text[pos] >= "0" && text[pos] <= "9") pos++;
    }
    if (pos < n && (text[pos] === "." || text[pos] === "e" || text[pos] === "E")) {
      throw new Error("floating-point numbers forbidden");
    }
    const raw = text.slice(start, pos);
    if (raw === "-0") return 0;
    const big = BigInt(raw);
    if (big < MIN_SAFE_BIG || big > MAX_SAFE_BIG) throw new Error("integer exceeds IEEE-754 safe bounds");
    return Number(big);
  };
  const parseValue = () => {
    skipWS();
    if (pos >= n) throw new Error("unexpected EOF");
    const ch = text[pos];
    if (ch === "n" && text.startsWith("null", pos)) { pos += 4; return null; }
    if (ch === "t" && text.startsWith("true", pos)) { pos += 4; return true; }
    if (ch === "f" && text.startsWith("false", pos)) { pos += 5; return false; }
    if (ch === '"') return parseString();
    if (ch === "[") {
      pos++;
      skipWS();
      if (pos < n && text[pos] === "]") { pos++; return []; }
      const arr = [];
      while (true) {
        arr.push(parseValue());
        skipWS();
        if (pos >= n) throw new Error("unterminated array");
        if (text[pos] === ",") pos++;
        else if (text[pos] === "]") { pos++; return arr; }
        else throw new Error("expected ',' or ']'");
      }
    }
    if (ch === "{") {
      pos++;
      skipWS();
      if (pos < n && text[pos] === "}") { pos++; return Object.create(null); }
      const obj = Object.create(null);
      const seen = new Set();
      while (true) {
        skipWS();
        if (pos >= n || text[pos] !== '"') throw new Error("expected object key");
        const key = parseString();
        if (seen.has(key)) throw new Error(`duplicate key ${key}`);
        seen.add(key);
        skipWS();
        if (pos >= n || text[pos] !== ":") throw new Error("expected ':'");
        pos++;
        obj[key] = parseValue();
        skipWS();
        if (pos >= n) throw new Error("unterminated object");
        if (text[pos] === ",") pos++;
        else if (text[pos] === "}") { pos++; return obj; }
        else throw new Error("expected ',' or '}'");
      }
    }
    if (ch === "-" || (ch >= "0" && ch <= "9")) return parseNumber();
    throw new Error(`unexpected token ${ch}`);
  };

  const val = parseValue();
  skipWS();
  if (pos !== n) throw new Error("trailing data");
  return val;
}

function compareUTF16CodeUnits(a, b) {
  const len = Math.min(a.length, b.length);
  for (let i = 0; i < len; i++) {
    const ca = a.charCodeAt(i);
    const cb = b.charCodeAt(i);
    if (ca !== cb) return ca - cb;
  }
  return a.length - b.length;
}

function formatJCSString(s) {
  if (hasLoneSurrogate(s)) throw new Error("lone surrogate");
  let out = '"';
  for (let i = 0; i < s.length; i++) {
    const c = s.charCodeAt(i);
    if (c === 0x22) out += '\\"';
    else if (c === 0x5c) out += "\\\\";
    else if (c === 0x08) out += "\\b";
    else if (c === 0x09) out += "\\t";
    else if (c === 0x0a) out += "\\n";
    else if (c === 0x0c) out += "\\f";
    else if (c === 0x0d) out += "\\r";
    else if (c < 0x20) out += "\\u" + c.toString(16).padStart(4, "0");
    else out += s[i];
  }
  return out + '"';
}

function serializeJCS(v) {
  if (v === null) return "null";
  if (typeof v === "boolean") return v ? "true" : "false";
  if (typeof v === "number") {
    if (!Number.isSafeInteger(v)) throw new Error("non-safe integer or float forbidden");
    return Object.is(v, -0) ? "0" : String(v);
  }
  if (typeof v === "string") return formatJCSString(v);
  if (Array.isArray(v)) return "[" + v.map(serializeJCS).join(",") + "]";
  if (typeof v === "object") {
    const keys = Object.keys(v).sort(compareUTF16CodeUnits);
    return "{" + keys.map((k) => `${formatJCSString(k)}:${serializeJCS(v[k])}`).join(",") + "}";
  }
  throw new Error(`unsupported JCS value ${typeof v}`);
}

function canonicalizeJCS(rawJSON) {
  return Buffer.from(serializeJCS(parseStrictJSON(rawJSON)), "utf8");
}

function signingInputJCS(recordType, rawJSON) {
  const parsed = parseStrictJSON(rawJSON);
  const stripped = Object.create(null);
  for (const k of Object.keys(parsed)) {
    if (k !== "signatures" && k !== "batch_proof") stripped[k] = parsed[k];
  }
  return Buffer.concat([
    Buffer.from(`OAP-${recordType.toUpperCase()}-v0.5\x00`, "utf8"),
    Buffer.from(serializeJCS(stripped), "utf8"),
  ]);
}

// --- RFC 8949 Section 4.2 Core Deterministic CBOR Encoder & Strict Decoder ---
function cborHeader(major, argBig) {
  const hi = major << 5;
  if (argBig < 24n) return Buffer.from([hi | Number(argBig)]);
  if (argBig <= 0xffn) return Buffer.from([hi | 24, Number(argBig)]);
  if (argBig <= 0xffffn) {
    const b = Buffer.alloc(3);
    b[0] = hi | 25;
    b.writeUInt16BE(Number(argBig), 1);
    return b;
  }
  if (argBig <= 0xffffffffn) {
    const b = Buffer.alloc(5);
    b[0] = hi | 26;
    b.writeUInt32BE(Number(argBig), 1);
    return b;
  }
  const b = Buffer.alloc(9);
  b[0] = hi | 27;
  b.writeBigUInt64BE(argBig, 1);
  return b;
}

function cborDetEncode(v) {
  if (v === null) return Buffer.from([0xf6]);
  if (typeof v === "boolean") return Buffer.from([v ? 0xf5 : 0xf4]);
  if (typeof v === "number") {
    if (!Number.isSafeInteger(v)) throw new Error("CBOR number must be safe integer");
    const big = BigInt(Object.is(v, -0) ? 0 : v);
    return big >= 0n ? cborHeader(0, big) : cborHeader(1, -1n - big);
  }
  if (typeof v === "string") {
    const raw = Buffer.from(v, "utf8");
    return Buffer.concat([cborHeader(3, BigInt(raw.length)), raw]);
  }
  if (Array.isArray(v)) {
    return Buffer.concat([cborHeader(4, BigInt(v.length)), ...v.map(cborDetEncode)]);
  }
  if (typeof v === "object") {
    const pairs = Object.keys(v).map((k) => [cborDetEncode(k), cborDetEncode(v[k])]);
    pairs.sort((a, b) => Buffer.compare(a[0], b[0]));
    const parts = [cborHeader(5, BigInt(pairs.length))];
    for (const [ek, ev] of pairs) parts.push(ek, ev);
    return Buffer.concat(parts);
  }
  throw new Error(`unsupported CBOR value ${typeof v}`);
}

function cborDetDecodeToJCS(buf) {
  let pos = 0;
  const utf8Dec = new TextDecoder("utf-8", { fatal: true });

  const readArg = (ai) => {
    if (ai < 24) return BigInt(ai);
    if (ai === 24) {
      if (pos + 1 > buf.length) throw new Error("truncated CBOR arg1");
      const v = BigInt(buf[pos++]);
      if (v < 24n) throw new Error("non-shortest 1-byte CBOR arg");
      return v;
    }
    if (ai === 25) {
      if (pos + 2 > buf.length) throw new Error("truncated CBOR arg2");
      const v = BigInt(buf.readUInt16BE(pos));
      pos += 2;
      if (v <= 0xffn) throw new Error("non-shortest 2-byte CBOR arg");
      return v;
    }
    if (ai === 26) {
      if (pos + 4 > buf.length) throw new Error("truncated CBOR arg4");
      const v = BigInt(buf.readUInt32BE(pos));
      pos += 4;
      if (v <= 0xffffn) throw new Error("non-shortest 4-byte CBOR arg");
      return v;
    }
    if (ai === 27) {
      if (pos + 8 > buf.length) throw new Error("truncated CBOR arg8");
      const v = buf.readBigUInt64BE(pos);
      pos += 8;
      if (v <= 0xffffffffn) throw new Error("non-shortest 8-byte CBOR arg");
      return v;
    }
    throw new Error(`forbidden or indefinite CBOR ai ${ai}`);
  };

  const decodeItem = () => {
    if (pos >= buf.length) throw new Error("unexpected CBOR EOF");
    const ib = buf[pos++];
    const major = ib >> 5;
    const ai = ib & 0x1f;
    if (major === 0) {
      const val = readArg(ai);
      if (val > MAX_SAFE_BIG) throw new Error("CBOR uint exceeds 2^53-1");
      return Number(val);
    }
    if (major === 1) {
      const arg = readArg(ai);
      const val = -1n - arg;
      if (val < MIN_SAFE_BIG) throw new Error("CBOR nint below -(2^53-1)");
      return Number(val);
    }
    if (major === 2) throw new Error("CBOR bstr forbidden");
    if (major === 3) {
      const ln = Number(readArg(ai));
      if (pos + ln > buf.length) throw new Error("truncated CBOR tstr");
      const slice = buf.subarray(pos, pos + ln);
      pos += ln;
      return utf8Dec.decode(slice);
    }
    if (major === 4) {
      const cnt = Number(readArg(ai));
      const arr = [];
      for (let i = 0; i < cnt; i++) arr.push(decodeItem());
      return arr;
    }
    if (major === 5) {
      const cnt = Number(readArg(ai));
      const obj = Object.create(null);
      let prevKey = null;
      for (let i = 0; i < cnt; i++) {
        const kStart = pos;
        if (kStart >= buf.length || (buf[kStart] >> 5) !== 3) throw new Error("CBOR map key must be tstr");
        const k = decodeItem();
        const kBytes = buf.subarray(kStart, pos);
        if (prevKey !== null) {
          const cmp = Buffer.compare(prevKey, kBytes);
          if (cmp === 0) throw new Error("duplicate CBOR map key");
          if (cmp > 0) throw new Error("unsorted CBOR map keys");
        }
        prevKey = kBytes;
        obj[k] = decodeItem();
      }
      return obj;
    }
    if (major === 6) throw new Error("CBOR semantic tag forbidden");
    if (major === 7) {
      if (ai === 20) return false;
      if (ai === 21) return true;
      if (ai === 22) return null;
      throw new Error(`CBOR float/simple ${ai} forbidden`);
    }
    throw new Error("unreachable");
  };

  const val = decodeItem();
  if (pos !== buf.length) throw new Error("trailing CBOR bytes");
  return Buffer.from(serializeJCS(val), "utf8");
}

// --- FileTree, Keysets, Piece Length, Bencode, Commitments & Baton Reset ---
function validateRelativePath(p) {
  if (!p || p.includes("\x00") || p.includes("\\") || p.startsWith("/") || p.endsWith("/")) {
    throw new Error(`invalid path ${p}`);
  }
  for (const seg of p.split("/")) {
    if (seg === "" || seg === "." || seg === "..") throw new Error(`forbidden path segment ${seg}`);
  }
}

function comparePathsComponentWise(a, b) {
  const pa = a.split("/").map((s) => Buffer.from(s, "utf8"));
  const pb = b.split("/").map((s) => Buffer.from(s, "utf8"));
  const len = Math.min(pa.length, pb.length);
  for (let i = 0; i < len; i++) {
    const cmp = Buffer.compare(pa[i], pb[i]);
    if (cmp !== 0) return cmp;
  }
  return pa.length - pb.length;
}

function buildFileTreeID(alg, entries) {
  const norm = entries.map((e) => {
    validateRelativePath(e.path);
    return e;
  });
  norm.sort((a, b) => comparePathsComponentWise(a.path, b.path));
  let cur = norm.map((e, i) => {
    if (i > 0 && e.path === norm[i - 1].path) throw new Error("duplicate path");
    let fhash;
    if (alg === "sha256" && e.sha256 && !e.hash.startsWith("sha256:")) {
      fhash = Buffer.from(e.sha256, "hex");
    } else {
      const [tag, hhex] = e.hash.split(":");
      assert.equal(tag, alg);
      fhash = Buffer.from(hhex, "hex");
    }
    return hashAlg(alg, Buffer.concat([
      TREE_LEAF_PREFIX,
      Buffer.from(e.path, "utf8"),
      Buffer.from([0]),
      Buffer.from(String(e.size), "ascii"),
      Buffer.from([0]),
      fhash,
    ]));
  });
  while (cur.length > 1) {
    const next = [];
    for (let i = 0; i < cur.length; i += 2) {
      next.push(i + 1 < cur.length ? hashAlg(alg, Buffer.concat([TREE_NODE_PREFIX, cur[i], cur[i + 1]])) : cur[i]);
    }
    cur = next;
  }
  return { id: `oap:tree:${alg}:${cur[0].toString("hex")}`, sortedPaths: norm.map((e) => e.path) };
}

function validateGenesisKeysetRules(rawJCS) {
  const ks = parseStrictJSON(rawJCS);
  for (const k of ks.keys || []) {
    if (!ALLOWED_SIG_ALGS.has(k.alg)) throw new Error(`forbidden key alg ${k.alg}`);
  }
  for (const s of ks.signatures || []) {
    if (!ALLOWED_SIG_ALGS.has(s.alg)) throw new Error(`forbidden sig alg ${s.alg}`);
  }
  const unsigned = Object.create(null);
  for (const k of Object.keys(ks)) {
    if (k !== "publisher_id" && k !== "signatures") unsigned[k] = ks[k];
  }
  const wantPub = "oap-pub:blake3:" + blake3(Buffer.concat([KEYSET_ID_PREFIX, Buffer.from(serializeJCS(unsigned), "utf8")])).toString("hex");
  if (ks.publisher_id !== wantPub) throw new Error("publisher_id mismatch");
}

function validateRotationRules(prevJCS, nextJCS) {
  const prev = parseStrictJSON(prevJCS);
  const nxt = parseStrictJSON(nextJCS);
  for (const k of nxt.keys || []) {
    if (!ALLOWED_SIG_ALGS.has(k.alg)) throw new Error(`forbidden key alg ${k.alg}`);
  }
  if (nxt.publisher_id !== prev.publisher_id || nxt.sequence !== prev.sequence + 1) {
    throw new Error("rotation mismatch");
  }
  const wantPrev = "blake3:" + blake3(Buffer.concat([KEYSET_PREFIX, canonicalizeJCS(prevJCS)])).toString("hex");
  if (nxt.prev_keyset_digest !== wantPrev) throw new Error("prev_keyset_digest mismatch");
  if (PQ_POLICIES.has(prev.policy) && !PQ_POLICIES.has(nxt.policy)) {
    throw new Error(`policy downgrade forbidden: ${prev.policy} -> ${nxt.policy}`);
  }
}

function pieceLength(sizeBytes) {
  const sz = BigInt(sizeBytes);
  let piece = 1n << 18n;
  while (piece < (1n << 26n) && sz > 2000n * piece) piece *= 2n;
  while (piece < (1n << 28n) && sz > 57000n * piece) piece *= 2n;
  return Number(piece);
}

function bencode(v) {
  if (typeof v === "number" || typeof v === "bigint") return Buffer.from(`i${v}e`, "ascii");
  if (Buffer.isBuffer(v)) return Buffer.concat([Buffer.from(`${v.length}:`, "ascii"), v]);
  if (typeof v === "string") {
    const raw = Buffer.from(v, "utf8");
    return Buffer.concat([Buffer.from(`${raw.length}:`, "ascii"), raw]);
  }
  if (Array.isArray(v)) return Buffer.concat([Buffer.from("l"), ...v.map(bencode), Buffer.from("e")]);
  if (typeof v === "object") {
    const entries = Object.entries(v).sort((a, b) => Buffer.compare(Buffer.from(a[0], "utf8"), Buffer.from(b[0], "utf8")));
    const parts = [Buffer.from("d")];
    for (const [k, val] of entries) parts.push(bencode(k), bencode(val));
    parts.push(Buffer.from("e"));
    return Buffer.concat(parts);
  }
  throw new Error("bencode type");
}

function base32LowerNoPad(buf) {
  const alphabet = "abcdefghijklmnopqrstuvwxyz234567";
  let bits = 0, value = 0, out = "";
  for (const byte of buf) {
    value = (value << 8) | byte;
    bits += 8;
    while (bits >= 5) {
      out += alphabet[(value >>> (bits - 5)) & 31];
      bits -= 5;
    }
  }
  if (bits > 0) out += alphabet[(value << (5 - bits)) & 31];
  return out;
}

function superRootSHA256(objsMap) {
  const ids = Object.keys(objsMap).sort();
  let cur = ids.map((oid) =>
    sha256(Buffer.concat([CHK_LEAF, Buffer.from(oid, "utf8"), Buffer.from([0]), sha256(canonicalizeJCS(JSON.stringify(objsMap[oid])))]))
  );
  while (cur.length > 1) {
    const next = [];
    for (let i = 0; i < cur.length; i += 2) {
      next.push(i + 1 < cur.length ? sha256(Buffer.concat([CHK_NODE, cur[i], cur[i + 1]])) : cur[i]);
    }
    cur = next;
  }
  return cur[0];
}

function decodeOpReturnV06(b) {
  if (b.length < 56 || !b.subarray(0, 4).equals(Buffer.from("OAP\x06", "binary")) || (b[23] & 0xf0) !== 0) return "reject";
  if ((b[4] === 1 || b[4] === 2) && (b[23] & 2) !== 0 && b.length === 80 && b.subarray(56, 60).equals(Buffer.from("BTIH"))) {
    return b.subarray(60).toString("hex");
  }
  if ((b[4] === 3 || b[4] === 4) && (b[23] & 2) === 0 && b.length === 56) return "no_locator";
  return "reject";
}

function selectWinningBatonReset(candidates, minConfirmations = 6) {
  const eligible = candidates.filter(
    (c) => c.authority_valid && c.commitment_valid && c.confirmations >= minConfirmations
  );
  if (eligible.length === 0) return null;
  eligible.sort((a, b) => {
    const tierA = a.cold_recovery ? 0 : 1;
    const tierB = b.cold_recovery ? 0 : 1;
    if (tierA !== tierB) return tierA - tierB;
    if (a.block_height !== b.block_height) return a.block_height - b.block_height;
    if (a.tx_index !== b.tx_index) return a.tx_index - b.tx_index;
    return a.txid.localeCompare(b.txid);
  });
  return eligible[0].txid;
}

const here = path.dirname(fileURLToPath(import.meta.url));
const specRoot = path.resolve(here, "..", "..");

// 1. Suite 01-jcs-cbor
const s01 = JSON.parse(fs.readFileSync(path.join(specRoot, "vectors/v0.5/01-jcs-cbor/vectors.json"), "utf8"));
for (const p of s01.positive) {
  const gotJCS = canonicalizeJCS(p.input_json);
  assert.equal(gotJCS.toString("utf8"), p.expected_jcs, p.name);
  if (p.signing_record_type) {
    assert.equal(signingInputJCS(p.signing_record_type, p.input_json).toString("hex"), p.expected_signing_hex, p.name);
  }
  if (p.expected_det_cbor_hex) {
    const cb = cborDetEncode(parseStrictJSON(p.input_json));
    assert.equal(cb.toString("hex"), p.expected_det_cbor_hex, p.name);
    const roundtrip = cborDetDecodeToJCS(cb);
    assert.deepEqual(roundtrip, gotJCS, p.name);
  }
}
for (const n of s01.negative) {
  assert.throws(() => canonicalizeJCS(n.input_json), undefined, n.name);
}
for (const cn of s01.cbor_negative) {
  assert.throws(() => cborDetDecodeToJCS(Buffer.from(cn.cbor_hex, "hex")), undefined, cn.name);
}

// 2. Suite 02-packing-v1.1
const s02 = JSON.parse(fs.readFileSync(path.join(specRoot, "vectors/v0.5/02-packing-v1.1/vectors.json"), "utf8"));
for (const v of s02.vectors) {
  const b3 = buildFileTreeID("blake3", v.entries);
  assert.deepEqual(b3.sortedPaths, v.sorted_paths, v.name);
  assert.equal(b3.id, v.expected_oap_blake3_id, v.name);
  if (v.expected_oap_sha256_id) {
    assert.equal(buildFileTreeID("sha256", v.entries).id, v.expected_oap_sha256_id, v.name);
  }
}
for (const badPath of s02.negative_paths) {
  assert.throws(() => validateRelativePath(badPath), undefined, `path ${badPath}`);
}

// 3. Suite 03-crypto-keysets
const s03 = JSON.parse(fs.readFileSync(path.join(specRoot, "vectors/v0.5/03-crypto-keysets/vectors.json"), "utf8"));
validateGenesisKeysetRules(s03.signed_genesis_keyset_jcs);
const recPre = Buffer.concat([REC_KEY_PREFIX, Buffer.from(s03.cold_recovery_verification.revealed_pubkey_hex, "hex")]);
assert.equal(blake3(recPre).toString("hex"), s03.cold_recovery_verification.expected_blake3_hex);
assert.equal(sha3_256(recPre).toString("hex"), s03.cold_recovery_verification.expected_sha3_256_hex);
for (const nc of s03.negative_cases) {
  assert.throws(() => {
    if (nc.kind === "genesis") validateGenesisKeysetRules(nc.raw_keyset_jcs);
    else validateRotationRules(s03.signed_genesis_keyset_jcs, nc.raw_keyset_jcs);
  }, undefined, nc.name);
}

// 4. Suite v0.6 vectors (parse raw JSON using regex/BigInt check for >2^53 piece_lengths!)
const v06Raw = fs.readFileSync(path.join(here, "vectors.json"), "utf8");
const vectors = JSON.parse(v06Raw);
// Extract exact BigInt size_bytes from raw JSON text so 15300820992001 is never rounded by JS JSON.parse
const pieceMatches = [...v06Raw.matchAll(/"size_bytes"\s*:\s*(\d+)\s*,\s*"piece_bytes"\s*:\s*(\d+)/g)];
assert.equal(pieceMatches.length, vectors.piece_lengths.length);
for (const m of pieceMatches) {
  assert.equal(pieceLength(BigInt(m[1])), Number(m[2]), `pieceLength(${m[1]})`);
}

for (const c of vectors.mirrors) {
  const data = Buffer.from(c.bytes_hex, "hex");
  const digest = sha256(data);
  if (c.transport === "ipfs") {
    const cid = "b" + base32LowerNoPad(Buffer.concat([Buffer.from([0x01, 0x55, 0x12, 0x20]), digest]));
    assert.equal(cid, c.cid);
  }
  assert.equal(`oap:blob:sha256:${digest.toString("hex")}` === vectors.target, c.match);
}

const pack = vectors.checkpoint_pack;
const cborBytes = Buffer.from(pack.cbor_hex, "hex");
assert.equal(cborBytes.length, 79);
assert.deepEqual(cborDetEncode(parseStrictJSON(cborDetDecodeToJCS(cborBytes).toString("utf8"))), cborBytes);
const piecesRoot = sha256(cborBytes);
assert.equal(piecesRoot.toString("hex"), pack.btmh_pieces_root);
const infoBytes = bencode({
  "file tree": { [pack.file_path]: { "": { length: cborBytes.length, "pieces root": piecesRoot } } },
  files: [{ length: cborBytes.length, path: [pack.file_path] }],
  "meta version": 2,
  name: pack.root_name,
  "piece length": pack.piece_length,
  pieces: sha1(cborBytes),
});
assert.equal(infoBytes.length, pack.info_byte_length);
assert.equal(sha1(infoBytes).toString("hex"), pack.expected_btih);
assert.equal(sha256(infoBytes).toString("hex"), pack.expected_btmh);
assert.equal(decodeOpReturnV06(Buffer.from(pack.envelope_hex, "hex")), pack.expected_btih);

const ns8 = Buffer.from(vectors.commitment_chain.namespace_hex, "hex");
const activeState = Object.create(null);
let prevD = Buffer.alloc(32);
let prevTx = Buffer.alloc(32);
for (const step of vectors.commitment_chain.steps) {
  let rN, bN;
  if (step.mode === "full" || step.mode === "incremental" || step.mode === "batch") {
    for (const r of step.records) activeState[r.manifest_id] = r;
    rN = superRootSHA256(activeState);
    bN = sha256(cborDetEncode({ mode: step.mode, oap_version: "0.5", records: step.records, sequence: step.sequence }));
  } else {
    rN = superRootSHA256(activeState);
    bN = sha256(Buffer.concat([KEYSET_PREFIX, canonicalizeJCS(JSON.stringify(step.keyset))]));
  }
  assert.equal(rN.toString("hex"), step.super_root);
  assert.equal(bN.toString("hex"), step.payload_digest);
  const seqBuf = Buffer.alloc(4);
  seqBuf.writeUInt32BE(step.sequence, 0);
  const dN = sha256(Buffer.concat([CHK_COMMIT, ns8, seqBuf, prevD, prevTx, rN, bN]));
  assert.equal(dN.toString("hex"), step.commitment);
  const env = Buffer.from(step.envelope_hex, "hex");
  assert.equal(env[4], step.mode_code);
  assert.equal(env.readUInt32BE(18), step.item_count);
  if (step.mode === "key_lifecycle") {
    assert.equal(step.item_count, Math.min(step.keyset.sequence, 0xffffffff));
  }
  assert.deepEqual(env.subarray(24, 56), dN);
  assert.notEqual(decodeOpReturnV06(env), "reject");
  prevD = dN;
  prevTx = Buffer.from(step.txid, "hex");
}

for (const c of vectors.envelopes) {
  assert.equal(decodeOpReturnV06(Buffer.from(c.hex, "hex")), c.expected, c.name);
}

for (const tb of vectors.baton_reset_tiebreak) {
  assert.equal(selectWinningBatonReset(tb.candidates, tb.min_confirmations), tb.expected_winner_txid, tb.name);
}

function coldRevealWins(cand, inc) {
  if (cand.finalized_checkpoint_seq !== inc.finalized_checkpoint_seq) {
    if (cand.finalized_checkpoint_seq > 0 && inc.finalized_checkpoint_seq === 0) return true;
    if (cand.finalized_checkpoint_seq === 0 && inc.finalized_checkpoint_seq > 0) return false;
    return cand.finalized_checkpoint_seq < inc.finalized_checkpoint_seq;
  }
  return cand.replacement_keyset_digest < inc.replacement_keyset_digest;
}

function resolveColdRecoveryPrecedence(rotations) {
  const active = new Map([[0, { id: "genesis" }]]);
  const coldAt = new Set();
  let equivocated = false;
  let pending = [...rotations];
  while (pending.length > 0) {
    let progressed = false;
    const nextPending = [];
    for (const r of pending) {
      assert.equal(r.new_sequence, r.base_sequence + 1);
      const parent = active.get(r.base_sequence);
      if (!parent) {
        nextPending.push(r);
        continue;
      }
      if (parent.id !== r.parent_id) continue;
      if (!r.is_cold_reveal) {
        if (!coldAt.has(r.new_sequence) && !active.has(r.new_sequence)) {
          active.set(r.new_sequence, r);
          progressed = true;
        }
        continue;
      }
      if (coldAt.has(r.new_sequence)) {
        const inc = active.get(r.new_sequence);
        if (inc.id !== r.id) {
          equivocated = true;
          if (coldRevealWins(r, inc)) {
            for (const k of [...active.keys()]) {
              if (k > r.new_sequence) {
                active.delete(k);
                coldAt.delete(k);
              }
            }
            active.set(r.new_sequence, r);
            progressed = true;
          }
        }
      } else {
        for (const k of [...active.keys()]) {
          if (k >= r.new_sequence) {
            active.delete(k);
            coldAt.delete(k);
          }
        }
        active.set(r.new_sequence, r);
        coldAt.add(r.new_sequence);
        progressed = true;
      }
    }
    pending = nextPending;
    if (!progressed) break;
  }
  const chain = [...active.keys()].sort((a, b) => a - b).map((s) => active.get(s).id);
  return { chain, equivocated };
}

for (const cr of vectors.cold_recovery_precedence) {
  for (const order of [cr.rotations, [...cr.rotations].reverse()]) {
    const res = resolveColdRecoveryPrecedence(order);
    assert.deepEqual(res.chain, cr.expected_active_chain, cr.name);
    assert.equal(res.equivocated, cr.expected_equivocation, cr.name);
  }
}

console.log("PASS (Node.js): JCS/Det-CBOR parity, negative vectors, FileTree v1.1, keyset rules, checkpoint BTIH, 4-mode commitments, baton_reset & cold_recovery precedence");
