"""Offline conformance verifier for OAP v0.5 core & v0.6 profile vectors (Python 3, zero external deps)."""
import base64
import hashlib
import json
import struct
from pathlib import Path

if not __debug__:
    raise SystemExit("Run without -O so conformance assertions are enabled")

MIN_SAFE_INT = -9007199254740991
MAX_SAFE_INT = 9007199254740991

CHK_LEAF = b"OAP-CHK-LEAF-v0.5\x00"
CHK_NODE = b"OAP-CHK-NODE-v0.5\x00"
CHK_COMMIT = b"OAP-CHK-COMMIT-v0.5\x00"
KEYSET_PREFIX = b"OAP-KEYSET-v0.5\x00"
KEYSET_ID_PREFIX = b"OAP-KEYSET-ID-v0.5\x00"
REC_KEY_PREFIX = b"OAP-REC-KEY-v0.5\x00"
TREE_LEAF_PREFIX = b"OAP-TREE-LEAF-v0.5\x00"
TREE_NODE_PREFIX = b"OAP-TREE-NODE-v0.5\x00"

ALLOWED_SIG_ALGS = {"ed25519", "ml-dsa-65", "slh-dsa-sha2-128s", "secp256k1-schnorr"}
PQ_POLICIES = {"hybrid_required", "pq_only"}

# --- Pure-Python BLAKE3 (256-bit default output) ---
_B3_IV = [
    0x6A09E667, 0xBB67AE85, 0x3C6EF372, 0xA54FF53A,
    0x510E527F, 0x9B05688C, 0x1F83D9AB, 0x5BE0CD19,
]
_B3_PERM = [2, 6, 3, 10, 7, 0, 4, 13, 1, 11, 12, 5, 9, 14, 15, 8]
_CHUNK_START, _CHUNK_END, _PARENT, _ROOT = 1, 2, 4, 8


def _rotr32(x, n):
    return ((x >> n) | ((x << (32 - n)) & 0xFFFFFFFF)) & 0xFFFFFFFF


def _b3_g(s, a, b, c, d, mx, my):
    s[a] = (s[a] + s[b] + mx) & 0xFFFFFFFF
    s[d] = _rotr32(s[d] ^ s[a], 16)
    s[c] = (s[c] + s[d]) & 0xFFFFFFFF
    s[b] = _rotr32(s[b] ^ s[c], 12)
    s[a] = (s[a] + s[b] + my) & 0xFFFFFFFF
    s[d] = _rotr32(s[d] ^ s[a], 8)
    s[c] = (s[c] + s[d]) & 0xFFFFFFFF
    s[b] = _rotr32(s[b] ^ s[c], 7)


def _b3_compress(cv, words, counter, block_len, flags):
    s = [
        cv[0], cv[1], cv[2], cv[3], cv[4], cv[5], cv[6], cv[7],
        _B3_IV[0], _B3_IV[1], _B3_IV[2], _B3_IV[3],
        counter & 0xFFFFFFFF, (counter >> 32) & 0xFFFFFFFF, block_len, flags,
    ]
    m = list(words)
    for r in range(7):
        _b3_g(s, 0, 4, 8, 12, m[0], m[1])
        _b3_g(s, 1, 5, 9, 13, m[2], m[3])
        _b3_g(s, 2, 6, 10, 14, m[4], m[5])
        _b3_g(s, 3, 7, 11, 15, m[6], m[7])
        _b3_g(s, 0, 5, 10, 15, m[8], m[9])
        _b3_g(s, 1, 6, 11, 12, m[10], m[11])
        _b3_g(s, 2, 7, 8, 13, m[12], m[13])
        _b3_g(s, 3, 4, 9, 14, m[14], m[15])
        if r < 6:
            m = [m[i] for i in _B3_PERM]
    for i in range(8):
        s[i] ^= s[i + 8]
        s[i + 8] ^= cv[i]
    return s


def _b3_chunk(chunk_bytes, counter):
    cv = list(_B3_IV)
    total = len(chunk_bytes)
    if total == 0:
        return cv, [0] * 16, counter, 0, _CHUNK_START | _CHUNK_END
    blocks = (total + 63) // 64
    for idx in range(blocks):
        blk = chunk_bytes[idx * 64:(idx + 1) * 64]
        blen = len(blk)
        words = list(struct.unpack("<16I", blk + b"\x00" * (64 - blen)))
        flags = (_CHUNK_START if idx == 0 else 0) | (_CHUNK_END if idx == blocks - 1 else 0)
        if idx == blocks - 1:
            return cv, words, counter, blen, flags
        cv = _b3_compress(cv, words, counter, blen, flags)[:8]


