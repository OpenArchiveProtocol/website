# OAP v0.6 — Distribution and recovery

**Profile ID:** `oap.core@0.6`  
**Status:** v0.6 proposal

This proposal extends the v0.5 core. Read the two together. All v0.5 rules remain in force except the changes listed here. The published Go examples target v0.5. No migration or Bitcoin genesis is assumed.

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

Clients MUST track record authenticity, availability and byte verification separately. Verify the announcer and expiration before selecting a location. A mirror signature says who made the offer. Resolve publisher authority from the manifest and its key history.

1. Resolve a supported endpoint. Unknown optional fields remain part of the signed bytes.
2. Obtain the selected object, bound resource use and reject paths escaping the target directory.
3. Independently compute the requested OAP ID. On mismatch discard the candidate and try another mirror.
4. Mark only the bytes or proven slice actually checked. Never infer current availability from a checkpoint.

A client that only verifies a record can report its signature status. It MUST NOT report the underlying files as locally verified.

## 4. Profile registry

New optional profiles are `oap.ipfs@1.0` and `oap.https@1.0`. Existing Nostr 1.0, BitTorrent canonical 1.1, Blossom 1.0, AI models 0.5 and library 0.5 retain their identifiers and v0.5 record dependencies. NostrFace 0.1 combines profiles as an application convention. Independent explorers can implement only the Bitcoin observer rules.

## 5. Release criteria

Before a release, compare at least two independent decoders, replay v0.5 fixtures unchanged, exercise interrupted mirror downloads and restore a catalog without its original relay. A draft locator alone does not demonstrate recovery.

## 6. Fixture scope

Run `python3 verify.py` in the draft directory. The mirror fixtures compare the same file with and without its trailing newline. Even a valid raw CID can identify the wrong file. The recovery fixtures use synthetic locator bytes to test header dispatch and framing only. They do not validate a checkpoint, a real swarm or a Bitcoin transaction.
