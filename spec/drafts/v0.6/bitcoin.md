# Bitcoin recovery and independent discovery

**Profile ID:** `oap.bitcoin-opreturn@0.6`  
**Status:** Working Draft · v0.6-draft.3

This wire format is open for testing before genesis. No production deployment is implied. The `v0.5` anchoring profile supplies the base layout, baton spend rule and recursive digest.

## 1. Envelope

Dispatch by the first four bytes. Decode `4f415005` only as `v0.5`. The magic `4f415006` selects the following rules. Never reinterpret an old slug as a locator.

| Offset | Meaning |
| --- | --- |
| 0–3 | Magic and envelope version (`4f415006`) |
| 4–22 | Inherit `v0.5` mode, domain, namespace tag, sequence, count and hash selector |
| 23 | Preserve bits 0, 2 and 3. Bit 1 now signals a locator. Bits 4–7 MUST be zero. |
| 24–55 | 32-byte recursive commitment $D_N$ under byte 22's hash selector $H$ (`0x01` `blake3`, `0x02` `sha256`, `0x03` `sha3-256`) |
| 56–59 | With a locator, four ASCII bytes `BTIH` (`42544948`) |
| 60–79 | Raw 20-byte BitTorrent v1 infohash (`SHA-1(bencode(info))`), in big-endian display hex byte order |

Every baton spend on a lineage increments `sequence` by 1 across all four modes (`0x01`..`0x04`). Modes `1` and `2` MUST set bit 1 and carry exactly 80 bytes. Modes `3` and `4` MUST clear bit 1 and carry exactly 56 bytes. Other modes, lengths and locator tags are unsupported and MUST NOT advance a verified tip. This first encoding supports BitTorrent only. A full CID does not fit this field. Never truncate a CID.

## 2. Commitment preimages for all four modes

Every anchor at sequence $N$ computes its 32-byte recursive commitment over a 160-byte preimage using the hash function $H$ selected at byte 22:

$$D_N = H\big(\text{"OAP-CHK-COMMIT-v0.5\x00"} \parallel \text{ns}_{8} \parallel \text{u32be}(\text{seq}_N) \parallel D_{N-1} \parallel \text{prev\_chain\_txid}_{32} \parallel R_N \parallel B_N\big)$$

- **Genesis ($\text{seq}_0 = 0$):** $D_{-1}$ and $\text{prev\_chain\_txid}_{32}$ are 32 zero bytes each (`0x00 * 32`).
- **`prev_chain_txid` Byte Order:** On steps $N > 0$, $\text{prev\_chain\_txid}_{32}$ is ALWAYS the **32-byte big-endian display hex decoding** of the immediately preceding baton transaction's `txid` (`bytes.fromhex(txid_hex)`—the byte-reversed form of Bitcoin's internal little-endian 32-byte wire outpoint hash in `vin[0]`). Count fields saturate at `0xFFFFFFFF`.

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

Package `checkpoint.oap.cbor` using the Canonical BitTorrent `1.1` hybrid multi-file dictionary layout (`forceMultiFile = true`, `meta version = 2`, `name = "oap-checkpoint"`, `path = ["checkpoint.oap.cbor"]`, `piece length` selected by the exact `v0.6` core §6 ladder over the uncompressed file size). Because the torrent contains a single file, zero `.pad` entries are emitted in `info.files`. Compute the 20-byte `BTIH` locator as `SHA-1(bencode(info))`. The bundle MUST NOT include its own torrent locator or current transaction ID.

Obtain metadata via the swarm using the v1 infohash. Verify that the info dictionary matches the locator and enforce the expected single-file `oap-checkpoint` layout and size budget. The locator assists discovery only. It does not authorize content. Alternative HTTPS or IPFS sources MAY supply the identical `checkpoint.oap.cbor` bytes.

## 4. Restore and `baton_reset` tie-breaking

1. **Lineage Continuity:** Begin with a trusted `(network, genesis_txid)`, namespace, and publisher authority. Follow confirmed `vin[0] -> prev_tip:vout[1]` baton spends on the selected chain. Reject sequence gaps and unapproved resets.
2. **`baton_reset` Finality & Collision Tie-Breaking (`Flags Bit 3`):** A transaction setting `baton_reset` at `sequence == prev_tip.sequence + 1` is a provisional claim until **6 block confirmations** and off-chain `checkpoint.oap.cbor` verification under the unbroken `TrustedAuthorityID` keyset chain. If two or more cryptographically valid `baton_reset` claims compete at the same `(lineage, sequence)`:
   - **Cold Recovery Precedence:** A reset signed under an authority keyset rotated via the pre-committed cold `slh-dsa-sha2-128s` recovery key (`next_recovery_commitments`) overrides any reset signed by the superseded hot keyset.
   - **Canonical Chain Order:** At equal authority keyset precedence, the reset confirmed at the lowest `block_height` wins; within the same block, the lowest transaction index (`tx_index`) wins deterministically.
3. **Bounded Checkpoint Window:** Locate the latest full checkpoint (`Mode 0x01`) on the canonical lineage and all later baton transactions. Require a new full snapshot after at most **eleven incremental checkpoints (`<= 11`)**. Fail closed if the incremental window is exceeded or any required checkpoint bundle is unavailable across all mirrors.
4. **Staged Replay & Release Gate:** Decode each `checkpoint.oap.cbor` in order, enforce contiguous non-empty authority `keysets`, replay `transitions` step-by-step against intervening on-chain $(D_k, \text{txid}_k)$ anchors, recompute `header.delta_bundle_blake3` and $D_N$, and verify `header.signatures`, namespace, sequence, and dual BLAKE3 + SHA3-256 Catalog Super-Roots inside isolated staging state before publishing the restored catalog. Passing an automated end-to-end recovery test with the original website, database, and relay shut down is a mandatory `v1.0` release gate.

## 5. Explorer integration

An observer such as opreturn.xyz can index block hash, height, transaction index, transaction ID, first input outpoint, baton output, header and locator. Validate the transaction layout (`OP_RETURN` at `vout[0]`) before checking the baton spend rule. Track tips strictly by `(network, trusted_genesis_txid)`, never by the 8-byte namespace tag alone. Roll back orphaned records and replay the replacement branch on reorganization.

Expose chain continuity separately from bundle verification. An unfamiliar genesis is a candidate. A reset is a claim until independently authorized. A chain-only observer MUST NOT report a verified catalog or post-quantum signature based solely on flags. Suppress automatic recovery links for untrusted lineages.
