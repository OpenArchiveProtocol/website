# OAP Anchoring Profile: Self-Describing Bitcoin `OP_RETURN` & UTXO Baton Chaining

**Profile ID:** `oap.bitcoin-opreturn@0.5`  
**Requires:** `oap.core@0.5` (or standalone chain-explorer mode for raw block monitors)  
**Status:** Working Draft  
**Date:** `2026-12-17`  
**Author:** `@xbtoshi`

---

## 1. Scope

This profile specifies how OAP catalogs anchor periodic post-quantum signed `checkpoint` commitments, emergency payload batch roots, and keyset lifecycle rotations to Bitcoin using:

1. A **self-describing 56 to 80 byte `OP_RETURN` binary header** at `vout[0]` fitting inside standard 80-byte relay policy rules;
2. **Bitcoin UTXO Baton Chaining** (`Tx[N].vin[0]` spending `Tx[N-1].vout[1]`) providing consensus-enforced namespace anti-spoofing at **zero extra `OP_RETURN` byte cost**; and
3. A **32-byte recursive `Commitment Digest` ($D_N$)** mathematically locking the entire historical chain of checkpoints and active catalog Super-Roots into any single finalized Bitcoin transaction.

Chain-only monitors (such as `opreturn.xyz`) can implement Sections 2 and 3 standalone with zero off-chain network fetches.

---

## 2. Binary `OP_RETURN` Wire Layout (56–80 Bytes at `vout[0]`)

The `OP_RETURN` locking script carries a single standard data push (`OP_RETURN <pushdata 56..80 bytes>`) with the following exact byte layout:

```text
Byte Offset  Size     Field              Encoding & Permitted Values
-----------  -------  -----------------  ----------------------------------------------------------
0..3         4 B      Magic & Version    0x4F 0x41 0x50 0x05 ("OAP\x05")
4            1 B      Packet Mode        0x01 = Full Consolidated Checkpoint + Cumulative Commitment
                                         0x02 = Weekly Incremental Checkpoint + Cumulative Commitment
                                         0x03 = Compact Payload Batch Root (Witness-Aggregated)
                                         0x04 = Emergency Keyset Rotation / Revocation Anchor
5            1 B      Catalog Domain     0x00 = Generic / Multi-Domain Catalog
                                         0x01 = AI Models & Datasets
                                         0x02 = Books, Periodicals & Digital Libraries
                                         0x03 = Academic Papers & Scientific Data
                                         0x04 = Software, Source Code & Packages
                                         0x05 = Audio, Video & Cultural Media
                                         0x06..0x7F = Reserved Standard Domains
                                         0x80..0xFF = Application-Specific Custom Domains
6..13        8 B      Namespace Tag      First 8 bytes (64 bits) of BLAKE3("oap-ns:" || namespace_uri)
                                         (e.g., BLAKE3("oap-ns:nostrface.co")[0..8])
14..17       4 B      Sequence (u32 BE)  Unsigned 32-bit big-endian sequence number (0, 1, 2, ...)
18..21       4 B      Item Count (u32 BE)Unsigned 32-bit big-endian record count:
                                         - Mode 0x01: Cumulative active items in catalog
                                         - Mode 0x02 / 0x03: Delta items added/updated in this batch
                                         - Mode 0x04: New active keyset sequence number
                                         (Saturates at 0xFFFFFFFF for >= 4,294,967,295 items)
22           1 B      Root Hash Alg      0x01 = blake3 (default), 0x02 = sha256, 0x03 = sha3-256
23           1 B      Flags              Bit 0 (0x01): pq_signed (ml-dsa-65 and/or slh-dsa-sha2-128s)
                                         Bit 1 (0x02): has_slug_hint (ASCII slug present at 56..N)
                                         Bit 2 (0x04): sharded_super_root (prefix-sharded rollup)
                                         Bit 3 (0x08): baton_reset (starts fresh vout[1] baton line)
                                         Bits 4..7:    Reserved (SHOULD be 0 in v0.5)
24..55       32 B     Commitment Digest  32-byte recursive Commitment Digest D_N (Section 3.2)
56..N (<=79) 0..24 B  ASCII Slug Hint    OPTIONAL printable ASCII matching ^[a-zA-Z0-9.\-_/]{1,24}$
                                         (present iff Flags Bit 1 == 1 and length > 56), e.g.,
                                         "nostrface.co", "openface.ai", or "alexandria.lib"
```

Packets shorter than 56 bytes, longer than 80 bytes, or not starting with `0x4F 0x41 0x50 0x05` MUST be ignored by v0.5 decoders.

---

## 3. Three-Tier Chaining & Anti-Spoofing Architecture

### 3.1 Tier 1 — Consensus-Enforced Bitcoin UTXO Baton Chaining

Because Bitcoin is permissionless, a third party could otherwise broadcast a copycat `OP_RETURN` copying a catalog's 8-byte `Namespace Tag` and `Sequence + 1`. OAP prevents spoofing at the Bitcoin UTXO layer:

```text
Bitcoin Tx #(N-1) [Checkpoint N-1]             Bitcoin Tx #N [Checkpoint N]
Inputs:                                        Inputs:
  vin[0]: Spends Tx #(N-2) vout[1]               vin[0]: Spends Tx #(N-1) vout[1]  <-- UTXO Baton!
  vin[1..k]: Optional fee-funding UTXOs          vin[1..k]: Optional fee-funding UTXOs
Outputs:                                       Outputs:
  vout[0]: OP_RETURN ("OAP\x05", Seq N-1, D_N-1) vout[0]: OP_RETURN ("OAP\x05", Seq N, D_N)
  vout[1]: Baton UTXO (>= 546 sats) -----------> vout[1]: Next Baton UTXO (>= 546 sats)
  vout[2..m]: Optional fee change outputs        vout[2..m]: Optional fee change outputs
```

