<img src="./.github/heading.svg" alt="Open Archive Protocol" width="100%">

# Protocol specification

> **OAP is a general-purpose decentralized publication, discovery, and preservation protocol — not a library protocol or an AI-model distribution protocol.**

- **Domain-neutral core:** `core.md` defines identity, canonical serialization, signatures, references, lifecycle events, verification, and portable checkpoints without assuming what the content represents.
- **No privileged content category:** Digital libraries (`oap.library`) and AI models (`oap.ai-models`) are peer domain profiles demonstrating that one core serves distinct verticals without privileging any domain.
- **Decoupled axes:** Content domain, discovery transport, byte distribution, and durable anchoring are strictly orthogonal and independently replaceable.
- **Profile Guardrails:** Every profile MUST obey *Extend, Never Redefine*, *Explicit Profile Declaration*, and *Graceful Ignore*.

[Working draft](drafts/v0.6/core.md) · [Open issues](drafts/v0.6/core.md#8-open-issues-before-v10-freeze) · [Record schemas](schemas/v0.5) · [v0.5 vectors](vectors/v0.5) · [v0.6 fixtures](drafts/v0.6/vectors.json)

Run the offline conformance verifiers with Python 3 and Node.js:

```sh
python3 drafts/v0.6/verify.py
node drafts/v0.6/verify.mjs
```

The [specification license](LICENSE) offers a choice of CC0-1.0 or OWFa-1.0.

## Explicit Three-Tier Versioning Model

To prevent drift across core records, pluggable profiles, and software implementations, OAP separates three orthogonal version tiers:

| Version Tier | Meaning | Example |
| :--- | :--- | :--- |
| **Core Record Version** | Signed JSON/CBOR wire schema, deterministic ID derivation, and cryptographic domain separators (`-v0.5\x00`) | `oap_version: "0.5"` (`oap.core@0.5` record schema, unchanged across v0.6 profiles) |
| **Profile Interface Version** | Transport, discovery, distribution, anchoring, or capability-bundle contract | `oap.core@0.6`, `oap.nostr@1.0`, `oap.http-sync@0.6`, `oap.bitcoin-opreturn@0.6`, `oap.ipfs@1.0`, `oap.https@1.0` |
| **Adapter / Implementation Version** | Software release or ecosystem migration convention implementing one or more profiles | `oap-go v0.6.0-draft.4`, `oap.nostrface@0.1` |

`oap.core@0.5` identifies the signed JSON/CBOR wire record schema (`"oap_version": "0.5"`), whereas `oap.core@0.6` is the capability identifier advertised on `GET /node` by implementations supporting the `v0.6` safe-integer, piece-ladder, and uncompressed `checkpoint.oap.cbor` profile suite. A transport or profile upgrade MUST NOT force publishers to re-sign existing `oap_version: "0.5"` records or alter any `oap:blob` / `oap:tree` content identifier.

## Current Working Draft · v0.6-draft.4

This snapshot tightens mechanical lowest-base-sequence cold-recovery precedence, Trusted-Genesis / TOFU pinning, 80-byte `OP_RETURN` confirmed-only & RBF/CPFP baton rules, SHA-1 `BTIH` DoS/privacy bounds, `http-sync` selective-filter prerequisite closure, and Nostr `["mode", ...]` tag hygiene while preserving `oap_version: "0.5"` signed records, schemas, and cryptographic domain separators unchanged.

- [Core v0.6 rules, exact piece lengths & uncompressed checkpoint CBOR](drafts/v0.6/core.md)
- [IPFS distribution & single-root CARv1 checkpoint transport](drafts/v0.6/ipfs.md)
- [HTTPS mirrors & RFC 9110 strong-ETag resumable downloads](drafts/v0.6/https.md)
- [HTTP discovery, version negotiation & catalog federation](drafts/v0.6/http-sync.md)
- [Bitcoin OP_RETURN v0.6 recovery, 4-mode preimages & baton-reset tie-breaking](drafts/v0.6/bitcoin.md)
- [NostrFace onboarding convention (`Kind 3420` & `Kind 33420`)](drafts/v0.6/nostrface.md)
- [Distribution, commitment chain, cold-recovery & negative conformance fixtures](drafts/v0.6/vectors.json)

## Repository Layout & Historical Baseline (`v0.5`)

The frozen `v0.5` baseline is preserved at commit `2635a9c`. Current specifications and profiles are organized modularly:

```text
spec/
├── README.md                        # Guiding principle, 3-tier versioning, and profile registry
├── core.md                          # Domain-neutral core (IDs, strict JCS/CBOR, hybrid PQ sigs, lifecycle, threat model)
├── schemas/
│   └── v0.5/                        # Core JSON Schemas (enforcing [0, 2^53 - 1] safe integer bounds)
├── vectors/
│   └── v0.5/                        # Positive and negative conformance vector suites (01..05)
├── drafts/
│   └── v0.6/                        # v0.6-draft.4 distribution, federation, recovery & dual-language verifiers
└── profiles/                        # Optional, independently versioned pluggable profile RFCs
    ├── discovery/
    │   ├── nostr.md                 # Kind 3420 (regular), Kind 33420 (locations), PQ upgrade & legacy Kind 13420/2003
    │   └── http-sync.md             # /.well-known/open-archive/ NDJSON delta-sync & catalog federation
    ├── distribution/
    │   ├── bittorrent-canonical.md  # Canonical Packing Standard v1.1 single-pass alignment & exact piece ladder
    │   └── blossom.md               # BUD-01 / BUD-02 content-addressed blobs & kind:10063 mirrors
    ├── anchoring/
    │   └── bitcoin-opreturn.md      # 56-80B OP_RETURN header, vout[1] UTXO baton & recursive Commitment Digest
    └── domains/
        ├── ai-models.md             # AI model/dataset metadata, provenance, quantization slices & lineage
        └── library.md               # Books, periodicals & papers (ISBN/DOI/MARC/OPF, editions, translations)
```

## Three Guardrails for Pluggable Profiles

1. **Extend, Never Redefine:** A profile MAY define transport bindings, anchoring envelopes, or namespaced metadata extensions (`metadata.extensions["<reverse-dns>"]`), but it MUST NOT alter how `content_id`, `publisher_id`, `manifest_id`, `event_id`, canonical JCS bytes, or cryptographic signatures are computed in `core.md`.
2. **Explicit Profile Declaration:** Every conforming indexer, sync endpoint, or checkpoint bundle declares the exact profile identifiers and versions it implements (for example: `["oap.core@0.6", "oap.nostr@1.0", "oap.http-sync@0.6", "oap.bt-canonical@1.1"]`).
3. **Graceful Ignore:** Any generic OAP indexer MUST be able to parse, cryptographically verify, and store any valid `core.md` record even if it does not load or understand the sender's optional domain, discovery, distribution, or anchoring profiles.

## Standard Profile Registry

| Profile ID | Document Path | Scope | Status |
| :--- | :--- | :--- | :--- |
| `oap.core@0.5` / `@0.6` | `core.md`, `drafts/v0.6/core.md` | Content IDs (`blob`/`tree`), `keyset`, strict `[-(2^53-1), 2^53-1]` JCS, schema-free Deterministic CBOR, hybrid PQ & bridge signatures, mechanical cold-recovery lifecycle, threat model, checkpoints | Working Draft · `v0.6-draft.4` |
| `oap.nostr@1.0` | `profiles/discovery/nostr.md` | Nostr **`Kind 3420`** (regular non-replaceable catalog records), **`Kind 33420`** (replaceable `location` heartbeats), `["mode", ...]` tag, PQ key-upgrade paths, legacy `Kind 13420` read-compat & NIP-35 `kind:2003` bridge | Working Draft · `v0.6-draft.4` |
| `oap.http-sync@0.6` | `drafts/v0.6/http-sync.md`, `profiles/discovery/http-sync.md` | `/.well-known/open-archive/v0.6/` capability negotiation, NDJSON topological delta-sync, bounded selective prerequisite closure, and uncompressed `.oap.cbor` bootstrap (optional `Content-Encoding: zstd`) | Working Draft · `v0.6-draft.4` |
| `oap.bt-canonical@1.1` | `profiles/distribution/bittorrent-canonical.md` | Canonical Packing Standard v1.1 hybrid v1+v2 torrents, exact `uint64` piece-length ladder, `btmh_pieces_root`, virtual BEP-47 `.pad` synthesis | Working Draft · `v0.6-draft.4` |
| `oap.ipfs@1.0` | `drafts/v0.6/ipfs.md` | Canonical lowercase base32 CIDv1 (`0x55`/`0x70`), `unixfs-v1-2025` exports, pin expiry rules, and single-root CARv1 checkpoint transport | Working Draft · `v0.6-draft.4` |
| `oap.https@1.0` | `drafts/v0.6/https.md` | HTTPS mirror path safety, identity encoding, and RFC 9110 strong-ETag `If-Range` resumable downloads | Working Draft · `v0.6-draft.4` |
| `oap.blossom@1.0` | `profiles/distribution/blossom.md` | Blossom (`BUD-01`/`BUD-02`) content-addressed SHA-256 blob & cover distribution | Working Draft |
| `oap.bitcoin-opreturn@0.6` | `drafts/v0.6/bitcoin.md`, `profiles/anchoring/bitcoin-opreturn.md` | 56–80 byte `"OAP\x06"` `OP_RETURN` envelope (`"BTIH"` + 20B infohash locator), confirmed-only & RBF/CPFP baton policy, 4-mode commitments, `(network, genesis_txid)` lineage, and `baton_reset` tie-breaking | Working Draft · `v0.6-draft.4` |
| `oap.ai-models@0.5` | `profiles/domains/ai-models.md` | AI weights, quantizations, LoRA adapters, datasets, upstream Git commit provenance, safety flags | Working Draft |
| `oap.library@0.5` | `profiles/domains/library.md` | Digital books, periodicals, academic papers, bibliographic identifiers (`isbn`, `doi`, `issn`), MARC/BibTeX/OPF | Working Draft |
| `oap.nostrface@0.1` | `drafts/v0.6/nostrface.md` | NostrFace dual-index migration convention (`kind:2003` trustless import + native `Kind 3420`/`33420` dual-emission + classical-to-PQ publisher upgrade) | Working Draft · `v0.6-draft.4` |

## Example Composable Deployments

- **Decentralized AI Model Index (NostrFace / OpenFace Node):**  
  `oap.core@0.6` + `oap.nostr@1.0` + `oap.http-sync@0.6` + `oap.bt-canonical@1.1` + `oap.ipfs@1.0` + `oap.https@1.0` + `oap.blossom@1.0` + `oap.bitcoin-opreturn@0.6` + `oap.ai-models@0.5`
- **University or Digital Book Library:**  
  `oap.core@0.6` + `oap.http-sync@0.6` + `oap.https@1.0` + `oap.library@0.5` *(zero P2P or blockchain dependencies required)*
- **Chain-Only Bitcoin Block Explorer (`opreturn.xyz`):**  
  `oap.bitcoin-opreturn@0.6` + `oap.bitcoin-opreturn@0.5` *(standalone raw block decoding and `(network, genesis_txid)` UTXO baton tracking with zero off-chain fetches)*

## Pre-1.0 Release Gates & Deferred Items

Before freezing `v1.0`:
1. **Core & Crypto Stability:** Frozen core schemas, formal NIP kind registration (`3420` & `33420`), explicit 3-tier versioning, mechanical cold-recovery precedence, and negative conformance vectors across JCS/CBOR, paths, keyset policy downgrades, and baton spoofs.
2. **Independently Authored Multi-Implementation Parity:** At least two independent implementations **authored by distinct teams/maintainers** exchanging and round-tripping byte-identical RFC 8785 JCS and RFC 8949 Core Deterministic CBOR records, plus external cryptographic review.
3. **End-to-End Autonomous Bitcoin Recovery:** Clean-room catalog reconstruction from a Bitcoin mainnet/regtest anchor + surviving BitTorrent/IPFS/HTTPS mirrors with the original website, database, and Nostr relay shut down.

Deferred outside the `v1.0` critical path:
- **`oApC` Visual PNG / QR Image Cards:** Reserved as an experimental carrier extension outside `oap.core`.
- **Falcon (`fn-dsa-512`):** Reserved algorithm identifier in the cryptographic registry; signature and keyset emission is forbidden prior to FIPS 206 finalization.
