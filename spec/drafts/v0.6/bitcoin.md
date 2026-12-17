# Bitcoin recovery and independent discovery

**Profile ID:** `oap.bitcoin-opreturn@0.6`  
**Status:** Working Draft · v0.6-draft.2

This wire format is open for testing before genesis. No production deployment is implied. The v0.5 anchoring profile supplies the base layout, baton spend rule and recursive digest.

## 1. Envelope

Dispatch by the first four bytes. Decode `4f415005` only as v0.5. The new magic `4f415006` selects the following rules. Never reinterpret an old slug as a locator.

| Offset | Meaning |
| --- | --- |
| 0–3 | New magic and envelope version (`4f415006`) |
| 4–22 | Inherit v0.5 mode, domain, namespace tag, sequence, count and hash selector |
| 23 | Preserve bits 0, 2 and 3. Bit 1 now signals a locator. Bits 4–7 MUST be zero. |
| 24–55 | 32-byte recursive commitment $D_N$ under byte 22's hash selector $H$ (`0x01` `blake3`, `0x02` `sha256`, `0x03` `sha3-256`) |
| 56–59 | With a locator, four ASCII bytes `BTIH` (`42544948`) |
| 60–79 | Raw 20-byte BitTorrent v1 infohash (`SHA-1(bencode(info))`), in big-endian display hex byte order |

Every baton spend on a lineage increments `sequence` by 1 across all four modes (`0x01`..`0x04`). Modes `1` and `2` MUST set bit 1 and carry exactly 80 bytes. Modes `3` and `4` MUST clear bit 1 and carry exactly 56 bytes. Other modes, lengths and locator tags are unsupported and MUST NOT advance a verified tip. This first encoding supports BitTorrent only. A full CID does not fit this field. Never truncate a CID.

## 2. Commitment preimages for all four modes

Every anchor at sequence $N$ computes its 32-byte recursive commitment over a 160-byte preimage using the hash function $H$ selected at byte 22:

$$D_N = H\big(\text{"OAP-CHK-COMMIT-v0.5\x00"} \parallel \text{ns}_{8} \parallel \text{u32be}(\text{seq}_N) \parallel D_{N-1} \parallel \text{prev\_chain\_txid}_{32} \parallel R_N \parallel B_N\big)$$

At genesis ($\text{seq}_0 = 0$), $D_{-1}$ and $\text{prev\_chain\_txid}_{32}$ are 32 zero bytes each. On later steps, $\text{prev\_chain\_txid}_{32}$ is the 32-byte big-endian display hex decoding of the immediately preceding baton transaction ID. Count fields saturate at `0xFFFFFFFF`.

| Mode | Wire bytes | `item_count` | State root $R_N$ | Payload digest $B_N$ |
| --- | --- | --- | --- | --- |
| `0x01` (`full`) | 80 (`BTIH`) | Active catalog objects | Catalog Super-Root under $H$ over all active objects | $H(\text{CoreDetCBOR}(\{\text{"mode":"full","oap\_version":"0.5","records":records,"sequence":seq}_N\}))$ |
| `0x02` (`incremental`) | 80 (`BTIH`) | `len(records)` in delta | Cumulative Catalog Super-Root under $H$ after applying delta | $H(\text{CoreDetCBOR}(\{\text{"mode":"incremental","oap\_version":"0.5","records":records,"sequence":seq}_N\}))$ |
| `0x03` (`batch`) | 56 | `len(batch_records)` | Cumulative Catalog Super-Root under $H$ after applying `batch_records` | $H(\text{CoreDetCBOR}(\{\text{"mode":"batch","oap\_version":"0.5","records":batch\_records,"sequence":seq}_N\}))$ |
| `0x04` (`key_lifecycle`) | 56 | New authority `keyset.sequence` | Unchanged active Catalog Super-Root $R_{N-1}$ under $H$ | $H(\text{"OAP-KEYSET-v0.5\x00"} \parallel \text{JCS}(\text{signed\_keyset}))$ |

Keeping $R_N = R_{N-1}$ on `Mode 0x04` lets an air-gapped cold recovery key construct and broadcast an emergency authority key rotation knowing only $(D_{N-1}, \text{txid}_{N-1}, R_{N-1})$ and the new signed `keyset` JCS, without holding the catalog database.

