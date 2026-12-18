# Open Archive Protocol (OAP) — Core Specification

**Profile ID:** `oap.core@0.5`  
**Status:** Working Draft · `v0.6-draft.4`  
**Version:** `0.5` (Core Record Wire Version)  
**Date:** `2026-12-18`  
**Author:** `@xbtoshi`  
**Canonical Namespace:** `https://openarchiveprotocol.org`  
**Go Module Path:** `openarchiveprotocol.org/oap`  
**Normative Language:** The key words **MUST**, **MUST NOT**, **REQUIRED**, **SHALL**, **SHALL NOT**, **SHOULD**, **SHOULD NOT**, **RECOMMENDED**, **MAY**, and **OPTIONAL** in this document are to be interpreted as described in BCP 14 (RFC 2119, RFC 8174).

---

## 1. Abstract, Guiding Principle, and Versioning Model

> **Guiding Principle:** OAP is a general-purpose decentralized publication, discovery, and preservation protocol — not a library protocol or an AI-model distribution protocol.

Open Archive Protocol (OAP) is a domain-neutral, transport-agnostic, quantum-resilient standard for describing, publishing, discovering, indexing, verifying, and preserving digital artifacts and multi-file repositories across independently operated applications and infrastructure.

OAP strictly separates four orthogonal axes so no content category or transport is privileged:

1. **OAP Core (`oap.core@0.5`, this document):** Domain-neutral canonical data structures, single-file (`blob`) and directory (`tree`) cryptographic identifiers, strict integer-only RFC 8785 JCS and schema-free RFC 8949 Deterministic CBOR serialization, hybrid post-quantum and classical bridge keysets, lifecycle state machines, and portable catalog checkpoints.
2. **Pluggable Profiles (`profiles/*` and `drafts/v0.6/*`):** Independently versioned extension contracts across orthogonal axes:
   - *Content domains* (e.g., `oap.library@0.5`, `oap.ai-models@0.5` as peer vertical examples);
   - *Discovery & federation* (e.g., `oap.nostr@1.0`, `oap.http-sync@0.6`);
   - *Byte distribution* (e.g., `oap.bt-canonical@1.1`, `oap.ipfs@1.0`, `oap.https@1.0`, `oap.blossom@1.0`); and
   - *Durable ledger anchoring* (e.g., `oap.bitcoin-opreturn@0.6`).
3. **Applications & Migration Conventions:** End-user catalogs, institutional repositories, witnesses, block explorers, and migration conventions (such as `oap.nostrface@0.1`) composed by combining OAP Core with zero or more profiles.

Nostr, BitTorrent, Blossom, Bitcoin, Ethereum, IPFS, and specific HTTP topologies are never mandatory dependencies of OAP Core.

### 1.1 Explicit Three-Tier Versioning Model

All OAP specifications and implementations MUST distinguish three separate version concepts:

| Version Tier | Meaning | Example |
| :--- | :--- | :--- |
| **Core Record Version** | Signed JSON/CBOR wire schema, canonical ID derivation, and cryptographic domain separators (`-v0.5\x00`) | `"oap_version": "0.5"` (`oap.core@0.5` record schema) |
| **Profile Interface Version** | Discovery, sync, distribution, anchoring, or capability-bundle contract | `oap.core@0.6`, `oap.nostr@1.0`, `oap.http-sync@0.6`, `oap.bitcoin-opreturn@0.6` |
| **Adapter / Implementation Version** | Software release or ecosystem onboarding convention implementing one or more profiles | `oap-go v0.6.0-draft.4`, `oap.nostrface@0.1` |

**`oap.core@0.5` vs. `oap.core@0.6`:** `oap.core@0.5` names the immutable signed wire record format (`"oap_version": "0.5"` and `-v0.5\x00` domain separators defined in this document). `oap.core@0.6` (`drafts/v0.6/core.md`) is the profile capability token advertised on `GET /node` by implementations that enforce the `v0.6` safe-integer `[-(2^53-1), 2^53-1]` cap, exact `uint64` BitTorrent piece ladder, and uncompressed `checkpoint.oap.cbor` container rules over `oap_version: "0.5"` records. Upgrading a transport, sync, or anchoring profile interface MUST NOT change `"oap_version": "0.5"` inside signed records, alter `-v0.5\x00` cryptographic domain separators, or require publishers to re-sign existing manifests.

---

## 2. Goals, Non-Goals, and Profile Guardrails

### 2.1 Goals

- Define a stable, domain-neutral, versioned format for immutable catalog manifests covering both single files (`blob`) and multi-file directory hierarchies (`tree`).
- Define deterministic `FileTree` path validation, filtering, component-wise raw UTF-8 sorting, and binary Merkle hashing so single-pass directory walkers produce identical identities across operating systems and filesystems.
- Provide day-one quantum resistance via hybrid classical + NIST FIPS 204/205 post-quantum signatures (`ed25519` + `ml-dsa-65`, with cold `slh-dsa-sha2-128s` recovery commitments), while supporting explicit bridge verification tiers for existing `ed25519`, `secp256k1-schnorr`, and `sha256` archives.
- Separate immutable artifact metadata (`manifest`) from mutable mirror endpoints (`location`) and lifecycle transitions (`event`).
- Support lossless binary wire transport (`application/oap+cbor`), compact channel pointers (`oap-ref`), sub-tree `slices`, and post-quantum signed catalog `checkpoint` bundles.

### 2.2 Non-Goals

OAP Core does not:

- Host, store, or transmit the underlying artifact bytes.
- Embed raw binary media or Base64-encoded thumbnails inside core JSON metadata records.
- Attest to publisher honesty, content safety, or copyright/distribution licensing validity.
- Mandate any global search engine, central registry, account system, native token, blockchain, or P2P transport.

