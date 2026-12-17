<img src="./.github/heading.svg" alt="Open Archive Protocol" width="100%">

# Protocol specification

The rules for identifying files, signing releases and verifying a catalog across independent archives. Start with the v0.6 changes, then consult the historical core for inherited record formats.

[Working draft](drafts/v0.6/core.md) · [Open issues](drafts/v0.6/core.md#8-open-issues) · [Record schemas](schemas/v0.5) · [Conformance fixtures](drafts/v0.6/vectors.json)

Run the draft checks offline with Python 3.

```sh
python3 drafts/v0.6/verify.py
```

The [specification license](LICENSE) offers a choice of CC0-1.0 or OWFa-1.0.

## Current Working Draft · v0.6-draft.2

This snapshot is for testing and review. The original core and profiles supply inherited rules. Existing signed records, schemas, test vectors and cryptographic domain separators stay unchanged.

- [IPFS](drafts/v0.6/ipfs.md) and [HTTPS](drafts/v0.6/https.md) distribution
- [HTTP discovery and sync](drafts/v0.6/http-sync.md)
- [Bitcoin recovery and explorer integration](drafts/v0.6/bitcoin.md)
- [NostrFace onboarding](drafts/v0.6/nostrface.md)
- [Distribution and recovery fixtures](drafts/v0.6/vectors.json)

## Historical Draft · v0.5

The following overview and registry describe the v0.5 baseline at commit `2635a9c`. For v0.6, apply the changes above.

Open Archive Protocol (OAP) separates its timeless cryptographic data model from transport-, chain-, and domain-specific conventions using an `nginx.conf`-style modular include architecture:

```text
spec/
├── README.md                        # Architecture overview, profile registry, and guardrails
├── core.md                          # Timeless core (IDs, JCS/CBOR, hybrid PQ sigs, lifecycle, checkpoints)
├── schemas/
│   └── v0.5/                        # Core JSON Schemas and conformance test vector layout
└── profiles/                        # Optional, independently versioned pluggable profile RFCs
    ├── discovery/
    │   ├── nostr.md                 # Kind 13420 / 33420 events and oap-ref pointers
    │   └── http-sync.md             # /.well-known/open-archive/v0.5/ NDJSON delta-sync & object API
    ├── distribution/
    │   ├── bittorrent-canonical.md  # Canonical Packing Standard v1.1 single-pass alignment
    │   └── blossom.md               # BUD-01 / BUD-02 content-addressed blobs & kind:10063 mirrors
    ├── anchoring/
    │   └── bitcoin-opreturn.md      # 56-80B "OAP\x05" header, vout[1] UTXO baton, recursive digest
    └── domains/
        ├── ai-models.md             # AI model/dataset metadata, provenance, quantization slices & lineage
        └── library.md               # Books, periodicals & papers (ISBN/DOI/MARC/OPF, editions, translations)
```

## Three Guardrails for Pluggable Profiles

1. **Extend, Never Redefine:** A profile MAY define transport bindings, anchoring envelopes, or namespaced metadata extensions (`metadata.extensions["<reverse-dns>"]`), but it MUST NOT alter how `content_id`, `publisher_id`, `manifest_id`, `event_id`, canonical JCS bytes, or cryptographic signatures are computed in `core.md`.
2. **Explicit Profile Declaration:** Every conforming indexer, sync endpoint, or checkpoint bundle declares the exact profile identifiers and versions it implements (for example: `["oap.core@0.5", "oap.nostr@1.0", "oap.bt-canonical@1.1"]`).
3. **Graceful Ignore:** Any generic OAP indexer MUST be able to parse, cryptographically verify, and store any valid `core.md` record even if it does not load or understand the sender's optional domain, discovery, distribution, or anchoring profiles.

## Standard Profile Registry

| Profile ID | Document Path | Scope | Status |
| :--- | :--- | :--- | :--- |
| `oap.core@0.5` | `core.md` | Content IDs (`blob`/`tree`), `keyset`, JCS/CBOR, hybrid PQ & classical bridge signatures, lifecycle, checkpoints | Working Draft |
| `oap.nostr@1.0` | `profiles/discovery/nostr.md` | Nostr `Kind 13420` (append-only records), `Kind 33420` (replaceable `location` heartbeats), `kind:2003` bridge | Working Draft |
| `oap.http-sync@0.5` | `profiles/discovery/http-sync.md` | HTTP `/.well-known/open-archive/v0.5/` NDJSON topological delta-sync, object resolver, checkpoint descriptors | Working Draft |
| `oap.bt-canonical@1.1` | `profiles/distribution/bittorrent-canonical.md` | Canonical Packing Standard v1.1 hybrid v1+v2 torrents, `btmh_pieces_root`, virtual BEP-47 `.pad` synthesis | Working Draft |
| `oap.blossom@1.0` | `profiles/distribution/blossom.md` | Blossom (`BUD-01`/`BUD-02`) content-addressed SHA-256 blob & cover distribution | Working Draft |
| `oap.bitcoin-opreturn@0.5` | `profiles/anchoring/bitcoin-opreturn.md` | 56–80 byte `"OAP\x05"` `OP_RETURN` wire header, `vout[1]` UTXO baton anti-spoofing, recursive `Commitment Digest` | Working Draft |
| `oap.ai-models@0.5` | `profiles/domains/ai-models.md` | AI weights, quantizations, LoRA adapters, datasets, upstream Git commit provenance, safety flags | Working Draft |
| `oap.library@0.5` | `profiles/domains/library.md` | Digital books, periodicals, academic papers, bibliographic identifiers (`isbn`, `doi`, `issn`), MARC/BibTeX/OPF | Working Draft |

## Example Composable Deployments

- **Decentralized AI Model Index (NostrFace / OpenFace Node):**  
  `oap.core@0.5` + `oap.nostr@1.0` + `oap.http-sync@0.5` + `oap.bt-canonical@1.1` + `oap.blossom@1.0` + `oap.bitcoin-opreturn@0.5` + `oap.ai-models@0.5`
- **University or Digital Book Library:**  
  `oap.core@0.5` + `oap.http-sync@0.5` + `oap.library@0.5` *(zero P2P or blockchain dependencies required)*
- **Chain-Only Bitcoin Block Explorer (`opreturn.xyz`):**  
  `oap.bitcoin-opreturn@0.5` *(standalone raw block decoding and UTXO baton verification with zero off-chain fetches)*

## Deferred / Out of v1.0 Critical Path

- **`oApC` Visual PNG / QR Image Cards:** Reserved as an experimental carrier extension outside `oap.core@0.5`.
- **Falcon (`fn-dsa-512`):** Reserved algorithm identifier in the cryptographic registry; signature emission is forbidden in `v0.5`.