## 3. Bundle and locator

For each full or incremental checkpoint, encode a single uncompressed RFC 8949 Core Deterministic CBOR file named `checkpoint.oap.cbor` (no `.zst` wrapper inside the torrent) containing:

- `header`: The signed `oap_version: "0.5"`, `type: "checkpoint"` header object.
- `keysets`: Strictly contiguous, non-empty array of signed `type: "keyset"` records for `header.authority_id` ending at `header.keyset_sequence` (genesis through current sequence on a `full` snapshot, or authority keysets needed to advance from the prior checkpoint on an `incremental` bundle), with no duplicate or unrelated keysets.
- `records`: Topologically ordered array (`keyset` $\rightarrow$ detached `tree` $\rightarrow$ `manifest` $\rightarrow$ `event` $\rightarrow$ `location`) of signed catalog records (all active catalog objects on a `full` snapshot, or delta objects added/updated at `header.sequence` on an `incremental` bundle).
- `transitions` *(optional; omitted when empty)*: Strictly ascending-sequence array proving every intervening 56-byte `Mode 0x03` (`{"mode": "batch", "records": [...], "sequence": k, "txid": "<64-hex>"}`) or `Mode 0x04` (`{"keyset": {...}, "mode": "key_lifecycle", "sequence": k, "txid": "<64-hex>"}`) baton step between the prior checkpoint and `header.sequence`.

`header.delta_bundle_blake3` always hashes the inner CBOR map (`{"mode": header.mode, "oap_version": "0.5", "records": records, "sequence": header.sequence}`) with BLAKE3, while $B_N$ inside $D_N$ hashes those exact inner CBOR bytes with byte 22's selector $H$.

Package `checkpoint.oap.cbor` using the Canonical BitTorrent `1.1` hybrid multi-file dictionary layout (`forceMultiFile = true`, `meta version = 2`, `name = "oap-checkpoint"`, `path = ["checkpoint.oap.cbor"]`, `piece length` selected by the exact v0.6 core §6 ladder over the uncompressed file size). Because the torrent contains a single file, zero `.pad` entries are emitted in `info.files`. Compute the 20-byte `BTIH` locator as `SHA-1(bencode(info))`. The bundle MUST NOT include its own torrent locator or current transaction ID.

Obtain metadata via the swarm using the v1 infohash. Verify that the info dictionary matches the locator and enforce the expected single-file `oap-checkpoint` layout and size budget. The locator assists discovery only. It does not authorize content. Alternative HTTPS or IPFS sources MAY supply the identical `checkpoint.oap.cbor` bytes.

## 4. Restore

1. Begin with a trusted genesis transaction, namespace and publisher authority. Follow confirmed baton spends on the selected chain. Reject sequence gaps and unapproved resets.
2. Locate the latest full checkpoint on that lineage and all later baton transactions. Require a new full snapshot after at most eleven incremental checkpoints. Stop if any required checkpoint bundle is unavailable.
3. For each checkpoint bundle in order, decode `checkpoint.oap.cbor`, enforce contiguous non-empty authority `keysets`, replay any `transitions` step-by-step against the intervening on-chain $(D_k, \text{txid}_k)$ anchors, recompute the inner `records` CBOR digest against `header.delta_bundle_blake3` (and $B_N$ under selector $H$), and verify $D_N$ against the on-chain commitment. Validate `header.signatures`, namespace, sequence and computed catalog Super-Roots. A snapshot lacking genesis-to-tip authority `keysets` requires a separately trusted key history.
4. Apply only to staged state. Publish the restored catalog after the final root matches. This recovers catalog records. Model files still need reachable mirrors.

## 5. Explorer integration

An observer such as opreturn.xyz can index block hash, height, transaction ID, first input outpoint, baton output, header and locator. Validate the transaction layout before checking the v0.5 baton rule. Track tips by network and trusted genesis transaction ID, never by the 8-byte namespace tag alone. Roll back orphaned records and replay the replacement branch on reorganization.

Expose chain continuity separately from bundle verification. An unfamiliar genesis is a candidate. A reset is a claim until independently authorized. A chain-only observer MUST NOT report a verified catalog or post-quantum signature based solely on flags. Suppress automatic recovery links for untrusted lineages.
