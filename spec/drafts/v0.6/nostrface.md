# NostrFace onboarding convention

**Profile ID:** `oap.nostrface@0.1`  
**Status:** Working Draft · v0.6-draft.4

NostrFace is the first production ecosystem deployment of OAP. Starting in NostrFace `0.4` (`nf-go` `v0.2.0` and `nf-rs` `v0.2.0`), publishers and relays emit deterministic OAP Content IDs and dual-published native OAP records alongside legacy NIP-35 `kind:2003` torrents, `opreturn.xyz` decodes `OAP\x05` and `OAP\x06` Bitcoin baton lineages, and the `oap-ns:nostrface.co` mainnet Genesis checkpoint (`42bd3027ad25b733a5eb9f404e264d66ca4b5911358faa6c0bb581c83ff2588c`) anchors 4,980 catalog objects across BitTorrent v1+v2 and IPFS CARv1 mirrors.

## 1. Compose existing profiles

Use core 0.6 (`oap_version: "0.5"` wire records), Nostr 1.0, AI models 0.5 and canonical BitTorrent 1.1. Enable HTTP sync 0.6, IPFS 1.0, HTTPS 1.0 and Blossom 1.0 independently where supported. Bitcoin anchoring 0.6 is optional for individual publishers and active at the catalog-checkpoint tier. No application-specific rule changes the core ID algorithms.

## 2. Import without republishing

Verify the original NIP-01 event ID and Schnorr signature before mapping a kind 2003 event. Preserve the exact event, author, event ID, original infohashes, CIDs and file tags. Derive the classical witness publisher ID using the existing bridge. Keep the derived record distinguishable from a publisher-signed native OAP manifest.

| Evidence | Import result |
| --- | --- |
| Complete, valid file list with digests and sizes | Compute the OAP tree ID from the signed metadata. Local file verification remains separate. |
| Missing file hashes | Retain the event and torrent, list missing paths and leave the content ID unresolved. |
| Additional mirror evidence | Store its provenance separately. Never attribute supplemental hashes to the original signer. |
| Invalid signature or unsafe paths | Quarantine the candidate and leave the legacy catalog intact. |

## 3. Run both indexes and upgrade classical keys cleanly

Index events idempotently by event ID. Keep existing relay feeds, torrent names, infohashes and clients operational. When dual-emitting native `oap.nostr@1.0` records, emit catalog records (`manifest`, `keyset`, `event`) as NIP-01 regular **Kind `3420`** (`1000..9999` non-replaceable range, with `["mode", "inline"|"ref"]` and read-compatibility for `0.4`'s `["m", "inline"|"ref"]` alias) and parameterized replaceable `location` heartbeats as **Kind `33420`**; OAP-aware relays SHOULD continue accepting historical **Kind `13420`** catalog events without per-pubkey replacement. Compare publisher mappings, logical items, file counts and retrieval results across legacy and native indexes. Do not collapse conflicting releases based on display names. Retain a reversible mapping to the original events.

**Upgrading from Bridged `classical_witness` to `hybrid_required` Post-Quantum:**
A post-quantum signed catalog checkpoint timestamps a snapshot, but never replaces the publisher's own key policy. A Nostr publisher using a bridged `sequence == 0` (`created_at == 0`) `classical_witness` keyset MAY upgrade to native post-quantum signing via either path defined in `oap.nostr@1.0` §5.1:
1. **In-Place Policy Upgrade (Same `publisher_id`):** Sign a `sequence == 1` `keyset` upgrading `policy` from `"classical_witness"` to `"hybrid_required"` (adding `ml-dsa-65` + `next_recovery_commitments`), signed by the `sequence == 0` BIP-340 Schnorr key. Under Strict No-Downgrade (`core.md` §5.3), upward rotation permanently locks that `publisher_id` into post-quantum enforcement.
2. **Fresh Hybrid Genesis Identity (New `publisher_id`):** Establish a new `sequence == 0` `"hybrid_required"` genesis keyset and link releases via `relations: [{"rel": "migrated_from_publisher", "target_id": "oap-pub:blake3:<old>"}]` paired with a signed `supersede` event from the legacy `classical_witness` keyset.

## 4. Cutover and recovery verification

Replay all legacy fixtures, account for unresolved records, compare independent indexers (`oap-go`, `nf-go`, `nf-rs`, and the TypeScript catalog) and keep rollback to the legacy feed lossless. Periodically verify clean-room catalog restoration from the mainnet Genesis baton (`42bd3027ad25b733a5eb9f404e264d66ca4b5911358faa6c0bb581c83ff2588c`) and surviving BitTorrent / IPFS mirrors with the primary website and Nostr relay unreachable. `opreturn.xyz` indexes and decodes OAP baton lineages for explorer discovery, while recovery MUST remain possible using any independent Bitcoin node or chain observer.
