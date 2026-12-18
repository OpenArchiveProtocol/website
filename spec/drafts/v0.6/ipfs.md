# IPFS distribution

**Profile ID:** `oap.ipfs@1.0`  
**Status:** Working Draft · v0.6-draft.4

This optional binding describes a signed location endpoint for an OAP blob or tree. It also defines how to carry a checkpoint bundle.

## 1. Endpoint

```json
{
  "transport": "ipfs",
  "cid": "bafkreibxdylm5gafdi7kplz6v34lq7ljamyvj623wm62gsowchypvydb2y",
  "pinned": true
}
```

`cid` MUST be a canonical lowercase base32 CIDv1. Decode and validate the CID, including its multihash length. This profile requires support for SHA2-256 with raw and DAG-PB codecs. Unsupported combinations MUST be skipped. A CIDv0 source can be represented as CIDv1 with the original DAG-PB codec and multihash. Preserve the original event.

`path` is an optional array of literal UTF-8 components under the named root. An absent or empty path selects the root. Reject empty names, dot segments, NUL, slashes and backslashes. Percent-encode each component exactly once when constructing `ipfs://<cid>/<path>` or a configured HTTPS gateway URL under `/ipfs/<cid>/`.

## 2. Deterministic export

New reproducible UnixFS exports MUST conform to the [IPFS UnixFS Specification](https://specs.ipfs.tech/unixfs/) deterministic profile **`unixfs-v1-2025`** (*Profile: `unixfs-v1-2025`*, fixed 256 KiB chunker, balanced DAG width 174, raw leaves `0x55`, SHA2-256 `0x12`), omitting optional `mode` and `mtime` metadata fields. Export a blob as the file itself and a tree as the directory contents without a wrapper directory. Preserve names byte for byte. Skip export if a node cannot be represented losslessly.

An existing swarm or pin MAY use a different importer. Do not reimport it to infer its CID. Verify the reconstructed file bytes or tree against OAP regardless of packing.

## 3. Retrieval and pins

Native clients verify each block against its CID and follow only links reachable from the selected root. Reject unsafe path traversal and enforce traversal, block and total byte limits. When using a gateway that returns only file bytes, report only OAP verification unless the DAG was independently checked. Directory listing HTML is never a tree.

`pinned: true` is a signed statement by the announcer that it retains the entire selected object. Such announcements MUST set `expires_at` (optional on unpinned v0.5 locations) and clients MUST ignore expired announcements. Count distinct announcers separately and never equate a pin claim with tested replication.

## 4. Checkpoint transport

A [CARv1 archive](https://ipld.io/specs/transport/car/carv1/) carrying one checkpoint MUST name exactly one root, matching the advertised CID for `checkpoint.oap.cbor`. Encode the bundle bytes as a single `raw` block (`0x55`) or a `unixfs-v1-2025` DAG-PB file root—never re-encode the OAP map as IPLD `dag-cbor` (`0x71`), whose key sorting and tag rules can alter the signed byte stream. Require the complete reachable DAG and reject conflicting blocks. Reconstruct the exact `checkpoint.oap.cbor` file bytes before checking the inner delta digest, checkpoint authority and prior state. CAR ordering and container bytes are outside OAP identity.
