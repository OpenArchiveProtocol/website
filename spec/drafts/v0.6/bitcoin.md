# Bitcoin recovery and independent discovery

**Profile ID:** `oap.bitcoin-opreturn@0.6`  
**Status:** Working Draft · v0.6-draft.4

This wire format extends the `v0.5` anchoring layout, baton spend rule, and recursive digest with an inline 20-byte BitTorrent checkpoint locator (`OAP\x06`). Live deployments include the `oap-ns:nostrface.co` mainnet Genesis checkpoint (`42bd3027ad25b733a5eb9f404e264d66ca4b5911358faa6c0bb581c83ff2588c`); freezing `v1.0` remains gated on an independent non-`@xbtoshi` verifier implementation.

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

### 1.1 Standardness Ceiling, Fee-Bumping & Confirmed-Only Policy

An 80-byte `OAP\x06` payload compiles to an 83-byte `scriptPubKey` (`OP_RETURN OP_PUSHDATA1 0x50 <80B>`), matching Bitcoin Core's historical default `-datacarriersize=83` relay ceiling:

1. **Confirmed-Only Progression:** Unconfirmed (`0-conf`) mempool anchors are informational previews only and MUST NEVER advance a verified catalog recovery tip or overwrite persisted baton state. Routine `vin[0] -> prev_tip:vout[1]` baton spends require `>= 1` block confirmation (`>= 3..6` RECOMMENDED for unattended mirrors); `baton_reset` (`Flags Bit 3`) requires `>= 6` confirmations.
2. **Fee Bumping (BIP-125 RBF & `vout[2]` CPFP):** Anchor broadcasters SHOULD signal BIP-125 opt-in RBF (`nSequence <= 0xfffffffd`) and place non-baton wallet change at `vout[2]` (keeping `vout[0]` = `OP_RETURN` and `vout[1]` = spendable `>= 546`-satoshi P2WPKH/P2TR baton UTXO). Publishers MUST NOT build or broadcast anchor `sequence + 1` until `sequence` confirms on-chain, because an RBF replacement mutates `txid` and invalidates `prev_chain_txid` in $D_{N+1}$. To accelerate confirmation without mutating `txid`, operators MUST spend `vout[2]` via CPFP rather than touching `vout[1]`.
3. **Relay Fallback:** If a local full node enforces a custom `-datacarriersize < 83` mempool filter, broadcasters SHOULD submit raw transactions across multiple standard-policy peers or mining relay endpoints without altering the 80-byte `OAP\x06` envelope.

## 2. Commitment preimages for all four modes

Every anchor at sequence $N$ computes its 32-byte recursive commitment over a 160-byte preimage using the hash function $H$ selected at byte 22:

$$D_N = H\big(\text{"OAP-CHK-COMMIT-v0.5\x00"} \parallel \text{ns}_{8} \parallel \text{u32be}(\text{seq}_N) \parallel D_{N-1} \parallel \text{prev\_chain\_txid}_{32} \parallel R_N \parallel B_N\big)$$

- **Genesis ($\text{seq}_0 = 0$):** $D_{-1}$ and $\text{prev\_chain\_txid}_{32}$ are 32 zero bytes each (`0x00 * 32`).
- **`prev_chain_txid` Byte Order:** On steps $N > 0$, $\text{prev\_chain\_txid}_{32}$ is ALWAYS the **32-byte big-endian display hex decoding** of the immediately preceding baton transaction's `txid` (`bytes.fromhex(txid_hex)`—the byte-reversed form of Bitcoin's internal little-endian 32-byte wire outpoint hash in `vin[0]`, treated strictly as unsigned bytes `0x00..0xFF`). Count fields saturate at `0xFFFFFFFF`.