### 2.3 Normative Guardrails for Pluggable Profiles

All optional OAP profiles MUST obey three rules:

1. **Extend, Never Redefine:** A profile MAY define transport bindings, on-chain anchor layouts, or namespaced fields under `metadata.extensions` or `location.endpoints`, but MUST NOT alter `content_id`, `publisher_id`, `manifest_id`, `event_id`, `checkpoint_id`, canonical JCS byte generation, or signature verification defined in this specification.
2. **Explicit Profile Declaration:** Implementations exposing sync endpoints or publishing multi-profile bundles SHOULD advertise their active profile list using canonical `<id>@<version>` strings (e.g., `["oap.core@0.6", "oap.http-sync@0.6", "oap.library@0.5"]`).
3. **Graceful Ignore:** A conforming core parser or indexer MUST successfully parse, validate signatures on, and persist any valid `oap.core@0.5` record containing unrecognized `metadata.extensions`, `relations`, or `location` transport types, preserving unknown fields verbatim inside canonical JCS signing payloads and Deterministic CBOR containers.

---

## 3. Core Data Model

OAP defines seven distinct logical concepts that MUST NOT be conflated:

| Object | `type` Token | Mutability | Purpose |
| :--- | :--- | :--- | :--- |
| **Artifact** | *(raw bytes)* | Immutable | Underlying bytes of a single file (`blob`) or directory snapshot (`tree`). |
| **Publisher Keyset** | `"keyset"` | Append-only sequence | Self-authenticating declaration of signing keys, verification policy, and cold PQ recovery commitments. |
| **Detached File Tree** | `"tree"` | Immutable | Standalone content-addressed directory entry list (`oap-treeobj:...`) referenced when a tree is too large to inline. |
| **Content Manifest** | `"manifest"` | Immutable | Signed record binding a `content_id` (`blob` or `tree`) to core metadata, previews, slices, and lineage relations. |
| **Publication Event** | `"event"` | Append-only causal | Signed lifecycle transition (`publish`, `update`, `new_version`, `supersede`, `revoke`, `tombstone`, `rotate_keys`). |
| **Location Announcement** | `"location"` | Ephemeral / Replaceable | Signed advertisement by the publisher or any third-party mirror mapping a `content_id` to retrieval endpoints. |
| **Catalog Checkpoint** | `"checkpoint"` | Append-only sequence | Post-quantum signed incremental delta or consolidated full Merkle snapshot of catalog state. |

---

## 4. Content Identity: `blob`, `tree`, and Detached `oap-treeobj`

### 4.1 Content URI Grammar

```text
oap:blob:<alg>:<64-char-lowercase-hex-digest>
oap:tree:<alg>:<64-char-lowercase-hex-digest>
```

### 4.2 Tier-1 Hash Algorithms (`<alg>`)

Conforming implementations MUST support verifying all three Tier-1 hash algorithms:

- **`blake3` (RECOMMENDED Default for Native Releases):** High-throughput SIMD/tree hashing with 256-bit output and 128-bit post-quantum preimage resistance.
- **`sha256` (Permitted Tier-1 Primary Hash for Ecosystem Parity):** Enables existing archives with precomputed SHA-256 digests (Git-LFS, Hugging Face, Blossom, BitTorrent v2, institutional digital libraries) to emit valid `oap.core@0.5` manifests without re-downloading historical bytes.
- **`sha3-256` (Secondary Structural Diversity):** Required for dual-root checkpoint commitments and cold recovery key commitments to hedge against algebraic structural breaks in a single hash family.

Hex digests MUST be 64 lowercase ASCII hexadecimal characters (`[0-9a-f]{64}`). Uppercase hex MUST be rejected during strict validation.

### 4.3 Computing a Single-File `blob` Digest

When `content.kind == "blob"`, the digest is `H(raw_file_bytes)` over the exact file byte stream with no framing prefix.

### 4.4 Computing a Multi-File `tree` Digest

When `content.kind == "tree"`, the directory snapshot MUST be walked and hashed according to the following deterministic rules:

1. **Relative POSIX UTF-8 Paths (Zero Unicode Normalization):**
   - Paths MUST be valid UTF-8 strings using `/` (`0x2F`) as the directory separator.
   - Implementations MUST NOT apply Unicode normalization (neither NFC nor NFD); raw UTF-8 code unit sequences from the source filesystem entry names are preserved verbatim.
   - Paths MUST NOT start or end with `/`, MUST NOT contain empty segments (`//`), MUST NOT contain NUL bytes (`0x00`), and MUST NOT contain `.` or `..` path segments.
2. **Symlinks, Special Files, and Empty Directories:**
   - Symbolic links pointing to regular files or directories *strictly within* the logical root directory MUST be dereferenced and hashed as regular files/directories at the link's relative path.
   - Any symbolic link whose resolved target escapes the root directory, or forms a cycle, MUST cause directory packing to fail with an explicit error.
   - FIFOs, sockets, device nodes, and empty directories are omitted. Zero-byte regular files (`size == 0`) MUST be retained.
3. **Standard Exclusion List (`.gitattributes` Preserved):**
   - Directory traversal MUST exclude:
     - Directory names (at any depth): `.git`, `.pad`, `.huggingface`, `.cache`, `__pycache__`
     - Exact filenames (at any depth): `.DS_Store`, `Thumbs.db`, `desktop.ini`, `.env`
     - Filename patterns (at any depth): `.env.*`, `*.lock`, `*.tmp`, `*.part`, `*.partial`, `*.aria2`, `*.crdownload`
   - `.gitattributes` MUST NOT be excluded and MUST be hashed like any other regular file if present.
