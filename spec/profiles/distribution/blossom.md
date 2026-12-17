# OAP Distribution Profile: Blossom Content-Addressed Blobs (`BUD-01` / `BUD-02`)

**Profile ID:** `oap.blossom@1.0`  
**Requires:** `oap.core@0.5`  
**Status:** Working Draft  
**Date:** `2026-12-17`  
**Author:** `@xbtoshi`

---

## 1. Scope

This profile binds OAP single-file artifacts (`oap:blob`), visual cover/thumbnail previews (`metadata.previews`), detached file trees (`oap-treeobj`), `oap-ref` targets, and multi-file sub-tree entries to **Blossom** (`BUD-01` / `BUD-02`) content-addressed HTTP blob servers and optional Nostr `kind:10063` user server lists.

---

## 2. Zero-Download SHA-256 Parity

Blossom addresses every stored blob strictly by the lowercase hex SHA-256 digest of its raw bytes (`/<64-char-sha256-hex>`).

1. **Direct Single-File `blob` Resolution (`hash_alg == "sha256"`):**
   - Any artifact with `content.id == "oap:blob:sha256:<sha256_hex>"` maps 1:1 to `<blossom_server_origin>/<sha256_hex>` (and optional file extension `<blossom_server_origin>/<sha256_hex>.epub` / `.pdf` per `BUD-01`) with zero hash translation or wrapper framing.
2. **Dual-Hash `blake3` + `sha256` Manifests:**
   - Publishers using `blake3` as their primary `content.id` (`oap:blob:blake3:<blake3_hex>` or `oap:tree:blake3:<blake3_hex>`) who also distribute via Blossom MUST include `"sha256": "<64-char-sha256-hex>"` on `content` (for `blob`) or on each file entry in `content.entries` (for `tree`).
   - Clients downloading from a Blossom mirror MUST verify the primary `content.id` hash (`blake3` or `sha256`) before marking the artifact verified.
3. **Cover & Preview Blobs (`metadata.previews`):**
   - Preview thumbnails referenced via `"blob_id": "oap:blob:sha256:<sha256_hex>"` (`oap.core@0.5` Section 6.2) resolve directly via `GET <blossom_server_origin>/<sha256_hex>`, keeping core manifests compact while allowing instant progressive UI rendering after `inline_blurhash`.

---

## 3. `location` Endpoint Schema for Blossom Mirrors

Publishers and third-party cache operators advertise Blossom availability inside OAP `type: "location"` records:

```json
{
  "transport": "blossom",
  "bud_version": "BUD-01",
  "servers": [
    "nostrface.co",
    "openarchiveprotocol.org"
  ],
  "blob_map": [
    {
      "path": "",
      "sha256": "<64-char-sha256-hex>",
      "size": 14829104,
      "mime_type": "application/epub+zip"
    }
  ],
  "supports_range_requests": true
}
```

- For single-file `oap:blob:sha256:<hex>` artifacts, `"blob_map"` MAY be omitted because the `<sha256>` is already present in `content_id`.
- For multi-file `oap:tree` repositories (or named `slices` such as a single quantized GGUF weight file or `epub/` book format slice), `"blob_map"` enumerates the `<sha256>` digests hosted on the listed Blossom `servers` if not already present on `content.entries`.
- Servers SHOULD support RFC 9110 `HEAD /<sha256>` existence checks and `Range: bytes=<start>-<end>` partial fetches (`BUD-01`) so clients can resume interrupted large file downloads and stripe chunks across multiple Blossom servers and HTTP WebSeeds simultaneously.

---

## 4. Optional `kind:10063` Mirror Fallback Discovery

When `oap.blossom@1.0` is deployed alongside `oap.nostr@1.0` and all explicit `location` endpoints are unreachable, clients MAY query NIP-01 `kind:10063` (User Blossom Server List) for the Nostr `pubkey` associated with a `classical_witness` publisher or `location` announcer and probe `/<sha256>` via `HEAD` across those candidate servers.