| Mode | Wire bytes | `item_count` (`u32be`) | State root $R_N$ | Payload digest $B_N$ |
| --- | --- | --- | --- | --- |
| `0x01` (`full`) | 80 (`BTIH`) | Active catalog object count | Catalog Super-Root under $H$ over all active objects | $H(\text{CoreDetCBOR}(\{\text{"mode":"full","oap\_version":"0.5","records":records,"sequence":seq}_N\}))$ |
| `0x02` (`incremental`) | 80 (`BTIH`) | `len(records)` in delta | Cumulative Catalog Super-Root under $H$ after applying delta | $H(\text{CoreDetCBOR}(\{\text{"mode":"incremental","oap\_version":"0.5","records":records,"sequence":seq}_N\}))$ |
| `0x03` (`batch`) | 56 | `len(batch_records)` | Cumulative Catalog Super-Root under $H$ after applying `batch_records` | $H(\text{CoreDetCBOR}(\{\text{"mode":"batch","oap\_version":"0.5","records":batch\_records,"sequence":seq}_N\}))$ |
| `0x04` (`key_lifecycle`) | 56 | `min(signed_keyset.sequence, 0xFFFFFFFF)` | Unchanged active Catalog Super-Root $R_{N-1}$ under $H$ | $H(\text{"OAP-KEYSET-v0.5\x00"} \parallel \text{JCS}(\text{signed\_keyset}))$ |

Keeping $R_N = R_{N-1}$ and setting `item_count` to the rotated authority keyset's `sequence` (`u32be`, saturating at `0xFFFFFFFF`) on `Mode 0x04` lets an air-gapped cold recovery key construct and broadcast an emergency authority key rotation knowing only $(D_{N-1}, \text{txid}_{N-1}, R_{N-1})$ and the new signed `keyset` JCS, without holding the catalog database.

## 3. Bundle, locator security, and DHT privacy

For each full or incremental checkpoint, encode a single uncompressed RFC 8949 Core Deterministic CBOR file named `checkpoint.oap.cbor` (no `.zst` wrapper inside the torrent) containing:

- `header`: The signed `oap_version: "0.5"`, `type: "checkpoint"` header object.
- `keysets`: Strictly contiguous, non-empty array of signed `type: "keyset"` records for `header.authority_id` ending at `header.keyset_sequence` (genesis through current sequence on a `full` snapshot, or authority keysets needed to advance from the prior checkpoint on an `incremental` bundle), with no duplicate or unrelated keysets.
- `records`: Topologically ordered array (`keyset` $\rightarrow$ detached `tree` $\rightarrow$ `manifest` $\rightarrow$ `event` $\rightarrow$ `location`) of signed catalog records (all active catalog objects on a `full` snapshot, or delta objects added/updated at `header.sequence` on an `incremental` bundle).
- `transitions` *(optional; omitted when empty)*: Strictly ascending-sequence array proving every intervening 56-byte `Mode 0x03` (`{"mode": "batch", "records": [...], "sequence": k, "txid": "<64-hex>"}`) or `Mode 0x04` (`{"keyset": {...}, "mode": "key_lifecycle", "sequence": k, "txid": "<64-hex>"}`) baton step between the prior checkpoint and `header.sequence`.

`header.delta_bundle_blake3` always hashes the inner CBOR map (`{"mode": header.mode, "oap_version": "0.5", "records": records, "sequence": header.sequence}`) with BLAKE3, while $B_N$ inside $D_N$ hashes those exact inner CBOR bytes with byte 22's selector $H$.

Package `checkpoint.oap.cbor` using the Canonical BitTorrent `1.1` hybrid multi-file dictionary layout (`forceMultiFile = true`, `meta version = 2`, `name = "oap-checkpoint"`, `path = ["checkpoint.oap.cbor"]`, `piece length` selected by the exact `v0.6` core §6 ladder over the uncompressed file size). Because the torrent contains a single file, zero `.pad` entries are emitted in `info.files`. Compute the 20-byte `BTIH` locator as `SHA-1(bencode(info))`. The bundle MUST NOT include its own torrent locator or current transaction ID.

