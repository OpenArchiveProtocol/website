# HTTP sync capability negotiation and catalog federation

**Profile ID:** `oap.http-sync@0.6`  
**Status:** Working Draft · v0.6-draft.4

This Working Draft inherits the `v0.5` HTTP sync operations, response encodings, object checks and topological ordering. The following sections override the URL prefix, capability declaration and checkpoint transfer rules, and formalize peer-to-peer catalog federation.

## 1. Discovery

Request `GET /.well-known/open-archive/v0.6/node`. The node response retains the `v0.5` fields and adds `spec_version`. The following fragment describes a node serving `oap_version: "0.5"` signed records with two `v0.6` mirror types.

```json
{
  "spec_version": "0.6",
  "oap_version": "0.5",
  "node_id": "oap-pub:blake3:<64-char-hex>",
  "catalog_namespace": "oap-ns:alexandria.lib",
  "profiles": ["oap.core@0.6", "oap.http-sync@0.6", "oap.https@1.0", "oap.ipfs@1.0"]
}
```

Advertise only implemented profiles. A server can store and relay valid signed records containing endpoints or domain extensions it does not implement.

## 2. Compatibility

Mount all inherited resources under the selected version prefix. On HTTP `404` or `410` a client MAY discover the `v0.5` node independently. Never downgrade after a signature failure, TLS error, `5xx` status or inconsistent response. Keep cursors scoped to `(origin, catalog_namespace, spec_version, filter_tuple)`. Establish a new cursor when switching versions or filters and deduplicate by verified record ID.

## 3. Bootstrap

A client restoring a checkpoint MUST verify its authority, namespace and complete chain of required increments (`1` full snapshot + at most `11` incrementals) before applying updates. Use a sync cursor supplied by the same node for that snapshot; if none is available, replay `/sync` from cursor `0` and deduplicate idempotently. A Bitcoin anchor sequence is never an HTTP sync cursor.

## 4. Checkpoint transfer

For `v0.6`, advertise the uncompressed `.oap.cbor` resource in `bundle_url`. Serve `identity` encoding by default with `Vary: Accept-Encoding`. A client that supports bounded Zstandard decompression MAY send `Accept-Encoding: zstd`; when selected, the server MUST send a single RFC 8878 Zstandard frame with `Content-Encoding: zstd`. Never add a second `.zst` compression wrapper around the canonical checkpoint file.

Compute descriptor fields `bundle_sha256` and `bundle_blake3` over the complete uncompressed outer `checkpoint.oap.cbor` file and verify them immediately after bounded decompression. Separately verify the signed header's `delta_bundle_blake3` over the inner CBOR map defined by core §7. Preserve historical `v0.5` URLs and their representation semantics during dual-mount operation.

## 5. Catalog federation

Independent OAP indexers synchronize without any central master registry:

1. **Catalog Namespaces:** Each peer declares its `catalog_namespace` (`oap-ns:...`), `node_id`, and implemented `profiles` via `GET /node`.
2. **Selective Synchronization, Prerequisite Closure & Query Caps:**
   - Followers MAY subscribe to subsets of a peer's `/sync` stream filtered by `types`, `domain`, or `publisher_prefix` without mirroring the entire catalog.
   - **Transitive Prerequisite Closure:** Whenever `domain` or `publisher_prefix` filters are active (and `types` does not explicitly exclude `"keyset"` or `"tree"`), the server MUST emit every prerequisite `keyset` (`0..K`) and detached `tree` (`oap-treeobj:...`) referenced by any matching `manifest`, `event`, or `location` at its natural topological cursor strictly ahead of the dependent record. If a caller explicitly restricts `types` to omit `"keyset"` or `"tree"`, the caller MUST resolve missing prerequisites via `GET /objects/<id>`.
   - **Resource & Query Caps:** `limit` defaults to `500` and is clamped to `[1, 5000]`. Servers MUST reject `/sync` requests containing more than `16` comma-separated `types` tokens, `domain` strings longer than `64` ASCII bytes, or `publisher_prefix` strings longer than `80` ASCII bytes with HTTP `400 Bad Request`.
3. **Scoped Incremental Cursors:** Followers advance via opaque monotonic cursors (`?after=<cursor>`) in strict topological dependency order (`keyset` $\rightarrow$ `tree` $\rightarrow$ `manifest` $\rightarrow$ `event` $\rightarrow$ `location`), scoped to `(origin, catalog_namespace, spec_version, filters)`.
4. **Local Source Provenance:** Syncing indexers retain originating peer metadata (`source_peer_origin`, `source_node_id`, `received_at`) locally outside the signed JCS bytes so publisher signatures remain untouched.
5. **Duplicate & Equivocation Handling:** Identical `object_id` records deduplicate idempotently across multiple peers; same-sequence lifecycle equivocations (`(publisher_id, sequence)`) converge identically across all peers under `core.md` §8.2 (mechanical lowest-base-sequence cold `slh-dsa-sha2-128s` recovery $\rightarrow$ higher verification tier $\rightarrow$ finalized PQ checkpoint inclusion $\rightarrow$ lowest `event_id`).
6. **Checkpoint Exchange:** Peers exchange consolidated `full` and `incremental` uncompressed `.oap.cbor` bundles (with optional HTTP `Content-Encoding: zstd`) for bounded cold-start catch-up.