def blake3(data: bytes) -> bytes:
    if len(data) <= 1024:
        cv, words, counter, blen, flags = _b3_chunk(data, 0)
        return struct.pack("<8I", *_b3_compress(cv, words, counter, blen, flags | _ROOT)[:8])
    stack = []
    chunks = [data[i:i + 1024] for i in range(0, len(data), 1024)]
    for idx, ch in enumerate(chunks):
        cv, words, counter, blen, flags = _b3_chunk(ch, idx)
        new_cv = _b3_compress(cv, words, counter, blen, flags)[:8]
        total_chunks = idx + 1
        if idx < len(chunks) - 1:
            while (total_chunks & 1) == 0:
                left = stack.pop()
                new_cv = _b3_compress(_B3_IV, left + new_cv, 0, 64, _PARENT)[:8]
                total_chunks >>= 1
            stack.append(new_cv)
        else:
            cur = new_cv
            while len(stack) > 1:
                left = stack.pop()
                cur = _b3_compress(_B3_IV, left + cur, 0, 64, _PARENT)[:8]
            left = stack.pop()
            return struct.pack("<8I", *_b3_compress(_B3_IV, left + cur, 0, 64, _PARENT | _ROOT)[:8])


def sha256(b: bytes) -> bytes:
    return hashlib.sha256(b).digest()


def sha3_256(b: bytes) -> bytes:
    return hashlib.sha3_256(b).digest()


def hash_alg(alg: str, data: bytes) -> bytes:
    if alg == "blake3":
        return blake3(data)
    if alg == "sha256":
        return sha256(data)
    if alg == "sha3-256":
        return sha3_256(data)
    raise ValueError(f"unsupported hash alg {alg}")


# --- Strict Integer-Only RFC 8785 JCS Parser & Serializer ---
class StrictJSONError(ValueError):
    pass


class _JCSParser:
    def __init__(self, text: str):
        self.s = text
        self.n = len(text)
        self.pos = 0

    def skip_ws(self):
        while self.pos < self.n and self.s[self.pos] in " \t\n\r":
            self.pos += 1

    def parse(self):
        self.skip_ws()
        val = self.parse_value()
        self.skip_ws()
        if self.pos != self.n:
            raise StrictJSONError("trailing data")
        return val

    def parse_value(self):
        self.skip_ws()
        if self.pos >= self.n:
            raise StrictJSONError("unexpected EOF")
        ch = self.s[self.pos]
        if ch == "n" and self.s.startswith("null", self.pos):
            self.pos += 4
            return None
        if ch == "t" and self.s.startswith("true", self.pos):
            self.pos += 4
            return True
        if ch == "f" and self.s.startswith("false", self.pos):
            self.pos += 5
            return False
        if ch == '"':
            return self.parse_string()
        if ch == "[":
            return self.parse_array()
        if ch == "{":
            return self.parse_object()
        if ch == "-" or ("0" <= ch <= "9"):
            return self.parse_number()
        raise StrictJSONError(f"unexpected char {ch!r}")

    def read_hex4(self) -> int:
        if self.pos + 4 > self.n:
            raise StrictJSONError("truncated unicode escape")
        chunk = self.s[self.pos:self.pos + 4]
        if not all(c in "0123456789abcdefABCDEF" for c in chunk):
            raise StrictJSONError("invalid hex escape")
        self.pos += 4
        return int(chunk, 16)

    def parse_string(self) -> str:
        assert self.s[self.pos] == '"'
        self.pos += 1
        out = []
        while self.pos < self.n:
            ch = self.s[self.pos]
            if ch == '"':
                self.pos += 1
                return "".join(out)
            code = ord(ch)
            if code < 0x20:
                raise StrictJSONError("unescaped control char")
            if 0xD800 <= code <= 0xDFFF:
                raise StrictJSONError("lone surrogate")
            if ch != "\\":
                out.append(ch)
                self.pos += 1
                continue
            self.pos += 1
            if self.pos >= self.n:
                raise StrictJSONError("truncated escape")
            esc = self.s[self.pos]
            self.pos += 1
            if esc in ('"', "\\", "/"):
                out.append(esc)
            elif esc == "b":
                out.append("\b")
            elif esc == "f":
                out.append("\f")
            elif esc == "n":
                out.append("\n")
            elif esc == "r":
                out.append("\r")
            elif esc == "t":
                out.append("\t")
            elif esc == "u":
                u1 = self.read_hex4()
                if 0xD800 <= u1 <= 0xDBFF:
                    if not self.s.startswith("\\u", self.pos):
                        raise StrictJSONError("unpaired high surrogate")
                    self.pos += 2
                    u2 = self.read_hex4()
                    if not (0xDC00 <= u2 <= 0xDFFF):
                        raise StrictJSONError("invalid low surrogate")
                    cp = 0x10000 + ((u1 - 0xD800) << 10) + (u2 - 0xDC00)
                    out.append(chr(cp))
                elif 0xDC00 <= u1 <= 0xDFFF:
                    raise StrictJSONError("unpaired low surrogate")
                else:
                    out.append(chr(u1))
            else:
                raise StrictJSONError(f"invalid escape \\{esc}")
        raise StrictJSONError("unterminated string")

    def parse_number(self) -> int:
        start = self.pos
        if self.s[self.pos] == "-":
            self.pos += 1
            if self.pos >= self.n:
                raise StrictJSONError("truncated negative number")
        if not ("0" <= self.s[self.pos] <= "9"):
            raise StrictJSONError("invalid number")
        if self.s[self.pos] == "0":
            self.pos += 1
            if self.pos < self.n and ("0" <= self.s[self.pos] <= "9"):
                raise StrictJSONError("leading zero")
        else:
            while self.pos < self.n and ("0" <= self.s[self.pos] <= "9"):
                self.pos += 1
        if self.pos < self.n and self.s[self.pos] in ".eE":
            raise StrictJSONError("float forbidden")
        raw = self.s[start:self.pos]
        val = 0 if raw == "-0" else int(raw, 10)
        if val < MIN_SAFE_INT or val > MAX_SAFE_INT:
            raise StrictJSONError(f"integer exceeds IEEE-754 safe bounds: {val}")
        return val

    def parse_array(self) -> list:
        self.pos += 1
        self.skip_ws()
        if self.pos < self.n and self.s[self.pos] == "]":
            self.pos += 1
            return []
        items = []
        while True:
            items.append(self.parse_value())
            self.skip_ws()
            if self.pos >= self.n:
                raise StrictJSONError("unterminated array")
            if self.s[self.pos] == ",":
                self.pos += 1
            elif self.s[self.pos] == "]":
                self.pos += 1
                return items
            else:
                raise StrictJSONError("expected ',' or ']'")

    def parse_object(self) -> dict:
        self.pos += 1
        self.skip_ws()
        if self.pos < self.n and self.s[self.pos] == "}":
            self.pos += 1
            return {}
        obj = {}
        while True:
            self.skip_ws()
            if self.pos >= self.n or self.s[self.pos] != '"':
                raise StrictJSONError("expected string key")
            key = self.parse_string()
            if key in obj:
                raise StrictJSONError(f"duplicate key {key!r}")
            self.skip_ws()
            if self.pos >= self.n or self.s[self.pos] != ":":
                raise StrictJSONError("expected ':'")
            self.pos += 1
            obj[key] = self.parse_value()
            self.skip_ws()
            if self.pos >= self.n:
                raise StrictJSONError("unterminated object")
            if self.s[self.pos] == ",":
                self.pos += 1
            elif self.s[self.pos] == "}":
                self.pos += 1
                return obj
            else:
                raise StrictJSONError("expected ',' or '}'")


