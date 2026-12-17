# NostrFace onboarding convention

**Profile ID:** `oap.nostrface@0.1`  
**Status:** Working Draft · v0.6-draft.2

NostrFace is the first proposed ecosystem adoption. This document describes a migration plan. The existing Go bridge validates legacy events. The full rollout and explorer integration remain proposed.

## 1. Compose existing profiles

Use core 0.6, Nostr 1.0, AI models 0.5 and canonical BitTorrent 1.1. Enable HTTP sync 0.6, IPFS 1.0, HTTPS 1.0 and Blossom 1.0 independently where supported. Bitcoin anchoring 0.6 is optional. No application-specific rule changes the core ID algorithms.

## 2. Import without republishing

Verify the original NIP-01 event ID and Schnorr signature before mapping a kind 2003 event. Preserve the exact event, author, event ID, original infohashes, CIDs and file tags. Derive the classical witness publisher ID using the existing bridge. Keep the derived record distinguishable from a publisher-signed native OAP manifest.

| Evidence | Import result |
| --- | --- |
| Complete, valid file list with digests and sizes | Compute the OAP tree ID from the signed metadata. Local file verification remains separate. |
| Missing file hashes | Retain the event and torrent, list missing paths and leave the content ID unresolved. |
| Additional mirror evidence | Store its provenance separately. Never attribute supplemental hashes to the original signer. |
| Invalid signature or unsafe paths | Quarantine the candidate and leave the legacy catalog intact. |

## 3. Run both indexes

Index events idempotently by event ID. Keep existing relay feeds, torrent names, infohashes and clients operational. When dual-emitting native `oap.nostr@1.0` records, emit append-only catalog records (`manifest`, `keyset`, `event`) as NIP-01 regular **Kind `3420`** (`1000..9999` range, so unmodified NIP-01 relays never collapse multiple releases per publisher key via `10000..19999` replacement) and parameterized replaceable `location` heartbeats as **Kind `33420`**; OAP-aware relays SHOULD continue accepting historical **Kind `13420`** catalog events without per-pubkey replacement. Compare publisher mappings, logical items, file counts and retrieval results before enabling native records. Do not collapse conflicting releases based on display names. Retain a reversible mapping to the original events.

A classical publisher can keep its key. A post-quantum signed checkpoint attests to the snapshot. It cannot replace the original publisher signature. Require independently authorized rotation for a stronger publisher policy.

## 4. Cutover criteria

Replay all legacy fixtures, account for unresolved records, compare independent indexers and exercise rollback to the legacy feed. Restore a test snapshot from surviving peers without the original website or relay before enabling production anchoring. opreturn.xyz may provide discovery, but recovery MUST remain possible using an independent chain observer.
