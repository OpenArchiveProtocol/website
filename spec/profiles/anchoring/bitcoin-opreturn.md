# OAP Anchoring Profile: Self-Describing Bitcoin `OP_RETURN` & UTXO Baton Chaining

**Profile ID:** `oap.bitcoin-opreturn@0.6` (retaining `oap.bitcoin-opreturn@0.5` wire compatibility)  
**Requires:** `oap.core@0.5` (or standalone chain-explorer mode for raw block monitors)  
**Status:** Working Draft · `v0.6-draft.4`  
**Date:** `2026-12-18`  
**Author:** `@xbtoshi`

---

## 1. Scope

This profile specifies how OAP catalogs anchor periodic post-quantum signed `checkpoint` commitments, witness-aggregated payload batches, and keyset lifecycle rotations to Bitcoin using:

1. A **self-describing 56 to 80 byte `OP_RETURN` binary header** at `vout[0]` fitting inside standard 80-byte data-carrier relay rules (`"OAP\x06"` carrying `"BTIH"` + 20-byte BitTorrent v1 checkpoint locator on modes `0x01`/`0x02`, and `"OAP\x05"` historical ASCII slug format);
2. **Bitcoin UTXO Baton Chaining** (`Tx[N].vin[0]` spending `Tx[N-1].vout[1]`) keyed by `(network, trusted_genesis_txid)` providing consensus-enforced lineage continuity at **zero extra `OP_RETURN` byte cost**; and
3. A **32-byte recursive `Commitment Digest` ($D_N$)** over a 160-byte preimage locking the entire historical chain of checkpoints, batches, key rotations, and active catalog Super-Roots into any single confirmed Bitcoin transaction.

Chain-only monitors (such as `opreturn.xyz`) can implement wire decoding and UTXO baton tracking standalone with zero off-chain network fetches, exposing chain continuity separately from off-chain bundle verification.

---

## 2. Binary `OP_RETURN` Wire Layouts (`OAP\x06` & Historical `OAP\x05`)

Dispatch strictly by bytes `0..3`. Never reinterpret a `v0.5` ASCII slug as a `v0.6` binary locator.

```text
Byte Offset  Size     Field              Encoding & Permitted Values
-----------  -------  -----------------  ----------------------------------------------------------
0..3         4 B      Magic & Version    0x4F 0x41 0x50 0x06 ("OAP\x06") or 0x4F 0x41 0x50 0x05 ("OAP\x05")
4            1 B      Packet Mode        0x01 = Full Consolidated Checkpoint (80 B with BTIH in v0.6)
                                         0x02 = Incremental Checkpoint (80 B with BTIH in v0.6)
                                         0x03 = Payload Batch Root (56 B, no locator in v0.6)
                                         0x04 = Keyset Lifecycle Rotation (56 B, no locator in v0.6)
5            1 B      Catalog Domain     0x00 = Generic / Multi-Domain Catalog
                                         0x01 = AI Models & Datasets
                                         0x02 = Books, Periodicals & Digital Libraries
                                         0x03 = Academic Papers & Scientific Data
                                         0x04 = Software, Source Code & Packages
                                         0x05 = Audio, Video & Cultural Media
                                         0x06..0x7F = Reserved Standard Domains
                                         0x80..0xFF = Application-Specific Custom Domains
6..13        8 B      Namespace Tag      First 8 bytes (64 bits) of BLAKE3("oap-ns:" || namespace_uri)
                                         (e.g., BLAKE3("oap-ns:nostrface.co")[0..8] = c1930f20a2b661dd)
14..17       4 B      Sequence (u32 BE)  Unsigned 32-bit big-endian sequence number (0, 1, 2, ...)
18..21       4 B      Item Count (u32 BE)Unsigned 32-bit big-endian count (saturates at 0xFFFFFFFF):
                                         - Mode 0x01: Active catalog object count
                                         - Mode 0x02 / 0x03: Delta / batch records count
                                         - Mode 0x04: min(signed_keyset.sequence, 0xFFFFFFFF)
22           1 B      Hash Selector H    0x01 = blake3 (default), 0x02 = sha256, 0x03 = sha3-256
23           1 B      Flags              Bit 0 (0x01): pq_signed (header claim until bundle verified)
                                         Bit 1 (0x02): v0.6 has_locator | v0.5 has_slug_hint
                                         Bit 2 (0x04): sharded_super_root
                                         Bit 3 (0x08): baton_reset (claim until authority verified)
                                         Bits 4..7:    Reserved (MUST be 0)
24..55       32 B     Commitment Digest  32-byte recursive Commitment Digest D_N under selector H
56..79       24 B     v0.6 Tail (0x01/02)56..59: ASCII "BTIH" (0x42 0x54 0x49 0x48)
                                         60..79: Raw 20-byte BitTorrent v1 infohash (big-endian display order)
56..N (<=79) 0..24 B  v0.5 Tail          Optional ASCII slug ^[a-zA-Z0-9.\-_/]{1,24}$ when Bit 1 == 1
```

