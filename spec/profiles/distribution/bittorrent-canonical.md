# OAP Distribution Profile: BitTorrent Canonical Packing v1.1

**Profile ID:** `oap.bt-canonical@1.1`  
**Requires:** `oap.core@0.5`  
**Status:** Working Draft · `v0.6-draft.4`  
**Date:** `2026-12-18`  
**Author:** `@xbtoshi`

---

## 1. Scope

This profile defines OAP's normative BitTorrent distribution binding by aligning `oap.core@0.5` directory walking byte-for-byte with **Canonical Packing Standard v1.1** (used across PirateFace, OpenFace, and NostrFace).

Because `oap.core@0.5` Section 4.4 shares the exact file exclusion list, symlink dereferencing, and component-wise raw UTF-8 byte ordering of Canonical Packing Standard v1.1, a single streaming pass over a local directory computes:

1. The OAP `oap:tree:<alg>:<digest>` Merkle root and entry list;
2. The deterministic BitTorrent v1 infohash (`btih`, SHA-1 over bencoded hybrid `info` dictionary); and
3. The deterministic BitTorrent v2 infohash (`btmh`, SHA-256 over bencoded hybrid `info` dictionary) plus per-file BEP-52 16 KiB Merkle roots (`btmh_pieces_root`).

---

## 2. Byte-for-Byte Canonical Packing Standard v1.1 Rules

When generating a `"packing_profile": "canonical-v1.1"` swarm for an OAP `tree` or `blob`:

1. **Logical Root Directory Name (`info.name`):**
   - When upstream repository commit provenance is present (`provenance.canonical_root_name`), `info.name` MUST be `<owner>--<repo>@<12-char-lowercase-commit-hash>`.
   - For portable OAP checkpoint bundles (`checkpoint.oap.cbor`), `info.name` MUST be `"oap-checkpoint"` with single file path `["checkpoint.oap.cbor"]` (`forceMultiFile = true`, zero `.pad` entries).
   - Otherwise, `info.name` MUST be `<slug>@<first-12-hex-chars-of-content-digest>`.
2. **Identical Filtering & Component-Wise UTF-8 Ordering:**
   - Excludes `.git/`, `.pad/`, `.huggingface/`, `.cache/`, `__pycache__/`, `.DS_Store`, `Thumbs.db`, `desktop.ini`, `.env`, `.env.*`, `*.lock`, `*.tmp`, `*.part`, `*.partial`, `*.aria2`, and `*.crdownload`, while **retaining `.gitattributes`**.
   - Files are ordered component-by-component using raw unsigned UTF-8 byte comparison with **zero Unicode normalization** (`"a/b"` precedes `"a.txt"`).
3. **Exact Integer Piece-Length Ladder (`info.piece length`):**
   - Let $S$ be the sum of real file lengths in bytes after exclusions and before virtual padding. Select `piece length` $P$ using exact unsigned 64-bit integer comparisons (never floating-point or rounded integer division `S / P`):
     ```text
     P = 262144
     while P < 67108864 and S > 2000 * P:
         P = 2 * P
     while P < 268435456 and S > 57000 * P:
         P = 2 * P
     return P
     ```
   - Equality keeps the smaller piece size (`S == 524288000` selects `262144`; `S == 524288001` selects `524288`), capping at `256 MiB` (`268435456`). Existing legacy torrents retain their original piece size and infohash when imported under `"packing_profile": "legacy"`.
4. **Virtual BEP-47 Alignment Padding (`.pad/<n>-<length>`):**
   - In multi-file hybrid v1+v2 mode (`meta version = 2`, `len(real_files) > 1`), every non-empty file (except the final file when `pad_last_file == false`) whose length is not an exact multiple of `piece length` is followed in `info.files` by an indexed virtual BEP-47 padding entry (`attr = "p"`, path `[".pad", "<index>-<pad_len>"]`, zero-filled bytes synthesized in memory) so every real file starts on a v1 piece boundary matching BEP-52 v2 piece alignment. Single-file torrents emit zero `.pad` entries.
   - Virtual `.pad/*` entries exist **only** in the BitTorrent v1 `info.files` layout and MUST NEVER appear inside OAP `content.entries`.