4. **Component-Wise Raw UTF-8 Byte Sorting:**
   - Each relative path is split on `/` into path components $[c_0, c_1, \dots, c_k]$.
   - Two paths $A$ and $B$ are compared component-by-component ($c_0$, then $c_1$, ...) using unsigned lexicographical byte comparison (`memcmp`) on the raw UTF-8 bytes of each component.
   - Note: Component-wise sorting differs from flat whole-string ASCII sorting (`'/'` is `0x2F` while `'.'` is `0x2E` and `'-'` is `0x2D`). Under component-wise comparison, `"a/b"` (`["a", "b"]`) sorts **before** `"a.txt"` (`["a.txt"]`) because `"a"` < `"a.txt"` at component index `0`.
   - Duplicate byte-identical paths MUST be rejected.
5. **Binary Merkle Tree Construction:**
   - Let $H$ be the chosen Tier-1 hash algorithm (`blake3`, `sha256`, or `sha3-256`), outputting 32 raw bytes.
   - For each sorted file entry $i \in [0, n-1]$ with UTF-8 path $\text{path}_i$, unsigned base-10 ASCII byte length $\text{size}_i$ (e.g., `"0"`, `"477"` with no leading zeros), and 32-byte raw file digest $\text{file\_hash\_bytes}_i = H(\text{file\_bytes}_i)$:
     $$\text{leaf}_i = H\big(\text{"OAP-TREE-LEAF-v0.5\x00"} \parallel \text{utf8}(\text{path}_i) \parallel \text{"\x00"} \parallel \text{ascii\_dec}(\text{size}_i) \parallel \text{"\x00"} \parallel \text{file\_hash\_bytes}_i\big)$$
   - Internal nodes combine adjacent pairs at each level from left to right:
     $$\text{node} = H\big(\text{"OAP-TREE-NODE-v0.5\x00"} \parallel \text{left}_{32} \parallel \text{right}_{32}\big)$$
   - **Odd-Node Promotion:** If a tree level has an odd number of nodes ($2k + 1$), the trailing node at index $2k$ is promoted unchanged to the next level **without duplication** (preventing CVE-2012-2459 duplicate-leaf second-preimage ambiguity).
   - **Single-File & Empty Edge Cases:** If $n == 1$, $\text{root} = \text{leaf}_0$. An empty `tree` ($n == 0$) is invalid and MUST be rejected.

### 4.5 Inline vs. Detached File Trees (`oap-treeobj`) and `slices`

- **`tree_mode: "inline"`:** `content.entries` carries the complete sorted list of `{ "path", "size", "hash" }` objects inside the manifest (RECOMMENDED when `file_count <= 64`).
- **`tree_mode: "detached"`:** `content.entries` is omitted from the manifest; instead `content.tree_object_id` references a standalone `"type": "tree"` object identified by `oap-treeobj:blake3:<digest>` (the BLAKE3 hash of `"OAP-TREEOBJ-v0.5\x00" || jcs_bytes(tree_object)`), keeping discovery manifests under `8 KiB` even for 100,000-file repositories. Manifests using `"detached"` mode MAY include `content.preview_entries` (up to 32 notable entries, e.g., primary entrypoints or executable files requiring safety inspection).
- **Named Sub-Tree `slices`:** Manifests MAY declare `content.slices`—named subsets of `entries` matched by exact paths or directory prefixes (`include_paths`), recording `slice_id`, `file_count`, and `slice_size` so clients can fetch and verify partial subsets against the detached or inline `FileTree`.

---

## 5. Publisher Identity and Cryptography

### 5.1 Cryptographic Algorithm Registry (`v0.5`)

| Algorithm ID | Standard | Role | Key / Sig Bytes | `v0.5` Status |
| :--- | :--- | :--- | :--- | :--- |
| `blake3` | BLAKE3 (256-bit) | Default hash & ID digest | 32 B digest | **REQUIRED** |
| `sha256` | FIPS 180-4 | Tier-1 parity content hash | 32 B digest | **REQUIRED** |
| `sha3-256` | FIPS 202 | Dual-root & cold commitment hash | 32 B digest | **REQUIRED** |
| `ed25519` | RFC 8032 (strict / ZIP-215 clean) | Classical primary / hybrid leg | 32 B pub / 64 B sig | **REQUIRED** |
| `ml-dsa-65` | NIST FIPS 204 | Post-quantum primary / hybrid leg | 1,952 B pub / 3,309 B sig | **REQUIRED** |
| `slh-dsa-sha2-128s` | NIST FIPS 205 | Cold recovery & high-assurance PQ | 32 B pub / 7,856 B sig | **REQUIRED** |
| `secp256k1-schnorr` | BIP-340 (32-byte x-only pubkey) | Classical witness / Nostr bridge | 32 B pub / 64 B sig | **REQUIRED** |
| `fn-dsa-512` | Draft FIPS 206 (Falcon-512) | Reserved compact PQ | 897 B pub / ~666 B sig | **RESERVED (Emission Forbidden)** |

Implementations MUST enforce exact byte-length checks on all public keys and signatures before invoking cryptographic verification routines, and MUST reject any `keyset` or `signatures` entry declaring `"fn-dsa-512"`.

### 5.2 Publisher ID (`oap-pub`), Trusted Genesis, and TOFU Pinning

A publisher's permanent identifier is derived from their unsigned canonical Genesis Keyset Descriptor (`sequence == 0`, excluding top-level `"publisher_id"` and `"signatures"`):