def _utf16_units(s: str) -> tuple:
    raw = s.encode("utf-16-be")
    return struct.unpack(f">{len(raw) // 2}H", raw)


def _format_jcs_string(s: str) -> str:
    out = ['"']
    for ch in s:
        code = ord(ch)
        if 0xD800 <= code <= 0xDFFF:
            raise StrictJSONError("lone surrogate")
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif ch == "\b":
            out.append("\\b")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\f":
            out.append("\\f")
        elif ch == "\r":
            out.append("\\r")
        elif code < 0x20:
            out.append(f"\\u{code:04x}")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def serialize_jcs(v) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        if v < MIN_SAFE_INT or v > MAX_SAFE_INT:
            raise StrictJSONError("integer overflow")
        return str(v)
    if isinstance(v, float):
        raise StrictJSONError("float forbidden")
    if isinstance(v, str):
        return _format_jcs_string(v)
    if isinstance(v, list):
        return "[" + ",".join(serialize_jcs(x) for x in v) + "]"
    if isinstance(v, dict):
        keys = sorted(v.keys(), key=_utf16_units)
        return "{" + ",".join(f"{_format_jcs_string(k)}:{serialize_jcs(v[k])}" for k in keys) + "}"
    raise TypeError(type(v))


def canonicalize_jcs(raw_json: str) -> bytes:
    parsed = _JCSParser(raw_json).parse()
    return serialize_jcs(parsed).encode("utf-8")


def signing_input_jcs(record_type: str, raw_json: str) -> bytes:
    parsed = _JCSParser(raw_json).parse()
    if not isinstance(parsed, dict):
        raise StrictJSONError("expected top-level object")
    stripped = {k: v for k, v in parsed.items() if k not in ("signatures", "batch_proof")}
    prefix = f"OAP-{record_type.upper()}-v0.5\x00".encode("utf-8")
    return prefix + serialize_jcs(stripped).encode("utf-8")