In `OAP\x06`, modes `0x01` and `0x02` MUST set Flags Bit 1 and measure exactly 80 bytes (`83`-byte `OP_RETURN OP_PUSHDATA1 0x50 <80B>` `scriptPubKey`, matching Bitcoin Core's historical `-datacarriersize=83` standardness ceiling); modes `0x03` and `0x04` MUST clear Flags Bit 1 and measure exactly 56 bytes. Any other length, mode, hash selector, non-zero reserved flag bit, or unknown locator tag MUST be rejected.

---

## 3. UTXO Baton Lineage, Relay/Fee Policy, Byte Order & `baton_reset`

### 3.1 Consensus-Enforced UTXO Baton Chaining & Confirmed-Only Policy

```text
Bitcoin Tx #(N-1) [Seq N-1]                    Bitcoin Tx #N [Seq N]
Inputs:                                        Inputs:
  vin[0]: Spends Tx #(N-2) vout[1]               vin[0]: Spends Tx #(N-1) vout[1]  <-- UTXO Baton!
Outputs:                                       Outputs:
  vout[0]: OP_RETURN ("OAP\x06", Seq N-1, D_N-1) vout[0]: OP_RETURN ("OAP\x06", Seq N, D_N)
  vout[1]: Baton UTXO (>= 546 sats) -----------> vout[1]: Next Baton UTXO (>= 546 sats)
  vout[2]: Optional Change (CPFP hook)           vout[2]: Optional Change (CPFP hook)
```

1. **Trusted-Genesis Lineage Identity:** Observers and recovery nodes MUST track lineages by `(network, trusted_genesis_txid)` paired with a pinned `TrustedAuthorityID` (whose `sequence == 0` Genesis Keyset MUST derive `TrustedAuthorityID` per `core.md` §5.2), never by the 8-byte `Namespace Tag` alone. Unfamiliar `sequence == 0` transactions are `"candidate_genesis"` entries and MUST NOT expose automatic recovery magnet links until trusted.
2. **Confirmed-Only Progression:** Unconfirmed (`0-conf`) mempool transactions MUST NEVER advance a verified catalog recovery tip. Routine baton spends require `>= 1` block confirmation (`>= 3..6` RECOMMENDED); `baton_reset` claims require `>= 6` confirmations.
3. **BIP-125 RBF, `vout[2]` CPFP & Relay Policy:** Broadcasters SHOULD signal BIP-125 opt-in RBF and place non-baton change at `vout[2]`. Publishers MUST NOT sign or broadcast `sequence + 1` until `sequence` confirms (as RBF changes `txid` and invalidates `prev_chain_txid` in $D_{N+1}$); urgent fee bumps without changing `txid` MUST spend `vout[2]` via CPFP rather than `vout[1]`. If a local node configures `-datacarriersize < 83`, broadcasters SHOULD relay via standard-policy peers without truncating the 80-byte payload.

### 3.2 Exact 160-Byte Commitment Preimage & `prev_chain_txid` Byte Order

Every anchor at sequence $N$ computes its 32-byte recursive commitment under byte 22's hash selector $H$:

$$D_N = H\big(\text{"OAP-CHK-COMMIT-v0.5\x00"} \parallel \text{ns}_{8} \parallel \text{u32be}(\text{seq}_N) \parallel D_{N-1} \parallel \text{prev\_chain\_txid}_{32} \parallel R_N \parallel B_N\big)$$

- **Genesis (`seq == 0`):** $D_{-1}$ and $\text{prev\_chain\_txid}_{32}$ are 32 zero bytes (`0x00 * 32`).
- **`prev_chain_txid` Byte Order (Display Big-Endian vs. Wire Little-Endian):** $\text{prev\_chain\_txid}_{32}$ is ALWAYS the **32-byte big-endian human display hex decoding** of the preceding baton transaction's `txid` (i.e., `hex.DecodeString(txid_hex)`—the **reverse** of Bitcoin's internal little-endian 32-byte outpoint hash inside raw transaction `vin[0]`, treated strictly as unsigned bytes `0x00..0xFF`). Implementations parsing raw blocks MUST reverse the 32 raw `vin[0]` outpoint bytes to standard display `txid` order before comparing or hashing $\text{prev\_chain\_txid}_{32}$, verified against `spec/vectors/v0.5/04-bitcoin-opreturn-baton/vectors.json` and `spec/drafts/v0.6/vectors.json` (including high-bit `>= 0x80` `txid` bytes).
- **Per-Mode $(R_N, B_N)$ Inputs:**
  - `0x01` (`full`) & `0x02` (`incremental`): $R_N$ is the Catalog Super-Root under $H$; $B_N = H(\text{CoreDetCBOR}(\{\text{"mode"},\text{"oap\_version":"0.5"},\text{"records"},\text{"sequence"}\}))$.
  - `0x03` (`batch`): $R_N$ is the cumulative Catalog Super-Root under $H$ after applying `batch_records`; $B_N = H(\text{CoreDetCBOR}(\{\text{"mode":"batch"},\text{"oap\_version":"0.5"},\text{"records"},\text{"sequence"}\}))$.
  - `0x04` (`key_lifecycle`): `item_count = min(signed_keyset.sequence, 0xFFFFFFFF)`; $R_N = R_{N-1}$ (unchanged active Catalog Super-Root under $H$ prior to inserting the rotated keyset, enabling air-gapped cold SLH-DSA rotation without holding the catalog DB); $B_N = H(\text{"OAP-KEYSET-v0.5\x00"} \parallel \text{JCS}(\text{signed\_keyset}))$.