$$\text{publisher\_id} = \text{"oap-pub:blake3:"} \parallel \text{hex}\big(\text{BLAKE3}(\text{"OAP-KEYSET-ID-v0.5\x00"} \parallel \text{jcs}(\text{unsigned\_genesis\_keyset}))\big)$$

On genesis (`sequence == 0`), the keyset's `"publisher_id"` field MUST equal this computed identifier, and `"signatures"` MUST satisfy the genesis keyset's declared `policy` (except deterministic unsigned bridged `classical_witness` genesis descriptors synthesized at `created_at == 0` under bridge profiles, whose authenticity is self-certified by `publisher_id` hash derivation and per-record witness signatures).

**Trusted-Genesis Binding & TOFU Pinning Rule:**
1. Verifiers MUST never accept or follow a keyset lineage whose `sequence == 0` Genesis Keyset Descriptor does not deterministically derive the expected `publisher_id`.
2. Cryptographic signature verification proves unbroken key continuity from a Genesis Keyset, not real-world organizational identity. Clients and followers MUST either pin expected `publisher_id` values (and checkpoint `authority_id` / `(network, genesis_txid)` tuples) out-of-band, or enforce explicit Trust-On-First-Use (TOFU) pinning per `logical_item_id` / `catalog_namespace` and surface an explicit publisher-mismatch error rather than silently switching a pinned stream to a different `publisher_id`.

### 5.3 Keyset Policies, Verification Tiers, and Strict No-Downgrade Rule

Every `keyset` declares one `policy`:

1. **`"hybrid_required"` (RECOMMENDED Default):** Every manifest, lifecycle event, or keyset rotation MUST carry valid signatures from **both** an active classical key (`ed25519` or `secp256k1-schnorr`) **and** an active post-quantum key (`ml-dsa-65` or `slh-dsa-sha2-128s`). Resulting records achieve verification tier `hybrid_pq`.
2. **`"pq_only"`:** Requires at least one active post-quantum signature (`ml-dsa-65` or `slh-dsa-sha2-128s`). Verification tier: `pq_native`.
3. **`"classical_witness"`:** Requires an active `ed25519` or `secp256k1-schnorr` signature. Designed for bridging existing classical witnesses and Nostr publishers without blocking onboarding. Verification tier: `classical_verified` (upgraded to `pq_checkpointed` once anchored inside a finalized PQ-signed `checkpoint`).
4. **`"classical_ephemeral"`:** Permitted **only** for signing replaceable `location` mirror announcements (`type == "location"`) and its own `keyset`. MUST NOT issue `manifest` or `event` records.

**Strict No-Downgrade Rule:** Once a `publisher_id` establishes or rotates into `"hybrid_required"` or `"pq_only"`, no subsequent `keyset` rotation (`sequence > prev.sequence`) MAY downgrade the policy to `"classical_witness"` or `"classical_ephemeral"`, even if validly signed by active keys. Any attempted downgrade MUST be rejected as invalid.

### 5.4 Pre-Committed Cold Post-Quantum Recovery (`next_recovery_commitments`)

A `keyset` SHOULD include `next_recovery_commitments`, committing to an unexposed offline `slh-dsa-sha2-128s` public key via dual hashes:

```json
"next_recovery_commitments": {
  "alg": "slh-dsa-sha2-128s",
  "blake3": "<64-char-hex-of-BLAKE3('OAP-REC-KEY-v0.5\\x00' || raw_pubkey)>",
  "sha3_256": "<64-char-hex-of-SHA3-256('OAP-REC-KEY-v0.5\\x00' || raw_pubkey)>"
}
```

Revealing the pre-committed `slh-dsa-sha2-128s` public key against a specific `base_keyset_sequence` $S$ (`rotate_keys.keyset_sequence == S`, `new_keyset_sequence == S + 1`, `prev_keyset_digest == BLAKE3("OAP-KEYSET-v0.5\x00" || JCS(keyset_S))`) and signing a `rotate_keys` event + replacement `keyset` (which SHOULD commit to a fresh unexposed recovery key) deterministically evicts any hot-rotated keysets at sequence $\ge S + 1$ and any later cold reveals rooted at $S' > S$, as specified mechanically in Section 8.2.

---

## 6. Core Record Structures

### 6.1 Common Envelope Fields

All signed OAP Core objects (`keyset`, `manifest`, `event`, `location`, `checkpoint`) are JSON objects (or lossless CBOR equivalents) containing:

- `"oap_version"`: `"0.5"`
- `"type"`: `"keyset"` | `"tree"` | `"manifest"` | `"event"` | `"location"` | `"checkpoint"`
- `"created_at"`: Unsigned integer Unix epoch timestamp in seconds (`0 <= created_at <= 9007199254740991`, no fractional floats).
- Object-specific deterministic ID (`"publisher_id"`, `"tree_object_id"`, `"manifest_id"`, `"event_id"`, `"location_id"`, `"checkpoint_id"`).
- `"signatures"` (omitted on unsigned content-addressed `"tree"` objects): Array of `{ "key_id", "alg", "sig" }` entries where `"sig"` is lowercase hex (`"sig_mode": "batch_aggregated"` or `"bridged_nostr_nip01"` MAY replace `"signatures"` where permitted by Section 7.4 or a bridge profile).

### 6.2 Content Manifest (`type: "manifest"`)

