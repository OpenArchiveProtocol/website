# OAP v0.6 — Distribution and recovery

**Profile ID:** `oap.core@0.6`  
**Status:** Working Draft · v0.6-draft.2

This Working Draft extends the v0.5 core. Read the two together. All v0.5 rules remain in force except the changes listed here. No migration or Bitcoin genesis is assumed.

## 1. Version boundaries

| Surface | v0.6 rule |
| --- | --- |
| Capability declarations | Advertise `oap.core@0.6` only after implementing these changes. List each supported transport separately. |
| Signed objects | Retain `oap_version: "0.5"` and the v0.5 record schemas. Never rewrite a signed record during import. |
| Hashes and signatures | Keep all existing domain separators, keyset derivations, canonical encodings and byte order. |
| Discovery | `oap.http-sync@0.6` adds a capability endpoint. Keep v0.5 available separately during migration. |
| Bitcoin | `oap.bitcoin-opreturn@0.6` introduces a distinct envelope for recovery. Historical anchors retain their original interpretation. |

A profile version describes an interface. A record version selects the bytes to verify. A transport upgrade alone MUST NOT cause a publisher to re-sign or a client to derive a new content ID.

## 2. What identifies a release?

For a blob, hash the exact file bytes using the algorithm named by the OAP ID. For a tree, reproduce the v0.5 ordered entries and Merkle root. Matching a file digest does not establish a tree root. A changed path can change that root.

A URL, CID or torrent infohash identifies a retrieval method or representation. An indexer MUST NOT substitute it for a content ID. A mirror MAY announce another endpoint in a new signed location without modifying the manifest.

## 3. Verification and availability

Clients MUST track record authenticity, availability and byte verification separately. Verify the announcer signature before selecting a location, reject any location whose `expires_at` is in the past, and require `expires_at` whenever `pinned: true` is asserted. A mirror signature says who made the offer. Resolve publisher authority from the manifest and its key history.

1. Resolve a supported endpoint. Unknown optional fields remain part of the signed bytes.
2. Obtain the selected object, bound resource use and reject paths escaping the target directory.
3. Independently compute the requested OAP ID. On mismatch discard the candidate and try another mirror.
4. Mark only the bytes or proven slice actually checked. Never infer current availability from a checkpoint.

A client that only verifies a record can report its signature status. It MUST NOT report the underlying files as locally verified.

## 4. Profile registry

New optional profiles are `oap.ipfs@1.0` and `oap.https@1.0`. Existing Nostr 1.0, BitTorrent canonical 1.1, Blossom 1.0, AI models 0.5 and library 0.5 retain their identifiers and v0.5 record dependencies. NostrFace 0.1 combines profiles as an application convention. Independent explorers can implement only the Bitcoin observer rules.

## 5. Release candidate criteria

Before a release candidate, compare at least two independent decoders, replay v0.5 fixtures unchanged, exercise interrupted mirror downloads and restore a catalog without its original relay. A draft locator alone does not demonstrate recovery.

## 6. Canonical BitTorrent piece length

For v0.6 producers using `oap.bt-canonical@1.1`, this replaces the approximate range in the historical BitTorrent profile §2, item 3. Let S be the sum of real file lengths in bytes after exclusions, before virtual padding. Select the piece length P in bytes using exact integer comparisons.

```text
P = 262144
while P < 67108864 and S > 2000 * P:
    P = 2 * P
while P < 268435456 and S > 57000 * P:
    P = 2 * P
return P
```

Equality keeps the smaller size. Even one byte over a threshold triggers the next step unless capped. The maximum is 256 MiB. Do not round down S/P. Existing torrents retain their original piece size and identifiers when imported. Never repack an existing swarm to infer its ID.

## 7. Checkpoint bytes and compression

For v0.6, the following rules supersede the compression language in v0.5 core §9 and the full-bundle hash wording in v0.5 anchoring §3.2.

1. Emit `records` in topological dependency order (`keyset` $\rightarrow$ detached `tree` $\rightarrow$ `manifest` $\rightarrow$ `event` $\rightarrow$ `location`) so restoring nodes can verify in a single pass. Encode the inner map containing exactly `mode`, `oap_version` (the string `0.5`), `records` and `sequence` using Core Deterministic CBOR, preserving that exact record order. Hash those inner CBOR bytes with BLAKE3 for `header.delta_bundle_blake3`, and with the envelope's selected hash algorithm $H$ (`blake3`, `sha256` or `sha3-256`) for the 32-byte payload input $B_N$ to the recursive commitment.
2. Assemble the signed `header`, contiguous authority `keysets`, `records` and any intervening `transitions` into the outer deterministic CBOR file `checkpoint.oap.cbor` defined in Bitcoin recovery §3. The canonical file is uncompressed. Use these file bytes for BitTorrent packing and IPFS import. The BTIH hashes the encoded torrent info dictionary.
3. A transport MAY apply Zstandard framing only when its binding permits it and the recipient explicitly accepts it. A receiver MUST enforce a decoded size limit and recover the exact original bytes before checking the file. Compressed bytes MUST NOT enter the checkpoint digest or canonical torrent. The HTTPS mirror profile requires identity encoding.

## 8. Open issues

This snapshot does not freeze the wire format or authorize production genesis.

- **Autonomous recovery proof.** Exercise all four anchor modes, key rotation, corrupt mirrors, missing checkpoints and chain reorganizations end-to-end against an imported NostrFace catalog with the original relay shut down.
- **NostrFace cutover.** Test conflicting releases, missing digests, publisher upgrades and rollback against the legacy catalog before dual-publishing native records.
- **Cross-language verification.** Compare independent implementations (`oap-go`, TypeScript and Rust) across every piece-size boundary and commitment mode before tagging a release candidate.

## 9. Fixture scope

Run `python3 verify.py` in this directory. Fixtures cover mirror byte identity, all 22 piece-size transitions, the 252-byte hybrid info dictionary, envelope framing, and a 4-step recursive commitment chain exercising `full` (`0x01`), `batch` (`0x03`), `key_lifecycle` (`0x04`) and `incremental` (`0x02`) modes.