1. **Transaction Output Layout:** Every OAP anchor transaction places the `OP_RETURN` script at `vout[0]` and creates a spendable **Baton Output** at `vout[1]` (`>= 546` satoshis, P2TR or P2WPKH controlled by the catalog operator; the operator MAY rotate to a fresh address on every transaction).
2. **Baton Spend Rule:** Every subsequent anchor `Sequence N` (`N > 0`, without `baton_reset`) MUST spend `Tx[N-1].vout[1]` at `vin[0]` (`tx.vin[0].prev_txid == prev_verified_tip.txid` and `tx.vin[0].prev_vout == 1`).
3. **Deterministic Explorer Verification State Machine:** Given the previous verified tip `{ txid, sequence }` for `Namespace Tag` (or `null` if unseen), any chain monitor classifies an incoming anchor into one of four states with **zero off-chain requests**:
   - `"genesis_baton"` — `previousVerifiedTip == null` and `sequence == 0` (establishes the namespace's initial `vout[1]` baton).
   - `"baton_verified"` — `previousVerifiedTip != null`, `sequence == previousVerifiedTip.sequence + 1`, `vin[0].prev_txid == previousVerifiedTip.txid`, and `vin[0].prev_vout == 1`.
   - `"baton_reset_claim"` — `Flags Bit 3 (0x08)` is set (used if an operator rotates or loses their hot Bitcoin fee wallet; full OAP indexers promote the new baton line only after verifying the off-chain `.oap.cbor` checkpoint's unchanged post-quantum `ml-dsa-65` / `slh-dsa-sha2-128s` authority signature).
   - `"unverified_spoof"` — Fails the `vin[0] -> Tx[N-1].vout[1]` spend rule without `baton_reset`; segregated from the canonical namespace feed.

### 3.2 Tier 2 — Recursive 32-Byte `Commitment Digest` ($D_N$)

Bytes `24..55` commit recursively to the entire history of the catalog using hash function $H$ (`blake3` when `Root Hash Alg == 0x01`):

$$D_N = H\big(\text{"OAP-CHK-COMMIT-v0.5\x00"} \parallel \text{ns}_{8} \parallel \text{u32be}(\text{seq}_N) \parallel D_{N-1} \parallel \text{prev\_chain\_txid}_{32} \parallel \text{catalog\_super\_root}_N \parallel \text{delta\_bundle\_hash}_N\big)$$

- On genesis (`seq == 0`), $D_{-1}$ and $\text{prev\_chain\_txid}_{32}$ are each 32 zero bytes (`0x00 * 32`), and for `Mode 0x01`, `delta_bundle_hash` is the hash of the full consolidated `.oap.cbor` snapshot bundle.
- `prev_chain_txid` is encoded in standard 32-byte big-endian display hex byte order (matching standard hex-decoded `txid` strings) — implementations MUST document and test exact byte order against Conformance Vector `05-bitcoin-opreturn-baton`.
- Verifying **one** finalized Bitcoin `OP_RETURN` transaction (recommended finality threshold: **6 confirmations**) transitively authenticates every prior checkpoint and active manifest back to `Sequence 0`.

### 3.3 Tier 3 — Off-Chain Post-Quantum `.oap.cbor` Bundle

The off-chain `checkpoint` CBOR bundle served via `oap.http-sync@0.5` (or BitTorrent/Blossom) contains the full preimage (`prev_checkpoint_id`, `prev_chain_txid`, `catalog_super_root_blake3`, `catalog_super_root_sha3_256`, `delta_bundle_hash`) signed by the checkpoint authority's `ed25519` + `ml-dsa-65` / `slh-dsa-sha2-128s` keyset.

---

## 4. Recommended Checkpoint Cadence & Bounded Cold Recovery

Continuous public catalogs SHOULD operate on a dual-tier schedule:

1. **Weekly Incremental Anchor (`Mode 0x02`, every ~7 days / ~1,008 blocks):** Publishes a compact CBOR+Zstd delta of new/updated records since `N - 1` plus the updated cumulative `catalog_super_root`, spending the weekly `vout[1]` baton.
2. **Quarterly Full Snapshot (`Mode 0x01`, every ~12 weeks, or per modified `pub-prefix` shard):** Publishes a consolidated full snapshot baseline.
3. **Bounded Recovery Guarantee:** Reconstructing complete verified catalog state from bare metal requires downloading **at most 1 Full Snapshot (`0x01`) + $\le 11$ Weekly Incremental Bundles (`0x02`)**, verified against the latest finalized Bitcoin `Commitment Digest`.
4. **Payload Batch Mode (`Mode 0x03`):** Commits the `batch_merkle_root` of a Witness-Aggregated batch (`oap.core@0.5` Section 7.4), keeping per-item PQ-authenticated archival payloads at ~280–380 bytes per record.

---

## 5. Conformance Test Vectors

Implementations of `oap.bitcoin-opreturn@0.5` MUST verify:
1. `Seq #0` 68-byte anchor (`56 B` header + `12 B` `"nostrface.co"` slug) classified as `"genesis_baton"`.
2. `Seq #1` spending `Tx[0].vout[1]` at `vin[0]` with matching recursive $D_1$, classified as `"baton_verified"`.
3. Third-party `Seq #1` with matching `Namespace Tag` but spending an unrelated UTXO at `vin[0]`, rejected as `"unverified_spoof"`.
4. Operator wallet-recovery `Seq #2` with `Flags Bit 3 (0x08)` set, classified as `"baton_reset_claim"` pending PQ CBOR signature validation.