```json
{
  "oap_version": "0.5",
  "type": "manifest",
  "manifest_id": "oap-manifest:blake3:<64-char-hex>",
  "publisher_id": "oap-pub:blake3:<64-char-hex>",
  "keyset_sequence": 0,
  "logical_item_id": "oap-item:<namespace>:<owner-or-collection>/<slug>",
  "created_at": 1797500000,
  "content": {
    "id": "oap:tree:blake3:<64-char-hex>",
    "kind": "tree",
    "hash_alg": "blake3",
    "total_size": 4829104128,
    "file_count": 14,
    "tree_mode": "inline",
    "entries": [
      {
        "path": ".gitattributes",
        "size": 152,
        "hash": "blake3:<64-char-hex>"
      }
    ],
    "slices": []
  },
  "metadata": {
    "title": "Example Artifact Title",
    "summary": "Concise human-readable description.",
    "license": "Apache-2.0",
    "tags": ["example"],
    "external_ids": {},
    "previews": [
      {
        "role": "cover",
        "mime_type": "image/webp",
        "width": 600,
        "height": 900,
        "inline_blurhash": "LEHV6nWB2yk8pyo0adR*.7kCMdnj",
        "blob_id": "oap:blob:sha256:<64-char-hex>"
      }
    ],
    "extensions": {}
  },
  "provenance": {},
  "relations": [],
  "signatures": [
    { "key_id": "k-ed-0", "alg": "ed25519", "sig": "<hex>" },
    { "key_id": "k-pq-0", "alg": "ml-dsa-65", "sig": "<hex>" }
  ]
}
```

- **`manifest_id` Derivation:** `"oap-manifest:blake3:" || hex(BLAKE3("OAP-MANIFEST-ID-v0.5\x00" || jcs(manifest_without_manifest_id_and_signatures)))`.
- **`metadata.previews` Rule:** Core manifests MUST NOT embed raw Base64 image data. Previews pair a compact `inline_blurhash` ($\le 64$ printable ASCII characters) with either `"blob_id"` (`oap:blob:<alg>:<hex>`) or `"tree_path"` (relative path inside `content`).
- **Extensible `relations`:** Array of `{ "rel": "<verb>", "target_id": "<oap:... | oap-manifest:... | oap-item:... | oap-pub:...>", "note": "..." }`. Core defines `"part_of_collection"`, `"derived_from"`, and `"migrated_from_publisher"`; domain profiles define specialized verbs (such as `"quantization_of"` or `"edition_of"`).

### 6.3 Location Announcement (`type: "location"`)

`location` records decouple mutable distribution URLs and swarm identifiers from immutable manifests. Any publisher or third-party mirror MAY emit a `location` announcement for any `content_id`:

- Binds `"content_id"` (and optional `"manifest_id"` / `"available_slices"`) to `"announcer_id"` (`oap-pub:...`), `"created_at"`, `"expires_at"`, and `"endpoints"` (e.g., `"https"`, `"bittorrent"`, `"blossom"`, `"ipfs"`).

---

## 7. Canonical Serialization and Wire Containers

### 7.1 Authoritative Signing Serialization: Strict Integer-Only RFC 8785 JCS

All cryptographic IDs and signatures in OAP are computed over **RFC 8785 JSON Canonicalization Scheme (JCS)** UTF-8 bytes subject to three strict profile constraints:

1. **Exact Safe Integers Only (`[-(2^53 - 1), 2^53 - 1]`, Zero Floats):**
   - Every numeric value in an OAP Core JSON/CBOR object MUST be an exact integer $n$ satisfying $-(2^{53}-1) \le n \le 2^{53}-1$ (`-9007199254740991 <= n <= 9007199254740991`, and `0 <= n <= 9007199254740991` for all unsigned core fields such as `created_at`, `expires_at`, `sequence`, `keyset_sequence`, `total_size`, `size`, `file_count`, and `slice_size`—covering up to 8.19 petabytes per archive with exact IEEE-754 parity across Go, Rust, Python, and JavaScript/TypeScript).
   - Core fields are NEVER polymorphically typed as `number | string`. Domain extensions requiring quantities exceeding $2^{53}-1$ or fractional values MUST define explicit string-typed extension fields (e.g., `"parameter_count_str": "12000000000000000"`) or scaled integer micro-units.
   - Any JSON number containing a decimal point (`.`), exponent (`e`/`E`), or magnitude $|n| > 9007199254740991$ MUST be rejected during parsing and canonicalization (`-0` canonicalizes to `0`).
2. **Duplicate Key Rejection:** Parsers MUST reject any JSON object containing duplicate member names (after `\uXXXX` unescaping) at the same object level prior to canonicalization.
3. **Valid Lone-Surrogate-Free UTF-8:** Strings MUST be valid Unicode scalar sequences without unpaired UTF-16 surrogates (`U+D800..U+DFFF`). Object keys are ordered by UTF-16 code unit sequence per RFC 8785 Section 3.2.3.

### 7.2 Domain-Separated Signing Input

To compute or verify signatures on a signed record (`keyset`, `manifest`, `event`, `location`, `checkpoint`, `batch`):

1. Construct a shallow copy of the object omitting the top-level `"signatures"` field (and `"batch_proof"`, if present).
2. Serialize the stripped object to strict RFC 8785 JCS bytes `canonical_bytes`.
3. Prepend the NUL-terminated ASCII domain tag corresponding to `UPPER(type)`:
   $$\text{signing\_input} = \text{"OAP-"} \parallel \text{UPPER}(\text{type}) \parallel \text{"-v0.5\x00"} \parallel \text{canonical\_bytes}$$
   Specifically:
   - `"OAP-KEYSET-v0.5\x00"`
   - `"OAP-MANIFEST-v0.5\x00"`
   - `"OAP-EVENT-v0.5\x00"`
   - `"OAP-LOCATION-v0.5\x00"`
   - `"OAP-CHECKPOINT-v0.5\x00"`
   - `"OAP-BATCH-v0.5\x00"`

