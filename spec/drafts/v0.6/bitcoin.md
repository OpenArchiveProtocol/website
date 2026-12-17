# Bitcoin recovery and independent discovery

**Profile ID:** `oap.bitcoin-opreturn@0.6`  
**Status:** Working Draft · v0.6-draft.1

This wire format is open for testing before genesis. No production deployment is implied. The v0.5 anchoring profile supplies the base layout, baton spend rule and recursive digest.

## 1. Envelope

Dispatch by the first four bytes. Decode `4f415005` only as v0.5. The new magic `4f415006` selects the following rules. Never reinterpret an old slug as a locator.

| Offset | Meaning |
| --- | --- |
| 0–3 | New magic and envelope version (`4f415006`) |
| 4–22 | Inherit v0.5 mode, domain, namespace tag, sequence, count and hash selector |
| 23 | Preserve bits 0, 2 and 3. Bit 1 now signals a locator. Bits 4–7 MUST be zero. |
| 24–55 | Unchanged v0.5 recursive commitment, including its original domain separator |
| 56–59 | With a locator, four ASCII bytes `BTIH` (`42544948`) |
| 60–79 | Raw 20-byte BitTorrent v1 infohash (`SHA-1(bencode(info))`), in big-endian display hex byte order |

Every baton spend on a lineage increments `sequence` by 1 across all four modes (`0x01`..`0x04`). Modes `1` and `2` MUST set bit 1 and carry exactly 80 bytes. Modes `3` and `4` MUST clear bit 1 and carry exactly 56 bytes. Other modes, lengths and locator tags are unsupported and MUST NOT advance a verified tip. This first encoding supports BitTorrent only. A full CID does not fit this field. Never truncate a CID.

## 2. Bundle and locator

For each full or incremental checkpoint, encode a single uncompressed RFC 8949 Core Deterministic CBOR file named `checkpoint.oap.cbor` (no `.zst` wrapper inside the torrent) containing a three-key map:

- `header`: The signed `oap_version: "0.5"`, `type: "checkpoint"` header object.
- `keysets`: Array of signed `type: "keyset"` records establishing the checkpoint authority's key history (genesis through current sequence on a `full` snapshot, or any authority keysets rotated since the prior checkpoint—including intervening `Mode 0x04` anchors—on an `incremental` bundle).
- `records`: Array of signed catalog records (all active catalog objects on a `full` snapshot, or delta objects added/updated since the prior checkpoint—including intervening `Mode 0x03` payload batches—on an `incremental` bundle).

For v0.6 this rule supersedes the full snapshot hash wording in v0.5 anchoring §3.2. Use BLAKE3 (selector 0x01) for this draft’s checkpoint fixtures. `header.delta_bundle_blake3` (and `delta_bundle_hash_N` inside $D_N$) hashes the Deterministic CBOR encoding of `{"mode": header.mode, "oap_version": "0.5", "records": records, "sequence": header.sequence}`, while the `BTIH` locator hashes the bencoded `info` dictionary of the outer `checkpoint.oap.cbor` file.

Package `checkpoint.oap.cbor` using the Canonical BitTorrent `1.1` hybrid multi-file dictionary layout (`forceMultiFile = true`, `meta version = 2`, `name = "oap-checkpoint"`, `path = ["checkpoint.oap.cbor"]`, `piece length` selected by the exact v0.6 core §6 ladder over the uncompressed file size). Because the torrent contains a single file, zero `.pad` entries are emitted in `info.files`. Compute the 20-byte `BTIH` locator as `SHA-1(bencode(info))`. The bundle MUST NOT include its own torrent locator or current transaction ID.

Obtain metadata via the swarm using the v1 infohash. Verify that the info dictionary matches the locator and enforce the expected single-file `oap-checkpoint` layout and size budget. The locator assists discovery only. It does not authorize content. Alternative HTTPS or IPFS sources MAY supply the identical `checkpoint.oap.cbor` bytes.

## 3. Restore

1. Begin with a trusted genesis transaction, namespace and publisher authority. Follow confirmed baton spends on the selected chain. Reject sequence gaps and unapproved resets.
2. Locate the latest full checkpoint on that lineage and all later baton transactions. Require a new full snapshot after at most eleven incremental checkpoints. Intervening 56-byte `Mode 0x03` or `Mode 0x04` baton spends advance `sequence` and lock $(D_k, \text{txid}_k)$ into the recursive digest chain; their rotated authority `keysets` or batch `records` MUST appear in the next `Mode 0x02` or `Mode 0x01` `checkpoint.oap.cbor` bundle. Stop if any required bundle is unavailable.
3. For each checkpoint bundle in order, decode `checkpoint.oap.cbor`, advance and verify the authority `keysets` chain, recompute the inner `records` CBOR digest against `header.delta_bundle_blake3`, and verify $D_N$ against the on-chain commitment using the immediately preceding baton transaction's $(D_{N-1}, \text{txid}_{N-1})$ (32 zero bytes each at genesis). Validate `header.signatures`, namespace, sequence and computed catalog Super-Roots. A snapshot lacking genesis-to-tip authority `keysets` requires a separately trusted key history.
4. Apply only to staged state. Publish the restored catalog after the final root matches. This recovers catalog records. Model files still need reachable mirrors.

## 4. Explorer integration

An observer such as opreturn.xyz can index block hash, height, transaction ID, first input outpoint, baton output, header and locator. Validate the transaction layout before checking the v0.5 baton rule. Track tips by network and trusted genesis transaction ID, never by the 8-byte namespace tag alone. Roll back orphaned records and replay the replacement branch on reorganization.

Expose chain continuity separately from bundle verification. An unfamiliar genesis is a candidate. A reset is a claim until independently authorized. A chain-only observer MUST NOT report a verified catalog or post-quantum signature based solely on flags. Suppress automatic recovery links for untrusted lineages.