# --- RFC 8949 Section 4.2 Core Deterministic CBOR Encoder & Strict Decoder ---
def _cbor_hdr(major: int, arg: int) -> bytes:
    hi = major << 5
    if arg < 24:
        return bytes([hi | arg])
    if arg <= 0xFF:
        return bytes([hi | 24, arg])
    if arg <= 0xFFFF:
        return bytes([hi | 25]) + struct.pack(">H", arg)
    if arg <= 0xFFFFFFFF:
        return bytes([hi | 26]) + struct.pack(">I", arg)
    return bytes([hi | 27]) + struct.pack(">Q", arg)


def cbor_det_encode(v) -> bytes:
    if v is None:
        return b"\xf6"
    if isinstance(v, bool):
        return b"\xf5" if v else b"\xf4"
    if isinstance(v, int):
        if v < MIN_SAFE_INT or v > MAX_SAFE_INT:
            raise StrictJSONError("CBOR integer exceeds safe bounds")
        if v >= 0:
            return _cbor_hdr(0, v)
        return _cbor_hdr(1, -1 - v)
    if isinstance(v, str):
        raw = v.encode("utf-8")
        return _cbor_hdr(3, len(raw)) + raw
    if isinstance(v, list):
        return _cbor_hdr(4, len(v)) + b"".join(cbor_det_encode(x) for x in v)
    if isinstance(v, dict):
        pairs = []
        for k, val in v.items():
            if not isinstance(k, str):
                raise StrictJSONError("CBOR map key must be string")
            pairs.append((cbor_det_encode(k), cbor_det_encode(val)))
        pairs.sort(key=lambda p: p[0])
        return _cbor_hdr(5, len(pairs)) + b"".join(ek + ev for ek, ev in pairs)
    raise StrictJSONError(f"unsupported CBOR type {type(v)}")


class _CBORDecoder:
    def __init__(self, data: bytes):
        self.b = data
        self.n = len(data)
        self.pos = 0

    def read_arg(self, ai: int) -> int:
        if ai < 24:
            return ai
        if ai == 24:
            if self.pos + 1 > self.n:
                raise StrictJSONError("truncated CBOR arg1")
            val = self.b[self.pos]
            self.pos += 1
            if val < 24:
                raise StrictJSONError("non-shortest 1-byte CBOR argument")
            return val
        if ai == 25:
            if self.pos + 2 > self.n:
                raise StrictJSONError("truncated CBOR arg2")
            val = struct.unpack(">H", self.b[self.pos:self.pos + 2])[0]
            self.pos += 2
            if val <= 0xFF:
                raise StrictJSONError("non-shortest 2-byte CBOR argument")
            return val
        if ai == 26:
            if self.pos + 4 > self.n:
                raise StrictJSONError("truncated CBOR arg4")
            val = struct.unpack(">I", self.b[self.pos:self.pos + 4])[0]
            self.pos += 4
            if val <= 0xFFFF:
                raise StrictJSONError("non-shortest 4-byte CBOR argument")
            return val
        if ai == 27:
            if self.pos + 8 > self.n:
                raise StrictJSONError("truncated CBOR arg8")
            val = struct.unpack(">Q", self.b[self.pos:self.pos + 8])[0]
            self.pos += 8
            if val <= 0xFFFFFFFF:
                raise StrictJSONError("non-shortest 8-byte CBOR argument")
            return val
        raise StrictJSONError(f"forbidden or indefinite CBOR additional info {ai}")

    def decode_item(self):
        if self.pos >= self.n:
            raise StrictJSONError("unexpected CBOR EOF")
        ib = self.b[self.pos]
        self.pos += 1
        major = ib >> 5
        ai = ib & 0x1F
        if major == 0:
            val = self.read_arg(ai)
            if val > MAX_SAFE_INT:
                raise StrictJSONError("CBOR uint exceeds 2^53-1")
            return val
        if major == 1:
            arg = self.read_arg(ai)
            val = -1 - arg
            if val < MIN_SAFE_INT:
                raise StrictJSONError("CBOR nint below -(2^53-1)")
            return val
        if major == 2:
            raise StrictJSONError("CBOR byte strings (bstr) forbidden in OAP core data model")
        if major == 3:
            ln = self.read_arg(ai)
            if self.pos + ln > self.n:
                raise StrictJSONError("truncated CBOR tstr")
            raw = self.b[self.pos:self.pos + ln]
            self.pos += ln
            try:
                return raw.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise StrictJSONError("invalid UTF-8 in CBOR tstr") from exc
        if major == 4:
            cnt = self.read_arg(ai)
            return [self.decode_item() for _ in range(cnt)]
        if major == 5:
            cnt = self.read_arg(ai)
            out = {}
            prev_key_bytes = None
            for _ in range(cnt):
                k_start = self.pos
                if k_start >= self.n or (self.b[k_start] >> 5) != 3:
                    raise StrictJSONError("CBOR map key must be tstr")
                k = self.decode_item()
                k_bytes = self.b[k_start:self.pos]
                if prev_key_bytes is not None:
                    if k_bytes == prev_key_bytes:
                        raise StrictJSONError("duplicate CBOR map key")
                    if k_bytes < prev_key_bytes:
                        raise StrictJSONError("unsorted CBOR map keys")
                prev_key_bytes = k_bytes
                out[k] = self.decode_item()
            return out
        if major == 6:
            raise StrictJSONError("CBOR semantic tags forbidden in OAP core data model")
        if major == 7:
            if ai == 20:
                return False
            if ai == 21:
                return True
            if ai == 22:
                return None
            raise StrictJSONError(f"CBOR float or simple value {ai} forbidden")
        raise StrictJSONError("unreachable CBOR major")


