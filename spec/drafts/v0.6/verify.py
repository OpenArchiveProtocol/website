"""Check v0.6 distribution and envelope fixtures without network access."""
import base64
import hashlib
import json
from pathlib import Path

here = Path(__file__).parent
vectors = json.loads((here / "vectors.json").read_text())
for case in vectors["mirrors"]:
    data = bytes.fromhex(case["bytes_hex"])
    digest = hashlib.sha256(data).digest()
    if case["transport"] == "ipfs":
        raw = b"\x01\x55\x12\x20" + digest
        cid = "b" + base64.b32encode(raw).decode().rstrip("=").lower()
        assert cid == case["cid"]
    assert ("oap:blob:sha256:" + digest.hex() == vectors["target"]) == case["match"]

def decode(b):
    if b[:4] != b"OAP\x06" or len(b) < 56 or b[23] & 0xf0:
        return "reject"
    if b[4] in (1, 2) and b[23] & 2 and len(b) == 80 and b[56:60] == b"BTIH":
        return b[60:].hex()
    if b[4] in (3, 4) and not b[23] & 2 and len(b) == 56:
        return "no_locator"
    return "reject"

for case in vectors["envelopes"]:
    assert decode(bytes.fromhex(case["hex"])) == case["expected"], case["name"]
print("PASS: mirror identity and envelope framing only")
