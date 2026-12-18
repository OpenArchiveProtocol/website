# OAP Discovery & Sync Profile: HTTP Delta-Sync & Catalog Federation

**Profile ID:** `oap.http-sync@0.6` (backward-compatible with `oap.http-sync@0.5`)  
**Requires:** `oap.core@0.5`  
**Status:** Working Draft · `v0.6-draft.4`  
**Date:** `2026-12-18`  
**Author:** `@xbtoshi`

---

## 1. Scope and Versioned Namespace Prefix

This profile standardizes stateless HTTP/HTTPS capability discovery, cursor-based topological catalog synchronization, selective multi-indexer federation, content-addressed object resolution, and uncompressed `.oap.cbor` checkpoint bootstrap between OAP indexers, institutional archives, and light clients.

To avoid URI collisions with unrelated specifications using `/.well-known/oap.json`, conforming OAP v0.6 HTTP endpoints MUST be mounted under:

```text
/.well-known/open-archive/v0.6/
```

During migration, servers SHOULD also serve `/.well-known/open-archive/v0.5/` concurrently. Clients probe `v0.6/node` first and fall back to `v0.5/node` **only** on HTTP `404` or `410` (never downgrading after TLS errors, `5xx` responses, or malformed JSON).

Deployments running purely over HTTPS (such as university libraries, scientific repositories, or static mirror networks) achieve full decentralized federation using OAP Core + `oap.http-sync@0.6` without P2P or blockchain daemons.

---

## 2. Node Capability & Profile Declaration Endpoint

### `GET /.well-known/open-archive/v0.6/node`

Returns a `200 OK` (`application/json`) document declaring the indexer's supported profile interfaces, core record version, catalog namespace, and sync state (fulfilling Profile Guardrail #2):

```json
{
  "spec_version": "0.6",
  "oap_version": "0.5",
  "node_id": "oap-pub:blake3:<64-char-hex>",
  "catalog_namespace": "oap-ns:alexandria.lib",
  "profiles": [
    "oap.core@0.6",
    "oap.http-sync@0.6",
    "oap.https@1.0",
    "oap.library@0.5"
  ],
  "supported_encodings": [
    "application/json",
    "application/oap+cbor"
  ],
  "latest_cursor": "104829",
  "latest_checkpoint_sequence": 14
}
```

