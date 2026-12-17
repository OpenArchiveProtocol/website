# OAP Discovery & Sync Profile: HTTP Delta-Sync (`/.well-known/open-archive/v0.5/`)

**Profile ID:** `oap.http-sync@0.5`  
**Requires:** `oap.core@0.5`  
**Status:** Working Draft  
**Date:** `2026-12-17`  
**Author:** `@xbtoshi`

---

## 1. Scope and Namespace Prefix

This profile standardizes stateless HTTP/HTTPS discovery, cursor-based topological catalog synchronization, content-addressed object resolution, and checkpoint retrieval between OAP indexers, libraries, and light clients.

To avoid URI collisions with unrelated specifications using `/.well-known/oap.json` (such as `oap.dev`), all conforming OAP v0.5 HTTP endpoints MUST be mounted under:

```text
/.well-known/open-archive/v0.5/
```

Deployments that run purely over HTTPS (such as university libraries, research archives, or static mirror networks) can achieve full decentralized federation using `oap.core@0.5` + `oap.http-sync@0.5` without running P2P or blockchain daemons.

---

## 2. Node Capability & Profile Declaration Endpoint

### `GET /.well-known/open-archive/v0.5/node`

Returns a `200 OK` (`application/json`) document declaring the indexer's supported profile IDs, catalog namespace, and sync capabilities (fulfilling Profile Guardrail #2):

```json
{
  "oap_version": "0.5",
  "node_id": "oap-pub:blake3:<64-char-hex>",
  "catalog_namespace": "oap-ns:alexandria.lib",
  "profiles": [
    "oap.core@0.5",
    "oap.http-sync@0.5",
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

---

## 3. Topological NDJSON Delta-Sync Endpoint

### `GET /.well-known/open-archive/v0.5/sync`

Streams newly ingested, cryptographically verified OAP records in **topological dependency order** so syncing peers never need to quarantine child records due to missing parent `keyset` or detached `tree` dependencies.

#### Query Parameters

- `after` *(optional, string)* — Opaque monotonic cursor returned by the previous sync batch (omit or pass `""` to sync from the beginning after loading the latest checkpoint).
- `limit` *(optional, integer, default `500`, max `5000`)* — Maximum number of records to emit in this response.
- `types` *(optional, comma-separated list)* — Filter subset of `keyset,tree,manifest,event,location` (default: all supported core types).
- `domain` *(optional, string)* — Filter by domain tag or profile extension if supported by the server.

#### Response Format (`application/x-ndjson`)

Each `\n`-delimited line is a JSON envelope containing a monotonic `"cursor"` and `"record"`:

```json
{"cursor":"104827","received_at":1797500120,"record":{"oap_version":"0.5","type":"keyset",...}}
{"cursor":"104828","received_at":1797500121,"record":{"oap_version":"0.5","type":"tree",...}}
{"cursor":"104829","received_at":1797500122,"record":{"oap_version":"0.5","type":"manifest",...}}
```

#### Mandatory Topological Emission Rule

Within any stream, if a `manifest` or `event` depends on a `keyset` (`(publisher_id, keyset_sequence)`), a detached `tree` (`tree_object_id`), or a `prev_event_id`, the server MUST assign and emit those prerequisite objects at strictly earlier cursor positions than the dependent record.

Response headers MUST include `X-OAP-Next-Cursor: <last_emitted_cursor>` and `X-OAP-Has-More: <true|false>`.

---

## 4. Content-Addressed Object Resolver

### `GET /.well-known/open-archive/v0.5/objects/<object_id>`

Resolves any stored OAP Core object by its full URI identifier (URL-encoded or literal colon path segment):

- `oap-pub:blake3:<hex>` (returns latest active `keyset`, or `?sequence=<n>` for a specific historical keyset sequence)
- `oap-treeobj:blake3:<hex>`
- `oap-manifest:blake3:<hex>`
- `oap-event:blake3:<hex>`

#### Content Negotiation (`Accept` Header)

- `Accept: application/oap+cbor` — Returns lossless Deterministic CBOR (`oap.core@0.5` Section 7.3) with `Cache-Control: public, max-age=31536000, immutable` for immutable IDs (`tree`, `manifest`, `event`).
- `Accept: application/json` (default) — Returns strict RFC 8785 JCS UTF-8 JSON.

This endpoint serves as the primary resolution target for compact `< 512 byte` `oap-ref` pointers carried over Nostr (`oap.nostr@1.0`) or other size-constrained discovery channels.

---

## 5. Checkpoint Bootstrap Endpoint

### `GET /.well-known/open-archive/v0.5/checkpoints/latest`

Allows a cold-starting indexer to bootstrap in bounded time (**1 Full Snapshot + $\le 11$ Weekly Incremental Bundles**) before switching to `/sync?after=<checkpoint_cursor>`:

```json
{
  "oap_version": "0.5",
  "catalog_namespace": "oap-ns:nostrface.co",
  "namespace_tag_hex": "a1b2c3d4e5f60718",
  "baseline_full_checkpoint": {
    "sequence": 12,
    "checkpoint_id": "oap-chk:blake3:<64-char-hex>",
    "bundle_url": "/.well-known/open-archive/v0.5/checkpoints/12.oap.cbor.zst",
    "bundle_sha256": "<64-char-hex>",
    "bundle_blake3": "<64-char-hex>",
    "anchor": {
      "profile": "oap.bitcoin-opreturn@0.5",
      "txid": "<64-char-bitcoin-txid>",
      "vout": 0,
      "baton_vout": 1
    }
  },
  "incremental_checkpoints": [
    {
      "sequence": 13,
      "checkpoint_id": "oap-chk:blake3:<64-char-hex>",
      "bundle_url": "/.well-known/open-archive/v0.5/checkpoints/13.oap.cbor.zst",
      "bundle_blake3": "<64-char-hex>",
      "sync_cursor_end": "104829",
      "anchor": {
        "profile": "oap.bitcoin-opreturn@0.5",
        "txid": "<64-char-bitcoin-txid>",
        "vout": 0,
        "baton_vout": 1
      }
    }
  ]
}
```