### 7.3 Lossless Schema-Free Binary Wire Container (`application/oap+cbor`)

For HTTP object negotiation and portable `checkpoint.oap.cbor` containers, OAP defines a **schema-free 1-to-1 bijection** between the strict OAP JSON data model and **RFC 8949 Section 4.2 Core Deterministic CBOR** (`application/oap+cbor`):

- **Strings (`tstr`, major type 3):** Every JSON string (including hex-encoded fields such as `sig`, `pubkey`, and unknown extension strings) is encoded verbatim as a shortest-length UTF-8 CBOR text string (`tstr`). Implementations MUST NOT coerce hex strings to `bstr` (major type 2), guaranteeing that unknown profile extensions round-trip back to byte-identical JCS without schema lookup tables (Profile Guardrail #3).
- **Integers (major types 0 and 1):** Exact integers in `[0, 9007199254740991]` encode as shortest-form major type 0; negative integers in `[-9007199254740991, -1]` encode as shortest-form major type 1. Integers outside `[-(2^53 - 1), 2^53 - 1]` MUST be rejected on both encode and decode.
- **Booleans & Null (major type 7):** `false` (`0xf4`), `true` (`0xf5`), `null` (`0xf6`). All CBOR floating-point encodings (`0xf9`, `0xfa`, `0xfb`), indefinite-length items, CBOR tags, `bstr` items, and duplicate or out-of-order map keys MUST be rejected on decode.
- **Arrays & Maps (major types 4 and 5):** Definite-length only. Map keys MUST be `tstr` sorted in **bytewise lexicographic order of their deterministic CBOR-encoded key bytes** (RFC 8949 §4.2.1: shorter UTF-8 byte length sorts first; equal byte lengths sort by unsigned UTF-8 byte `memcmp`).
- Decoding `application/oap+cbor` and re-serializing via Section 7.1 MUST produce byte-for-byte identical RFC 8785 JCS UTF-8 bytes across all conforming implementations.

### 7.4 Batch Witness Aggregation (`sig_mode: "batch_aggregated"`)

When a single `publisher_id` packages $N$ of its own manifests and/or events into a compact archival or recovery batch (`type: "batch"`):

- Individual member records MAY set `"sig_mode": "batch_aggregated"` and omit per-record 3.3 KB `"signatures"`.
- Each member leaf is hashed as $L_j = \text{BLAKE3}(\text{"OAP-BATCH-LEAF-v0.5\x00"} \parallel \text{signing\_input}_j)$ into a binary Merkle tree (using `"OAP-BATCH-NODE-v0.5\x00"` and odd-node promotion).
- The publisher signs the batch header (committing to `publisher_id`, `keyset_sequence`, `item_count`, and `batch_merkle_root`) once using their active `hybrid_required` or `pq_only` keyset.
- Any individual record extracted from the batch remains independently verifiable offline by attaching its compact `batch_proof` (batch header + publisher signature + `32 * ceil(log2(N))`-byte Merkle inclusion branch).

### 7.5 Compact Reference Pointer Envelope (`oap-ref`, `< 512 Bytes`)

When a discovery transport imposes tight message size limits (e.g., relay frame caps), adapters MAY transmit an unsigned or transport-signed `oap-ref` pointer (`<= 512` bytes) specifying `"target_type"`, `"target_id"` (e.g., `oap-manifest:blake3:...`), `"content_id"`, `"size"`, and `"hints"` (HTTPS/Blossom/IPFS retrieval URLs). Clients fetch the target bytes and verify the inner OAP object's cryptographic ID and publisher signatures identically to inline delivery.

---

## 8. Lifecycle Events and Deterministic State Resolution

### 8.1 Event Kinds (`type: "event"`)

Each `event` references `publisher_id`, monotonic integer `sequence`, `prev_event_id` (`null` on initial event `sequence == 0` for a logical stream), `logical_item_id`, `event_kind`, and target IDs:

- `"publish"` — Initial publication of a `manifest_id` for `logical_item_id`.
- `"update"` — Metadata revision referencing the same underlying `content_id`.
- `"new_version"` — Appends a new release (`manifest_id` with new `content_id`) to `logical_item_id`'s version history while keeping prior versions active.
- `"supersede"` — Marks a newer `manifest_id` as replacing an older deprecated `manifest_id`.
- `"revoke"` — Publisher attestation that a specific `manifest_id` or `keyset` is withdrawn due to compromise, defect, or policy violation (retains audit metadata reason).
- `"tombstone"` — Requests removal of active catalog display for `logical_item_id` or `manifest_id`.
- `"rotate_keys"` — Advances `publisher_id` to a new `keyset` (`new_keyset_sequence`), optionally revealing `slh-dsa-sha2-128s` recovery preimage keys.

### 8.2 Deterministic Out-of-Order & Equivocation Resolution

Given any unordered set of valid records, every conforming indexer MUST converge to the exact same active state for a `publisher_id` and `logical_item_id` using this precedence order:

1. **Cold Recovery Precedence (Mechanical Lowest-Base-Sequence Rule):**
   - A cold-recovery rotation explicitly names `base_keyset_sequence` $S$ (`rotate_keys.keyset_sequence == S` and `new_keyset_sequence == S + 1`) and reveals the `slh-dsa-sha2-128s` public key matching both `blake3` and `sha3_256` in `keyset[S].next_recovery_commitments`.
   - **Lowest Base Sequence $S$ Wins:** If hot key $S$ is compromised, an attacker can sign hot rotations $S \rightarrow S+1 \rightarrow S+2$ planting attacker-chosen `next_recovery_commitments` at $S+1$. Therefore, a valid cold-recovery reveal targeting base sequence $S$ deterministically evicts **all** hot-rotated keysets at sequence $\ge S + 1$, **all** cold-recovery reveals targeting any higher base sequence $S' > S$, and all lifecycle events signed under evicted keysets.
   - **Competing Cold Reveals at Identical Base Sequence $S$:** If two distinct valid cold-recovery rotations target the *same* `base_keyset_sequence` $S$ (indicating cold key $S$ itself leaked or double-signed), every conforming verifier MUST flag `equivocation_detected` on `publisher_id` and select the winning replacement keyset deterministically by: (a) earliest confirmed on-chain `Mode 0x04` `(block_height, tx_index)` or earliest finalized post-quantum `checkpoint` sequence (when evaluated within an anchored/checkpointed catalog), else (b) lexicographically lowest `ComputeKeysetDigest(replacement_keyset)` (`"blake3:<64-hex>"`).
2. **Causal Sequence Ordering:** Higher valid `sequence` with unbroken `prev_event_id` supersedes lower `sequence`. Records referencing unknown `prev_event_id` or future `keyset_sequence` MUST be held in a bounded quarantine buffer until dependencies arrive.
3. **Equivocation Tie-Breaking (Same `publisher_id` and `sequence`):**
   - Higher verification tier wins (`pq_native` / `hybrid_pq` > `classical_verified`).
   - Earlier inclusion in a finalized, post-quantum signed `checkpoint` wins.
   - Lexicographically lowest `event_id` hex string wins deterministically, while flagging an `equivocation_detected` warning on the publisher state.

---

## 9. Portable Catalog Checkpoints (`type: "checkpoint"`)

A `checkpoint` captures a tamper-evident snapshot of an entire catalog (or prefix shard `pub-prefix:<bits>:<hex>`) so indexers can cold-sync without replaying years of ephemeral transport history and classical witness records gain durable post-quantum timestamping.

- **Dual Merkle State Roots:** Every checkpoint header commits to the active catalog state sorted lexicographically by `object_id` under **both** `catalog_super_root_blake3` and `catalog_super_root_sha3_256` (using `"OAP-CHK-LEAF-v0.5\x00"` and `"OAP-CHK-NODE-v0.5\x00"` with odd-node promotion).
- **Canonical Uncompressed `checkpoint.oap.cbor` Container (`v0.6`):**
  - `"full"` — Consolidated uncompressed Core Deterministic CBOR file (`{"header", "keysets", "records", "transitions"?}`) containing contiguous authority `keysets` and all active catalog `records` in topological dependency order.
  - `"incremental"` — Compact uncompressed Core Deterministic CBOR delta bundle containing records added or superseded since `prev_checkpoint_id` (plus any intervening `Mode 0x03`/`0x04` `transitions`), producing the updated cumulative Super-Roots.
  - Zstandard framing (`Content-Encoding: zstd`) MAY be negotiated strictly at the HTTP transport layer (`oap.http-sync@0.6`) and MUST NEVER wrap the canonical bytes hashed into `delta_bundle_blake3`, BitTorrent `oap-checkpoint` `BTIH`, or IPFS `CIDv1`.
- **Post-Quantum Signing Recommendation:** Checkpoint authorities SHOULD use `"hybrid_required"` (`ed25519` + `ml-dsa-65`) or `"pq_only"` (`ml-dsa-65` / `slh-dsa-sha2-128s`). Anchoring and federated transfer are specified by `oap.bitcoin-opreturn@0.6` and `oap.http-sync@0.6`.

---

## 10. Security, Threat Model, and Governance Boundaries

### 10.1 Mandatory Security Controls

- **Strict Byte-Length, Safe-Integer & Downgrade Enforcement:** Reject integers outside `[-(2^53-1), 2^53-1]`, forbidden `fn-dsa-512` records, and malformed key/signature lengths prior to crypto verification; enforce the Strict No-Downgrade Rule (Section 5.3) and Trusted-Genesis Binding (Section 5.2).
- **Path Traversal & Symlink Containment:** Reject `..`, `.`, leading/trailing `/`, empty segments, NUL bytes, duplicate paths, and root-escaping symlinks during `FileTree` walking and extraction.
- **Unsafe Executable Artifact Flagging:** Indexers and clients SHOULD inspect `content.entries` (and `preview_entries`) before download to warn users when repositories contain arbitrary code execution formats (e.g., `.pkl`, `.pickle`, `.pt` without `safetensors`, `.py`, `.sh`, `.exe`).
- **Decompression & Allocation Caps:** Enforce bounded memory limits when decoding transport-compressed `zstd` streams, CARv1 archives, detached `tree` objects, and `inline_blurhash` strings.

### 10.2 Protocol Threat Model

| Threat / Adversary | Scope & Impact | Normative OAP Mitigation |
| :--- | :--- | :--- |
| **Compromised mirror or poisoned swarm** | Serves altered, truncated, or malicious files for a valid `location` URL/magnet/CID | Clients verify exact file sizes, per-file digests, and reconstructed `oap:blob` / `oap:tree` Merkle `ContentID` before exposing bytes (`verify record != verified bytes`). |
| **SHA-1 `BTIH` chosen-prefix collision** | Attacker crafts a poisoned torrent matching the 20-byte `BTIH` checkpoint locator in an `OAP\x06` anchor | `BTIH` is strictly an untrusted discovery hint; poisoned bundles fail 256-bit `BLAKE3` + `SHA3-256` outer/inner digest and PQ signature checks (at worst a bandwidth-DoS mitigated by HTTPS/IPFS mirror failover). |
| **DHT / mirror query surveillance** | Passive DHT or mirror observers correlate client IP addresses with queried `BTIH`, `CIDv1`, or `content_id` | Route DHT/HTTP fetches over Tor/VPN or private federated `oap.http-sync@0.6` replicas when query unlinkability is required. |
| **Hot signing key compromise** | Attacker signs unauthorized manifests, rotations, or `baton_reset` claims under active hot keys | Strict No-Downgrade blocks PQ-to-classical stripping; revealing pre-committed offline `slh-dsa-sha2-128s` cold recovery at base sequence $S$ evicts all attacker hot/cold rotations $\ge S + 1$. |
| **Cold `slh-dsa-sha2-128s` leak / double-reveal** | Two competing valid cold-recovery rotations target the same `base_keyset_sequence` $S$ | Deterministic tie-break (earliest confirmed anchor / finalized PQ checkpoint, then lowest replacement keyset digest) guarantees identical convergence while raising `equivocation_detected`. |
| **Relay pruning or single-transport censorship** | Public Nostr relays prune old events, or an HTTP domain / gateway goes offline | Discovery (`nostr`, `http-sync`), byte distribution (`bt-canonical`, `ipfs`, `https`, `blossom`), and Bitcoin UTXO baton checkpoints are orthogonal; any surviving mirror + Bitcoin chain restores the full catalog. |

### 10.3 Rights and Governance Neutrality

OAP Core is a neutral technical interoperability specification. Publishing or indexing an OAP record conveys no copyright license beyond what the rights-holder lawfully grants in `metadata.license`. Indexer operators retain full local autonomy over curation, moderation, allowlists/denylists, and honoring `revoke` / `tombstone` events.

---

## 11. Reference Go Module Layout (`openarchiveprotocol.org/oap`)

```text
openarchiveprotocol.org/oap/
├── core/
│   ├── jcs/          # Strict [-(2^53-1), 2^53-1] integer-only RFC 8785 JCS & duplicate-key rejection
│   ├── cbor/         # Schema-free RFC 8949 §4.2 Core Deterministic CBOR <-> JCS bijection
│   ├── crypto/       # BLAKE3, SHA-256, SHA3-256, Ed25519, ML-DSA-65, SLH-DSA-128s, BIP-340
│   ├── filetree/     # Component-wise raw UTF-8 walker, symlink containment & Merkle builder
│   ├── keyset/       # Genesis ID derivation, Strict No-Downgrade & cold SLH-DSA recovery
│   ├── manifest/     # Manifest validation, slices, Batch Witness & bridged_nostr_nip01
│   ├── lifecycle/    # Deterministic causal, cold-recovery & equivocation state resolver
│   └── checkpoint/   # Dual-hash Super-Roots & uncompressed v0.6 checkpoint.oap.cbor bundles
├── adapters/         # Optional pluggable profile implementations
│   ├── bridges/nostrface/     # oap.nostr@1.0 & oap.nostrface@0.1 NIP-35 kind:2003 migration
│   ├── discovery/httpsync/    # oap.http-sync@0.6 & @0.5 + /files/ range serving & Zstd
│   ├── distribution/          # btcanonical (@1.1), ipfsdist (@1.0 + CARv1), httpsdist (@1.0)
│   ├── indexing/sqlite/       # Pure-Go SQLite topological store & catalog auditor
│   ├── recovery/              # bitcoin (OAP\x06 & OAP\x05) and engine (autonomous recovery)
│   └── workflow/              # End-to-end keygen, publish & verified fetch orchestration
└── cmd/oap/          # Reference CLI (keygen, publish, serve, fetch, sync, verify, checkpoint, anchor, recover)
```

---

## 12. Core Conformance Test Requirements

An implementation claiming conformance to OAP Core MUST pass all positive and negative golden test vectors under `spec/vectors/v0.5/` and `spec/drafts/v0.6/vectors.json`:

1. **Strict JCS & Deterministic CBOR Round-Trip (`01-jcs-cbor`):** Float rejection (`1.0`, `1e5`), safe-integer overflow rejection (`9007199254740992`, `-9007199254740992`), duplicate-key rejection (literal and `\uXXXX`-escaped), lone-surrogate rejection, RFC 8785 UTF-16 key sorting, non-deterministic CBOR rejection, and byte-identical CBOR $\leftrightarrow$ JCS round-trip across at least two independently authored implementations.
2. **`FileTree` Walker & Merkle Root (`02-packing-v1.1`):** Component-wise UTF-8 sorting (`"a/b"` before `"a.txt"`), zero Unicode normalization, `.gitattributes` retention, `.git`/`.pad`/`.DS_Store` exclusion, odd-leaf promotion without duplication, exact integer piece-length transitions, and explicit rejection of `..`, leading `/`, NUL bytes, and root-escaping symlinks.
3. **Keyset & Signature Policies (`03-crypto-keysets` & `cold_recovery_precedence`):** Genesis `oap-pub` derivation, `ed25519` + `ml-dsa-65` hybrid verification, `classical_witness` BIP-340 Schnorr verification, forbidden `fn-dsa-512` rejection, Strict No-Downgrade (`hybrid_required` $\rightarrow$ `classical_witness`) rejection, mechanical lowest-base-sequence `slh-dsa-sha2-128s` cold recovery override, and competing-reveal tie-breaking.
4. **Bitcoin Baton Continuity & Autonomous Recovery (`04-bitcoin-opreturn-baton` & `drafts/v0.6/vectors.json`):** 4-mode commitment preimages (including high-bit `>= 0x80` `prev_chain_txid` bytes and `Mode 0x04` `item_count`), spoofed `vin[0]` baton spend rejection, `baton_reset` tie-breaking, and end-to-end catalog restoration without the original website, database, or relay.