Servers MUST advertise only profile interfaces they implement, though they MAY store and relay valid signed records carrying unrecognized location transports or domain extensions (Profile Guardrail #3).

---

## 3. Topological NDJSON Delta-Sync Endpoint

### `GET /.well-known/open-archive/v0.6/sync`

Streams newly ingested, cryptographically verified OAP records in **topological dependency order** so syncing peers never need to quarantine child records due to missing parent `keyset` or detached `tree` dependencies.

#### Query Parameters & Resource Caps

- `after` *(optional, string)* — Opaque monotonic cursor returned by the previous sync batch (omit or pass `"0"` to sync from the beginning after loading a baseline checkpoint).
- `limit` *(optional, integer, default `500`, clamped to `[1, 5000]`)* — Maximum number of records to emit in this response.
- `types` *(optional, comma-separated list, max `16` tokens)* — Filter subset of `keyset,tree,manifest,event,location,checkpoint` (default: all supported core types).
- `domain` *(optional, string, max `64` ASCII bytes)* — Filter by catalog domain tag or `metadata.extensions["oap.<domain>"]` / `oap-item:<domain>:*` namespace.
- `publisher_prefix` *(optional, string, max `80` ASCII bytes)* — Selective subscription filter matching `publisher_id` (or `announcer_id`) prefix (e.g., `oap-pub:blake3:da34`).

Servers MUST return HTTP `400 Bad Request` if `after` or `limit` is negative/malformed or if `types`, `domain`, or `publisher_prefix` exceeds the bounds above.

#### Response Format (`application/x-ndjson`)

Each `\n`-delimited line is a JSON envelope containing a monotonic `"cursor"`, `"received_at"`, and canonical `"record"`:

```json
{"cursor":"104827","received_at":1797500120,"record":{"oap_version":"0.5","type":"keyset",...}}
{"cursor":"104828","received_at":1797500121,"record":{"oap_version":"0.5","type":"tree",...}}
{"cursor":"104829","received_at":1797500122,"record":{"oap_version":"0.5","type":"manifest",...}}
```

#### Mandatory Topological Emission & Selective Prerequisite Closure Rule

Within any stream, if a `manifest`, `event`, or `location` depends on a `keyset` (`(publisher_id, 0..keyset_sequence)`), a detached `tree` (`tree_object_id`), or a `prev_event_id`, the server MUST assign and emit those prerequisite objects at strictly earlier cursor positions than the dependent record—including when `domain` or `publisher_prefix` selective filters are active (unless the caller explicitly excluded `"keyset"` or `"tree"` via `types`, in which case the caller resolves prerequisites via `GET /objects/<id>`).

Response headers MUST include `X-OAP-Next-Cursor: <last_emitted_cursor>` and `X-OAP-Has-More: <true|false>`.

---

## 4. Content-Addressed Object Resolver

### `GET /.well-known/open-archive/v0.6/objects/<object_id>`

Resolves any stored OAP Core object by its full URI identifier (URL-encoded or literal colon path segment):

- `oap-pub:blake3:<hex>` (returns latest active `keyset`, or `?sequence=<n>` for a specific historical keyset sequence)
- `oap-treeobj:blake3:<hex>`
- `oap-manifest:blake3:<hex>`
- `oap-event:blake3:<hex>`
- `oap-chk:blake3:<hex>`

#### Content Negotiation (`Accept` Header)

- `Accept: application/oap+cbor` — Returns lossless Core Deterministic CBOR (`oap.core@0.5` Section 7.3) with `Cache-Control: public, max-age=31536000, immutable` for immutable IDs (`tree`, `manifest`, `event`, `checkpoint`).
- `Accept: application/json` (default) — Returns strict RFC 8785 JCS UTF-8 JSON.

---

## 5. Checkpoint Bootstrap & Optional Zstd Transport Negotiation

### `GET /.well-known/open-archive/v0.6/checkpoints/latest`

Allows a cold-starting indexer to bootstrap in bounded time (**1 Full Snapshot + at most 11 Incremental Bundles**) before switching to `/sync?after=<cursor>`:

```json
{
  "spec_version": "0.6",
  "oap_version": "0.5",
  "catalog_namespace": "oap-ns:nostrface.co",
  "namespace_tag_hex": "c1930f20a2b661dd",
  "baseline_full_checkpoint": {
    "sequence": 12,
    "checkpoint_id": "oap-chk:blake3:<64-char-hex>",
    "bundle_url": "/.well-known/open-archive/v0.6/checkpoints/12.oap.cbor",
    "bundle_sha256": "<64-char-hex>",
    "bundle_blake3": "<64-char-hex>",
    "anchor": {
      "profile": "oap.bitcoin-opreturn@0.6",
      "txid": "<64-char-bitcoin-txid>",
      "vout": 0,
      "baton_vout": 1,
      "btih": "<40-char-btih-hex>"
    }
  },
  "incremental_checkpoints": []
}
```

- **Canonical Uncompressed Resource:** `bundle_url` always names the uncompressed `.oap.cbor` container, and `bundle_blake3` / `bundle_sha256` hash the exact uncompressed outer `checkpoint.oap.cbor` bytes.
- **Transport Compression Negotiation:** Servers serve `identity` encoding by default and include `Vary: Accept-Encoding`. Clients that support bounded Zstandard decompression MAY send `Accept-Encoding: zstd`; the server then transmits a single RFC 8878 Zstandard frame with `Content-Encoding: zstd`. Receivers MUST enforce a maximum decompressed byte budget and verify `bundle_blake3` / `bundle_sha256` over the uncompressed bytes before decoding CBOR.

---

## 6. Catalog Federation Architecture

Independent OAP indexers federate peer-to-peer without any central master index:

1. **Catalog Namespaces:** Each catalog advertises its `catalog_namespace` (`oap-ns:...`), `node_id`, and active `profiles` via `GET /node`. A node MAY host or aggregate records from multiple publishers across federated peers.
2. **Selective Synchronization & Prerequisite Closure:** Indexers MAY subscribe to filtered subsets of a peer's stream (`?types=...`, `?domain=...`, `?publisher_prefix=...`) with transitive `keyset` and detached `tree` prerequisite closure and bounded query parameters (Section 3).
3. **Scoped Incremental Cursors:** Followers MUST scope persisted sync cursors to `(peer_origin, catalog_namespace, spec_version, filter_tuple)`. Switching protocol versions or filter parameters establishes a fresh cursor while deduplicating against already-stored `object_id` rows. A Bitcoin anchor `sequence` is never an HTTP sync cursor.
4. **Local Source Provenance:** Syncing indexers SHOULD record local ingestion provenance (`source_peer_origin`, `source_node_id`, `received_at`) in local storage metadata without modifying the publisher's signed JCS record bytes.
5. **Idempotent Deduplication & Conflict Resolution:** Identical `object_id` records deduplicate idempotently across overlapping peers. Same-sequence lifecycle equivocations (`(publisher_id, sequence)`) resolve deterministically across all peers via `core.md` Section 8.2 (mechanical lowest-base-sequence cold `slh-dsa-sha2-128s` recovery $\rightarrow$ higher verification tier $\rightarrow$ finalized PQ checkpoint inclusion $\rightarrow$ lexicographically lowest `event_id`).
6. **Bounded Checkpoint Exchange:** Peers exchange consolidated `full` snapshots and `incremental` `.oap.cbor` bundles (with optional HTTP `Content-Encoding: zstd`) for bounded cold-start catch-up prior to tailing `/sync`.