def cbor_det_decode_to_jcs(cbor_bytes: bytes) -> bytes:
    dec = _CBORDecoder(cbor_bytes)
    val = dec.decode_item()
    if dec.pos != dec.n:
        raise StrictJSONError("trailing CBOR bytes")
    return serialize_jcs(val).encode("utf-8")


# --- FileTree Path Validation, Component-Wise Sorting & Merkle Tree ---
def validate_relative_path(p: str):
    if not p or "\x00" in p or "\\" in p or p.startswith("/") or p.endswith("/"):
        raise ValueError(f"invalid path {p!r}")
    for seg in p.split("/"):
        if seg in ("", ".", ".."):
            raise ValueError(f"forbidden path segment {seg!r} in {p!r}")


def compare_paths_key(p: str):
    return [seg.encode("utf-8") for seg in p.split("/")]


def build_file_tree_id(alg: str, entries: list) -> tuple:
    if not entries:
        raise ValueError("empty tree")
    norm = []
    for e in entries:
        validate_relative_path(e["path"])
        norm.append(e)
    norm.sort(key=lambda e: compare_paths_key(e["path"]))
    sorted_paths = [e["path"] for e in norm]
    leaves = []
    for i, e in enumerate(norm):
        if i > 0 and e["path"] == norm[i - 1]["path"]:
            raise ValueError("duplicate path")
        if alg == "sha256" and "sha256" in e and not e["hash"].startswith("sha256:"):
            fhash = bytes.fromhex(e["sha256"])
        else:
            tag, hhex = e["hash"].split(":", 1)
            assert tag == alg
            fhash = bytes.fromhex(hhex)
        pre = TREE_LEAF_PREFIX + e["path"].encode("utf-8") + b"\x00" + str(e["size"]).encode("ascii") + b"\x00" + fhash
        leaves.append(hash_alg(alg, pre))
    cur = leaves
    while len(cur) > 1:
        cur = [
            hash_alg(alg, TREE_NODE_PREFIX + cur[i] + cur[i + 1]) if i + 1 < len(cur) else cur[i]
            for i in range(0, len(cur), 2)
        ]
    return f"oap:tree:{alg}:{cur[0].hex()}", sorted_paths


# --- Keyset Policy & Algorithm Validation ---
def validate_genesis_keyset_rules(raw_jcs: str):
    ks = _JCSParser(raw_jcs).parse()
    for k in ks.get("keys", []):
        if k.get("alg") not in ALLOWED_SIG_ALGS:
            raise ValueError(f"forbidden key alg {k.get('alg')}")
    for s in ks.get("signatures", []):
        if s.get("alg") not in ALLOWED_SIG_ALGS:
            raise ValueError(f"forbidden signature alg {s.get('alg')}")
    unsigned = {k: v for k, v in ks.items() if k not in ("publisher_id", "signatures")}
    want_pub = "oap-pub:blake3:" + blake3(KEYSET_ID_PREFIX + serialize_jcs(unsigned).encode("utf-8")).hex()
    if ks.get("publisher_id") != want_pub:
        raise ValueError("publisher_id mismatch")
    return ks