5. **6-Key Canonical Hybrid `info` Dictionary:**
   - Bencoded dictionary keys sorted strictly by raw byte order: `file tree`, `files`, `meta version` (`2`), `name`, `piece length`, `pieces` (with `piece layers` carried at the top-level `.torrent` outer dictionary). No non-deterministic `creation date`, `created by`, or `source` keys are placed inside `info`.

---

## 3. Optional Per-File `btmh_pieces_root` Extension in `content.entries`

Producers implementing `oap.bt-canonical@1.1` MAY attach `"btmh_pieces_root"` (64-char lowercase hex BEP-52 16 KiB SHA-256 block Merkle root; omitted for 0-byte files) to each entry in `content.entries` (or inside a detached `oap-treeobj`):

```json
{
  "path": "model-00001-of-00002.safetensors",
  "size": 4982162048,
  "hash": "blake3:<64-char-hex>",
  "btmh_pieces_root": "<64-char-bep52-sha256-merkle-root-hex>"
}
```

Per Profile Guardrail #1 (`oap.core@0.5` Section 2.3), `oap:tree` leaf hashes (`"OAP-TREE-LEAF-v0.5\x00"`) continue to hash only `(path, size, primary_file_hash_bytes)` so `content_id` remains invariant whether or not `btmh_pieces_root` is populated, while `manifest_id` and `tree_object_id` JCS hashes automatically protect `btmh_pieces_root` against tampering.

---

## 4. `location` Endpoint Schema for BitTorrent Swarms

Mutable magnet links, trackers, HTTP WebSeeds (BEP-19), and legacy non-canonical swarms are advertised in `type: "location"` announcements (`oap.core@0.5` Section 6.3):

```json
{
  "transport": "bittorrent",
  "packing_profile": "canonical-v1.1",
  "btih": "74315edc8eadb7c1473b4d10134190175f932a36",
  "btmh": "d0ec013e7d72f63c5e181f81e1d0defffdb2a0343fb1d72621c678af412d0815",
  "piece_length": 262144,
  "root_name": "unsloth--Qwen4-35B-A3B-GGUF@3ef64303abd0",
  "magnet": "magnet:?xt=urn:btih:74315edc...&xt=urn:btmh:1220d0ec013e...",
  "webseeds": [],
  "slices": ["full"]
}
```

- **`"packing_profile": "canonical-v1.1"`:** Guarantees that any peer holding verified local files can regenerate the exact `info` dictionary locally and immediately join/seed the swarm with zero `.torrent` download.
- **`"packing_profile": "legacy"`:** Used when bridging pre-existing v1-only or custom-packed torrents whose file bytes match `content_id` but whose `.torrent` dictionary used non-canonical piece sizes or ordering.

---

## 5. Conformance Parity Vectors

Conforming `oap.bt-canonical@1.1` packers MUST pass all positive and negative fixtures in `spec/vectors/v0.5/02-packing-v1.1/vectors.json` and `spec/drafts/v0.6/vectors.json`, including:

- The 477-byte Canonical Packing Standard v1.1 multi-file fixture (`unsloth--Qwen4-35B-A3B-GGUF@3ef64303abd0`, `btih: 74315edc8eadb7c1473b4d10134190175f932a36`, `btmh: d0ec013e7d72f63c5e181f81e1d0defffdb2a0343fb1d72621c678af412d0815`);
- All 22 exact integer piece-length boundary transitions (`0` through `15,300,820,992,001` bytes);
- The 252-byte `oap-checkpoint` single-file checkpoint info dictionary (`btih: 897d18835046903ee8cd7d2c9afafc46f453a710`); and
- Explicit rejection of unsafe relative paths (`..`, `.`, leading/trailing `/`, empty segments, NUL bytes) and root-escaping symlinks.