### 3.3 Deterministic `baton_reset` (`Flags Bit 3`) Finality & Collision Tie-Breaking

If an operator loses or rotates their hot Bitcoin fee wallet, they MAY broadcast an anchor at `sequence == prev_tip.sequence + 1` with `Flags Bit 3 (0x08)` (`baton_reset`) set without spending `Tx[N-1].vout[1]`:

1. **Cryptographic Authority Gate:** A `baton_reset` claim NEVER advances a canonical catalog tip on chain flags alone. The restoring node MUST fetch the off-chain `checkpoint.oap.cbor` bundle, verify unbroken signature continuity from the lineage's pinned `TrustedAuthorityID` keyset history, and verify that the recomputed $D_N$ matches bytes `24..55`. Unauthorized resets are discarded as spoofs.
2. **Finality Window & Competing Reset Tie-Breaking:** `baton_reset` transactions remain provisional until **6 block confirmations** (and roll back automatically on chain reorganization). If two or more cryptographically valid `baton_reset` transactions compete for the same `(lineage, sequence)` on the active chain:
   - **Rule 1 (Cold SLH-DSA Recovery Precedence):** A reset whose checkpoint authority keyset was rotated via a valid cold `slh-dsa-sha2-128s` recovery reveal (`core.md` §8.2 mechanical lowest-base-sequence rule) unconditionally overrides any reset signed by a superseded hot keyset or higher-base-sequence rotation.
   - **Rule 2 (Canonical Chain Ordering):** At equal authority keyset precedence (including competing cold reveals at identical `base_keyset_sequence` $S$), the reset confirmed at the **lowest `block_height`** wins; if confirmed inside the **same block**, the reset with the **lowest transaction index (`tx_index`)** within that block wins deterministically.

---

## 4. Bounded Autonomous Recovery, Locator Security & Release Gate

1. **SHA-1 `BTIH` Collision Bound & DHT Privacy:** The 20-byte SHA-1 `BTIH` tail is strictly an untrusted discovery hint. A chosen-prefix SHA-1 collision can cause at most wasted swarm bandwidth (mitigated by bounded `info` checks and automatic failover to HTTPS / IPFS CARv1 mirrors) and can never forge a checkpoint accepted by 256-bit `BLAKE3` + `SHA3-256` verification. Clients requiring query privacy SHOULD prefer HTTPS/IPFS mirrors or route BitTorrent DHT lookups over Tor/VPN.
2. **Bounded Snapshot Window:** Continuous catalogs publish at most **11 incremental checkpoints (`0x02`)** after each full snapshot (`0x01`). Restoring nodes MUST fail closed if more than 11 incremental bundles are required without a new full snapshot or if any required checkpoint bundle is unavailable across all mirrors.
3. **Mandatory End-to-End Recovery Release Gate:** Prior to `v1.0` specification freeze, at least two independently authored implementations MUST pass an automated end-to-end recovery test that shuts down the original website, database, and relay, traces a Bitcoin anchor lineage from `genesis_txid`, discards corrupt mirrors, and reconstructs bit-for-bit identical BLAKE3 and SHA3-256 Catalog Super-Roots on an independent node.