def validate_rotation_rules(prev_jcs: str, next_jcs: str):
    prev = _JCSParser(prev_jcs).parse()
    nxt = _JCSParser(next_jcs).parse()
    for k in nxt.get("keys", []):
        if k.get("alg") not in ALLOWED_SIG_ALGS:
            raise ValueError(f"forbidden key alg {k.get('alg')}")
    if nxt.get("publisher_id") != prev.get("publisher_id") or nxt.get("sequence") != prev.get("sequence") + 1:
        raise ValueError("rotation sequence or publisher mismatch")
    want_prev = "blake3:" + blake3(KEYSET_PREFIX + canonicalize_jcs(prev_jcs)).hex()
    if nxt.get("prev_keyset_digest") != want_prev:
        raise ValueError("prev_keyset_digest mismatch")
    if prev.get("policy") in PQ_POLICIES and nxt.get("policy") not in PQ_POLICIES:
        raise ValueError(f"policy downgrade forbidden: {prev.get('policy')} -> {nxt.get('policy')}")


# --- BitTorrent Piece Length, Bencode, Bitcoin Anchor & Baton Reset Tie-Break ---
def piece_length(size: int) -> int:
    piece = 1 << 18
    while piece < 1 << 26 and size > 2000 * piece:
        piece *= 2
    while piece < 1 << 28 and size > 57000 * piece:
        piece *= 2
    return piece


def bencode(v) -> bytes:
    if isinstance(v, int):
        return f"i{v}e".encode()
    if isinstance(v, bytes):
        return f"{len(v)}:".encode() + v
    if isinstance(v, str):
        raw = v.encode()
        return f"{len(raw)}:".encode() + raw
    if isinstance(v, list):
        return b"l" + b"".join(bencode(x) for x in v) + b"e"
    if isinstance(v, dict):
        items = sorted(v.items(), key=lambda kv: kv[0].encode())
        return b"d" + b"".join(bencode(k) + bencode(val) for k, val in items) + b"e"
    raise TypeError(type(v))


def super_root_sha256(objs: dict) -> bytes:
    cur = [sha256(CHK_LEAF + oid.encode() + b"\x00" + sha256(canonicalize_jcs(json.dumps(objs[oid])))) for oid in sorted(objs)]
    while len(cur) > 1:
        cur = [
            sha256(CHK_NODE + cur[i] + cur[i + 1]) if i + 1 < len(cur) else cur[i]
            for i in range(0, len(cur), 2)
        ]
    return cur[0]


def decode_opreturn_v06(b: bytes) -> str:
    if b[:4] != b"OAP\x06" or len(b) < 56 or b[23] & 0xF0:
        return "reject"
    if b[4] in (1, 2) and b[23] & 2 and len(b) == 80 and b[56:60] == b"BTIH":
        return b[60:].hex()
    if b[4] in (3, 4) and not (b[23] & 2) and len(b) == 56:
        return "no_locator"
    return "reject"


def verify_baton_v05(payload: bytes, prev_tip, vin0_txid, vin0_vout) -> str:
    assert payload[:4] == b"OAP\x05" and len(payload) >= 56
    seq = struct.unpack(">I", payload[14:18])[0]
    flags = payload[23]
    baton_reset = bool(flags & 0x08)
    if prev_tip is None:
        return "genesis_baton" if seq == 0 and not baton_reset else "unverified_spoof"
    if seq != prev_tip["sequence"] + 1:
        return "unverified_spoof"
    if vin0_txid == prev_tip["txid"] and vin0_vout == 1:
        return "baton_verified"
    if baton_reset:
        return "baton_reset_claim"
    return "unverified_spoof"


def select_winning_baton_reset(candidates: list, min_confirmations: int = 6):
    eligible = [
        c for c in candidates
        if c["authority_valid"] and c["commitment_valid"] and c["confirmations"] >= min_confirmations
    ]
    if not eligible:
        return None
    eligible.sort(key=lambda c: (0 if c["cold_recovery"] else 1, c["block_height"], c["tx_index"], c["txid"]))
    return eligible[0]["txid"]


