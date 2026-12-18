# OAP v0.6 — Distribution and recovery

**Profile ID:** `oap.core@0.6`  
**Status:** Working Draft · v0.6-draft.3

> **Guiding Principle:** OAP is a general-purpose decentralized publication, discovery, and preservation protocol — not a library protocol or an AI-model distribution protocol. Content domain, discovery transport, byte distribution, and durable ledger anchoring are strictly orthogonal and independently replaceable under *Extend, Never Redefine*, *Explicit Profile Declaration*, and *Graceful Ignore*.

This Working Draft extends the `v0.5` core record format (`oap_version: "0.5"`). All `v0.5` rules remain in force together with the clarifications and profile bindings below. No mandatory migration or mainnet Bitcoin genesis is implied prior to passing the pre-1.0 release gates.

## 1. Version boundaries

OAP separates three orthogonal version tiers so transport upgrades never invalidate signed records:

| Version Tier | Meaning | v0.6 Rule & Example |
| --- | --- | --- |
| **Core Record Version** | Signed JSON/CBOR wire schema, deterministic ID derivation, and `-v0.5\x00` domain separators | Retain `"oap_version": "0.5"` and existing record schemas. Never rewrite a signed record during import. |
| **Profile Interface Version** | Discovery, sync, distribution, anchoring, or domain contract | Advertise `oap.core@0.6`, `oap.http-sync@0.6`, `oap.bitcoin-opreturn@0.6`, `oap.ipfs@1.0`, `oap.https@1.0`, `oap.nostr@1.0` (`Kind 3420` & `Kind 33420`) only when implemented. |
| **Adapter / Implementation Version** | Software release or ecosystem migration convention | `oap-go v0.6.0-draft.3`, `oap.nostrface@0.1`. |

A profile version describes an interface. A core record version selects the bytes to verify. A transport upgrade alone MUST NOT cause a publisher to re-sign or a client to derive a new content ID.

## 2. What identifies a release?

For a blob, hash the exact file bytes using the algorithm named by the OAP ID. For a tree, reproduce the `v0.5` ordered entries and Merkle root. Matching a file digest does not establish a tree root. A changed path changes that root.

A URL, CID or torrent infohash identifies a retrieval method or representation. An indexer MUST NOT substitute it for a content ID. A mirror MAY announce another endpoint in a new signed `location` without modifying the `manifest`.

## 3. Verification and availability

Clients MUST track record authenticity, availability and byte verification separately. Verify the announcer signature before selecting a location, reject any location whose `expires_at` is in the past, and require `expires_at` whenever `pinned: true` is asserted. A mirror signature says who made the offer. Resolve publisher authority from the manifest and its key history.

1. Resolve a supported endpoint. Unknown optional fields remain part of the signed bytes.
2. Obtain the selected object, bound resource use and reject paths escaping the target directory.
3. Independently compute the requested OAP ID. On mismatch discard the candidate and try another mirror.
4. Mark only the bytes or proven slice actually checked. Never infer current availability from a checkpoint.

A client that only verifies a record can report its signature status. It MUST NOT report the underlying files as locally verified.

## 4. Profile registry

- **Discovery & Federation:** `oap.nostr@1.0` allocates NIP-01 regular **`Kind 3420`** (`1000..9999`, append-only across unmodified relays) as the normative kind for `keyset`, `manifest`, and `event` records, and addressable **`Kind 33420`** for replaceable `location` heartbeats (marking `Kind 13420` deprecated read-only compatibility). `oap.http-sync@0.6` adds version negotiation and multi-indexer catalog federation.
- **Distribution:** `oap.ipfs@1.0` and `oap.https@1.0` join `oap.bt-canonical@1.1` and `oap.blossom@1.0`.
- **Anchoring:** `oap.bitcoin-opreturn@0.6` (`OAP\x06` with 20-byte `BTIH` locator and 4-mode commitments).
- **Domains & Conventions:** `oap.ai-models@0.5` and `oap.library@0.5` remain peer optional domain profiles; `oap.nostrface@0.1` composes profiles as an application migration convention.

## 5. Canonical serialization and safe integer bounds