**SHA-1 Collision & DHT Privacy Threat Notes:**
- **Fetch-Poisoning / DoS Bound:** The 20-byte SHA-1 `BTIH` locator assists peer discovery only and NEVER authorizes content. An adversary who computes a chosen-prefix SHA-1 collision can at most advertise a bogus swarm payload (a bandwidth-DoS / fetch-poisoning vector): restoring nodes enforce bounded `info` dictionary size and single-file `oap-checkpoint` layout upfront, discard any downloaded bundle failing 256-bit `BLAKE3` / `SHA3-256` commitment and post-quantum authority checks, and fail over to configured HTTPS or IPFS CARv1 mirrors.
- **DHT Surveillance Leakage:** Querying the public BitTorrent Mainline DHT for a checkpoint `BTIH` exposes the client's IP address and interest in that `catalog_namespace` to passive DHT monitors. Privacy-sensitive verifiers SHOULD prefer configured HTTPS / IPFS mirrors or route DHT and peer traffic through Tor or a VPN.

## 4. Restore and `baton_reset` tie-breaking

1. **Trusted-Genesis Lineage Continuity:** Begin with a pinned `(network, genesis_txid)`, `catalog_namespace`, and `TrustedAuthorityID` (whose `sequence == 0` Genesis Keyset MUST derive `TrustedAuthorityID` per `core.md` §5.2). Follow confirmed `vin[0] -> prev_tip:vout[1]` baton spends on the selected chain. Reject unconfirmed transactions, sequence gaps, and unauthorized resets.
2. **`baton_reset` Finality & Collision Tie-Breaking (`Flags Bit 3`):** A transaction setting `baton_reset` at `sequence == prev_tip.sequence + 1` is a provisional claim until **6 block confirmations** and off-chain `checkpoint.oap.cbor` verification under the unbroken `TrustedAuthorityID` keyset chain. If two or more cryptographically valid `baton_reset` claims compete at the same `(lineage, sequence)`:
   - **Cold Recovery Precedence:** A reset signed under an authority keyset rotated via a valid cold `slh-dsa-sha2-128s` recovery reveal (`core.md` §8.2 mechanical lowest-base-sequence rule) overrides any reset signed by a superseded hot keyset or higher-base-sequence rotation.
   - **Canonical Chain Order:** At equal authority keyset precedence (including competing cold reveals at identical `base_keyset_sequence` $S$), the reset confirmed at the lowest `block_height` wins; within the same block, the lowest transaction index (`tx_index`) wins deterministically.
3. **Bounded Checkpoint Window:** Locate the latest full checkpoint (`Mode 0x01`) on the canonical lineage and all later baton transactions. Require a new full snapshot after at most **eleven incremental checkpoints (`<= 11`)**. Fail closed if the incremental window is exceeded or any required checkpoint bundle is unavailable across all mirrors.
4. **Staged Replay & Release Gate:** Decode each `checkpoint.oap.cbor` in order, enforce contiguous non-empty authority `keysets`, replay `transitions` step-by-step against intervening on-chain $(D_k, \text{txid}_k)$ anchors, recompute `header.delta_bundle_blake3` and $D_N$, and verify `header.signatures`, namespace, sequence, and dual BLAKE3 + SHA3-256 Catalog Super-Roots inside isolated staging state before publishing the restored catalog.

## 5. Explorer integration

An observer such as opreturn.xyz can index block hash, height, transaction index, transaction ID, first input outpoint, baton output, header and locator. Validate the transaction layout (`OP_RETURN` at `vout[0]`) before checking the baton spend rule. Track tips strictly by `(network, trusted_genesis_txid)`, never by the 8-byte namespace tag alone. Roll back orphaned records and replay the replacement branch on reorganization.

Expose chain continuity separately from bundle verification. An unfamiliar genesis is a candidate. A reset is a claim until independently authorized. A chain-only observer MUST NOT report a verified catalog or post-quantum signature based solely on flags. Suppress automatic recovery links for untrusted lineages.