def main():
    here = Path(__file__).resolve().parent
    spec_root = here.parent.parent

    # 1. Suite 01-jcs-cbor (RFC 8785 JCS + RFC 8949 Core Deterministic CBOR + negative vectors)
    s01 = json.loads((spec_root / "vectors/v0.5/01-jcs-cbor/vectors.json").read_text())
    for p in s01["positive"]:
        got_jcs = canonicalize_jcs(p["input_json"])
        assert got_jcs.decode("utf-8") == p["expected_jcs"], p["name"]
        if "signing_record_type" in p:
            got_sig = signing_input_jcs(p["signing_record_type"], p["input_json"])
            assert got_sig.hex() == p["expected_signing_hex"], p["name"]
        if "expected_det_cbor_hex" in p:
            parsed = _JCSParser(p["input_json"]).parse()
            cb = cbor_det_encode(parsed)
            assert cb.hex() == p["expected_det_cbor_hex"], (p["name"], cb.hex())
            roundtrip = cbor_det_decode_to_jcs(cb)
            assert roundtrip == got_jcs, p["name"]
    for n in s01["negative"]:
        try:
            canonicalize_jcs(n["input_json"])
        except StrictJSONError:
            pass
        else:
            raise AssertionError(f"expected JCS rejection for {n['name']}")
    for cn in s01["cbor_negative"]:
        try:
            cbor_det_decode_to_jcs(bytes.fromhex(cn["cbor_hex"]))
        except StrictJSONError:
            pass
        else:
            raise AssertionError(f"expected CBOR rejection for {cn['name']}")

    # 2. Suite 02-packing-v1.1 (FileTree Merkle IDs, component sort & unsafe path rejections)
    s02 = json.loads((spec_root / "vectors/v0.5/02-packing-v1.1/vectors.json").read_text())
    for v in s02["vectors"]:
        b3_id, sorted_paths = build_file_tree_id("blake3", v["entries"])
        assert sorted_paths == v["sorted_paths"], v["name"]
        assert b3_id == v["expected_oap_blake3_id"], v["name"]
        if "expected_oap_sha256_id" in v:
            sha_id, _ = build_file_tree_id("sha256", v["entries"])
            assert sha_id == v["expected_oap_sha256_id"], v["name"]
    for bad_path in s02["negative_paths"]:
        try:
            validate_relative_path(bad_path)
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected path rejection for {bad_path!r}")

    # 3. Suite 03-crypto-keysets (Genesis BLAKE3 ID, cold SLH-DSA commitments & negative cases)
    s03 = json.loads((spec_root / "vectors/v0.5/03-crypto-keysets/vectors.json").read_text())
    validate_genesis_keyset_rules(s03["signed_genesis_keyset_jcs"])
    rec = s03["cold_recovery_verification"]
    rec_pre = REC_KEY_PREFIX + bytes.fromhex(rec["revealed_pubkey_hex"])
    assert blake3(rec_pre).hex() == rec["expected_blake3_hex"]
    assert sha3_256(rec_pre).hex() == rec["expected_sha3_256_hex"]
    for nc in s03["negative_cases"]:
        try:
            if nc["kind"] == "genesis":
                validate_genesis_keyset_rules(nc["raw_keyset_jcs"])
            else:
                validate_rotation_rules(s03["signed_genesis_keyset_jcs"], nc["raw_keyset_jcs"])
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected keyset rejection for {nc['name']}")

    # 4. Suite 04-bitcoin-opreturn-baton
    s04 = json.loads((spec_root / "vectors/v0.5/04-bitcoin-opreturn-baton/vectors.json").read_text())
    for tc in s04["cases"]:
        payload = bytes.fromhex(tc["payload_hex"])
        assert len(payload) == tc["payload_byte_length"]
        assert payload[24:56].hex() == tc["expected_commitment"]
        st = verify_baton_v05(payload, tc["prev_tip"], tc["vin0_prev_txid"], tc["vin0_prev_vout"])
        assert st == tc["expected_baton_status"], tc["name"]

    # 5. Suite v0.6 vectors (piece lengths, mirrors, checkpoint BTIH, 4-mode commitments, envelopes, baton_reset tie-break)
    vectors = json.loads((here / "vectors.json").read_text())
    for case in vectors["piece_lengths"]:
        assert piece_length(case["size_bytes"]) == case["piece_bytes"], case

    for case in vectors["mirrors"]:
        data = bytes.fromhex(case["bytes_hex"])
        digest = sha256(data)
        if case["transport"] == "ipfs":
            raw = b"\x01\x55\x12\x20" + digest
            cid = "b" + base64.b32encode(raw).decode().rstrip("=").lower()
            assert cid == case["cid"]
        assert ("oap:blob:sha256:" + digest.hex() == vectors["target"]) == case["match"]

    pack = vectors["checkpoint_pack"]
    cbor_bytes = bytes.fromhex(pack["cbor_hex"])
    assert len(cbor_bytes) == 79
    # Verify checkpoint CBOR itself is strict Core Deterministic CBOR
    re_cbor = cbor_det_encode(_JCSParser(cbor_det_decode_to_jcs(cbor_bytes).decode("utf-8")).parse())
    assert re_cbor == cbor_bytes
    assert pack["piece_length"] == piece_length(len(cbor_bytes))
    pieces_root = sha256(cbor_bytes)
    assert pieces_root.hex() == pack["btmh_pieces_root"]
    info_bytes = bencode({
        "file tree": {pack["file_path"]: {"": {"length": len(cbor_bytes), "pieces root": pieces_root}}},
        "files": [{"length": len(cbor_bytes), "path": [pack["file_path"]]}],
        "meta version": 2,
        "name": pack["root_name"],
        "piece length": pack["piece_length"],
        "pieces": hashlib.sha1(cbor_bytes).digest(),
    })
    assert len(info_bytes) == pack["info_byte_length"]
    assert hashlib.sha1(info_bytes).hexdigest() == pack["expected_btih"]
    assert sha256(info_bytes).hex() == pack["expected_btmh"]
    assert decode_opreturn_v06(bytes.fromhex(pack["envelope_hex"])) == pack["expected_btih"]

    chain = vectors["commitment_chain"]
    ns8 = bytes.fromhex(chain["namespace_hex"])
    active_state = {}
    prev_d = bytes(32)
    prev_txid = bytes(32)
    for step in chain["steps"]:
        seq = step["sequence"]
        mode = step["mode"]
        if mode in ("full", "incremental", "batch"):
            for r in step["records"]:
                active_state[r["manifest_id"]] = r
            r_n = super_root_sha256(active_state)
            b_n = sha256(cbor_det_encode({"mode": mode, "oap_version": "0.5", "records": step["records"], "sequence": seq}))
        elif mode == "key_lifecycle":
            r_n = super_root_sha256(active_state)
            b_n = sha256(KEYSET_PREFIX + canonicalize_jcs(json.dumps(step["keyset"])))
        else:
            raise AssertionError(mode)
        assert r_n.hex() == step["super_root"], seq
        assert b_n.hex() == step["payload_digest"], seq
        d_n = sha256(CHK_COMMIT + ns8 + struct.pack(">I", seq) + prev_d + prev_txid + r_n + b_n)
        assert d_n.hex() == step["commitment"], seq
        env = bytes.fromhex(step["envelope_hex"])
        assert env[4] == step["mode_code"] and env[24:56] == d_n
        assert struct.unpack(">I", env[18:22])[0] == step["item_count"], seq
        if mode == "key_lifecycle":
            assert step["item_count"] == min(step["keyset"]["sequence"], 0xFFFFFFFF), seq
        assert decode_opreturn_v06(env) != "reject"
        prev_d = d_n
        prev_txid = bytes.fromhex(step["txid"])

    for case in vectors["envelopes"]:
        assert decode_opreturn_v06(bytes.fromhex(case["hex"])) == case["expected"], case["name"]

    for tb in vectors["baton_reset_tiebreak"]:
        got_winner = select_winning_baton_reset(tb["candidates"], tb["min_confirmations"])
        assert got_winner == tb["expected_winner_txid"], (tb["name"], got_winner)

    for cr in vectors["cold_recovery_precedence"]:
        for order in (cr["rotations"], list(reversed(cr["rotations"]))):
            got_chain, got_eq = resolve_cold_recovery_precedence(order)
            assert got_chain == cr["expected_active_chain"], (cr["name"], got_chain)
            assert got_eq == cr["expected_equivocation"], (cr["name"], got_eq)

    print("PASS (Python): JCS/Det-CBOR parity, negative vectors, FileTree v1.1, keyset rules, checkpoint BTIH, 4-mode commitments, baton_reset & cold_recovery precedence")


