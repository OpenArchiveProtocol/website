"""Check v0.6 piece lengths, mirror identity, checkpoint packing and 4-mode commitments offline."""
import base64
import hashlib
import json
import struct
from pathlib import Path


if not __debug__:
    raise SystemExit("Run without -O so fixture assertions are enabled")

CHK_LEAF = b"OAP-CHK-LEAF-v0.5\x00"
CHK_NODE = b"OAP-CHK-NODE-v0.5\x00"
CHK_COMMIT = b"OAP-CHK-COMMIT-v0.5\x00"
KEYSET_PREFIX = b"OAP-KEYSET-v0.5\x00"


def sha256(b):
    return hashlib.sha256(b).digest()


def piece_length(size):
    piece = 1 << 18
    while piece < 1 << 26 and size > 2000 * piece:
        piece *= 2
    while piece < 1 << 28 and size > 57000 * piece:
        piece *= 2
    return piece


def bencode(v):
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


def cbor_det(v):
    if isinstance(v, bool):
        return b"\xf5" if v else b"\xf4"
    if isinstance(v, int):
        assert v >= 0
        if v < 24:
            return bytes([v])
        if v < 256:
            return bytes([0x18, v])
        if v < 65536:
            return b"\x19" + struct.pack(">H", v)
        return b"\x1a" + struct.pack(">I", v)
    if isinstance(v, str):
        raw = v.encode("utf-8")
        n = len(raw)
        hdr = bytes([0x60 + n]) if n < 24 else (bytes([0x78, n]) if n < 256 else b"\x79" + struct.pack(">H", n))
        return hdr + raw
    if isinstance(v, list):
        n = len(v)
        hdr = bytes([0x80 + n]) if n < 24 else bytes([0x98, n])
        return hdr + b"".join(cbor_det(x) for x in v)
    if isinstance(v, dict):
        pairs = sorted(((cbor_det(k), cbor_det(val)) for k, val in v.items()), key=lambda p: p[0])
        n = len(pairs)
        hdr = bytes([0xA0 + n]) if n < 24 else bytes([0xB8, n])
        return hdr + b"".join(ek + ev for ek, ev in pairs)
    raise TypeError(type(v))


def jcs_bytes(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":")).encode("utf-8")


def super_root_sha256(objs):
    cur = [sha256(CHK_LEAF + oid.encode() + b"\x00" + sha256(jcs_bytes(objs[oid]))) for oid in sorted(objs)]
    while len(cur) > 1:
        cur = [
            sha256(CHK_NODE + cur[i] + cur[i + 1]) if i + 1 < len(cur) else cur[i]
            for i in range(0, len(cur), 2)
        ]
    return cur[0]


def decode(b):
    if b[:4] != b"OAP\x06" or len(b) < 56 or b[23] & 0xF0:
        return "reject"
    if b[4] in (1, 2) and b[23] & 2 and len(b) == 80 and b[56:60] == b"BTIH":
        return b[60:].hex()
    if b[4] in (3, 4) and not b[23] & 2 and len(b) == 56:
        return "no_locator"
    return "reject"


here = Path(__file__).parent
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
assert decode(bytes.fromhex(pack["envelope_hex"])) == pack["expected_btih"]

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
        b_n = sha256(cbor_det({"mode": mode, "oap_version": "0.5", "records": step["records"], "sequence": seq}))
    elif mode == "key_lifecycle":
        r_n = super_root_sha256(active_state)
        b_n = sha256(KEYSET_PREFIX + jcs_bytes(step["keyset"]))
    else:
        raise AssertionError(mode)
    assert r_n.hex() == step["super_root"], seq
    assert b_n.hex() == step["payload_digest"], seq
    d_n = sha256(CHK_COMMIT + ns8 + struct.pack(">I", seq) + prev_d + prev_txid + r_n + b_n)
    assert d_n.hex() == step["commitment"], seq
    env = bytes.fromhex(step["envelope_hex"])
    assert env[4] == step["mode_code"] and env[24:56] == d_n
    assert decode(env) != "reject"
    prev_d = d_n
    prev_txid = bytes.fromhex(step["txid"])

for case in vectors["envelopes"]:
    assert decode(bytes.fromhex(case["hex"])) == case["expected"], case["name"]

print("PASS: piece lengths, mirror identity, checkpoint BTIH packing, 4-mode commitments and envelope framing")