1. **Strict Safe Integer Cap (`[-(2^53 - 1), 2^53 - 1]`):** Every integer in an OAP Core JSON or Deterministic CBOR object MUST satisfy $-9007199254740991 \le n \le 9007199254740991$ (`0 <= n <= 9007199254740991` for unsigned fields, covering up to 8.19 PB with exact IEEE-754 parity across Go, Rust, Python, and TypeScript/JavaScript). Floating-point numbers (`1.0`, `1e5`), duplicate object keys, unpaired UTF-16 surrogates, and integers with $|n| > 9007199254740991$ MUST be rejected. Core numeric fields are never polymorphically string-encoded; domain extensions needing larger values MUST define explicit string fields.
2. **Schema-Free Deterministic CBOR (`application/oap+cbor`):** OAP maps the validated JSON data model 1-to-1 into RFC 8949 §4.2 Core Deterministic CBOR. All JSON strings (including hex `sig`, `pubkey`, and unknown extension strings) encode verbatim as UTF-8 CBOR text strings (`tstr`, major type 3)—never schema-dependent `bstr` coercion—so unknown profile extensions round-trip losslessly back to byte-identical RFC 8785 JCS. CBOR floats, tags, `bstr`, indefinite-length items, non-shortest integer lengths, and unsorted or duplicate map keys MUST be rejected on decode.
3. **Pre-1.0 Release Gates:** Before tagging a `v1.0` release candidate, at least two independent implementations MUST verify byte-identical JCS $\leftrightarrow$ Deterministic CBOR round-trips, pass all positive and negative conformance vectors, and complete an autonomous Bitcoin catalog recovery with the original website, database, and relay offline.

## 6. Canonical BitTorrent piece length

For `v0.6` producers using `oap.bt-canonical@1.1`, this replaces the approximate range in historical `v0.5` BitTorrent profile §2, item 3. Let $S$ be the sum of real file lengths in bytes after exclusions, before virtual padding. Select the piece length $P$ in bytes using exact integer comparisons.

```text
P = 262144
while P < 67108864 and S > 2000 * P:
    P = 2 * P
while P < 268435456 and S > 57000 * P:
    P = 2 * P
return P
```

Equality keeps the smaller size. Even one byte over a threshold triggers the next step unless capped. The maximum is 256 MiB. Do not round down $S/P$. Existing torrents retain their original piece size and identifiers when imported. Never repack an existing swarm to infer its ID.

## 7. Checkpoint bytes and compression

For `v0.6`, the following rules supersede the compression language in `v0.5` core §9 and the full-bundle hash wording in `v0.5` anchoring §3.2.

1. Emit `records` in topological dependency order (`keyset` $\rightarrow$ detached `tree` $\rightarrow$ `manifest` $\rightarrow$ `event` $\rightarrow$ `location`) so restoring nodes can verify in a single pass. Encode the inner map containing exactly `mode`, `oap_version` (the string `0.5`), `records` and `sequence` using Core Deterministic CBOR, preserving that exact record order. Hash those inner CBOR bytes with BLAKE3 for `header.delta_bundle_blake3`, and with the envelope's selected hash algorithm $H$ (`blake3`, `sha256` or `sha3-256`) for the 32-byte payload input $B_N$ to the recursive commitment.
2. Assemble the signed `header`, contiguous authority `keysets`, `records` and any intervening `transitions` into the outer deterministic CBOR file `checkpoint.oap.cbor` defined in Bitcoin recovery §3. The canonical file is uncompressed. Use these file bytes for BitTorrent packing and IPFS import. The BTIH hashes the encoded torrent info dictionary.
3. A transport MAY apply Zstandard framing only when its binding permits it and the recipient explicitly accepts it (`Accept-Encoding: zstd` on `oap.http-sync@0.6`). A receiver MUST enforce a decoded size limit and recover the exact original bytes before checking the file. Compressed bytes MUST NOT enter the checkpoint digest or canonical torrent. The HTTPS mirror profile (`oap.https@1.0`) requires identity encoding.

## 8. Open issues

This snapshot does not authorize mainnet Bitcoin genesis before the remaining integration gates pass.

- **Live NostrFace cutover E2E.** Exercise conflicting releases, compacted partial-file-list `kind:2003` events, native `Kind 3420` + `Kind 33420` dual-publishing, rollback to the legacy feed, and autonomous recovery from a live NostrFace catalog snapshot with the relay shut down.
- **Cross-language verification.** Verify byte-identical JCS $\leftrightarrow$ Core Deterministic CBOR round-trips, all 22 piece-size boundaries, 4-mode commitments, and negative rejection vectors across Go (`oap-go`), Python (`verify.py`), JavaScript (`verify.mjs`), and Rust (`nf-rs`) before freezing `v1.0`.

## 9. Fixture scope

Run `python3 drafts/v0.6/verify.py` and `node drafts/v0.6/verify.mjs` from the `spec` root. Offline verifiers check strict JCS & Core Deterministic CBOR round-trips and negative rejection vectors (`01-jcs-cbor`), unsafe path rejection (`02-packing-v1.1`), forbidden `fn-dsa-512` and policy-downgrade rejection (`03-crypto-keysets`), mirror byte identity, all 22 piece-size transitions, the 252-byte `oap-checkpoint` hybrid info dictionary, `OAP\x06` envelope framing, 4-mode recursive commitments, and deterministic `baton_reset` tie-breaking.