def _cold_reveal_wins(cand: dict, inc: dict) -> bool:
    c_chk, i_chk = cand["finalized_checkpoint_seq"], inc["finalized_checkpoint_seq"]
    if c_chk != i_chk:
        if c_chk > 0 and i_chk == 0:
            return True
        if c_chk == 0 and i_chk > 0:
            return False
        return c_chk < i_chk
    return cand["replacement_keyset_digest"] < inc["replacement_keyset_digest"]


def resolve_cold_recovery_precedence(rotations: list) -> tuple:
    active = {0: {"id": "genesis"}}
    cold_at = set()
    equivocated = False
    pending = list(rotations)
    while pending:
        progressed = False
        nxt_pending = []
        for r in pending:
            base_s, new_s = r["base_sequence"], r["new_sequence"]
            assert new_s == base_s + 1
            parent = active.get(base_s)
            if parent is None:
                nxt_pending.append(r)
                continue
            if parent["id"] != r["parent_id"]:
                continue
            if not r["is_cold_reveal"]:
                if new_s not in cold_at and new_s not in active:
                    active[new_s] = r
                    progressed = True
                continue
            if new_s in cold_at:
                inc = active[new_s]
                if inc["id"] != r["id"]:
                    equivocated = True
                    if _cold_reveal_wins(r, inc):
                        for k in [k for k in active if k > new_s]:
                            del active[k]
                            cold_at.discard(k)
                        active[new_s] = r
                        progressed = True
            else:
                for k in [k for k in active if k >= new_s]:
                    del active[k]
                    cold_at.discard(k)
                active[new_s] = r
                cold_at.add(new_s)
                progressed = True
        pending = nxt_pending
        if not progressed:
            break
    chain = [active[s]["id"] for s in sorted(active)]
    return chain, equivocated


if __name__ == "__main__":
    main()
