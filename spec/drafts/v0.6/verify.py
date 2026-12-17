"""Check v0.6 distribution, checkpoint packing and envelope fixtures offline."""
import base64
import hashlib
import json
from pathlib import Path


if not __debug__:
    raise SystemExit("Run without -O so fixture assertions are enabled")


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
    digest = hashlib.sha256(data).digest()
    if case["transport"] == "ipfs":
        raw = b"\x01\x55\x12\x20" + digest
        cid = "b" + base64.b32encode(raw).decode().rstrip("=").lower()
        assert cid == case["cid"]
    assert ("oap:blob:sha256:" + digest.hex() == vectors["target"]) == case["match"]

pack = vectors["checkpoint_pack"]
cbor_bytes = bytes.fromhex(pack["cbor_hex"])
assert len(cbor_bytes) == 79
assert pack["piece_length"] == piece_length(len(cbor_bytes))
assert pack["root_name"] == "oap-checkpoint"
assert pack["file_path"] == "checkpoint.oap.cbor"
pieces_root = hashlib.sha256(cbor_bytes).digest()
assert pieces_root.hex() == pack["btmh_pieces_root"]
info_bytes = bencode({
    "file tree": {
        pack["file_path"]: {
            "": {
                "length": len(cbor_bytes),
                "pieces root": pieces_root,
            }
        }
    },
    "files": [{"length": len(cbor_bytes), "path": [pack["file_path"]]}],
    "meta version": 2,
    "name": pack["root_name"],
    "piece length": pack["piece_length"],
    "pieces": hashlib.sha1(cbor_bytes).digest(),
})
assert len(info_bytes) == pack["info_byte_length"]
assert hashlib.sha1(info_bytes).hexdigest() == pack["expected_btih"]
assert hashlib.sha256(info_bytes).hexdigest() == pack["expected_btmh"]
envelope = bytes.fromhex(pack["envelope_hex"])
assert envelope[4] == 1 and envelope[14:22] == bytes(8)
assert envelope[22:24] == bytes([1, 2]) and envelope[24:56] == bytes(32)
assert decode(envelope) == pack["expected_btih"]

for case in vectors["envelopes"]:
    assert decode(bytes.fromhex(case["hex"])) == case["expected"], case["name"]

print("PASS: piece lengths, mirror identity, checkpoint BTIH packing and envelope framing")
