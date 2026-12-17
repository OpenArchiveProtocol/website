# Open Archive Protocol (OAP) — Core Specification

**Profile ID:** `oap.core@0.5`  
**Status:** Working Draft  
**Version:** `0.5`  
**Date:** `2026-12-17`  
**Author:** `@xbtoshi`  
**Canonical Namespace:** `https://openarchiveprotocol.org`  
**Go Module Path:** `openarchiveprotocol.org/oap`  
**Normative Language:** The key words **MUST**, **MUST NOT**, **REQUIRED**, **SHALL**, **SHALL NOT**, **SHOULD**, **SHOULD NOT**, **RECOMMENDED**, **MAY**, and **OPTIONAL** in this document are to be interpreted as described in BCP 14 (RFC 2119, RFC 8174).

---

## 1. Abstract

Open Archive Protocol (OAP) is a transport-agnostic, quantum-resilient standard for describing, publishing, discovering, indexing, verifying, and locating digital artifacts and multi-file repositories across independently operated applications and infrastructure.

OAP strictly separates:

1. **OAP Core (`oap.core@0.5`, this document):** Canonical data structures, single-file (`blob`) and directory (`tree`) cryptographic identifiers, JCS and Deterministic CBOR serialization, hybrid post-quantum and classical bridge keysets, lifecycle state machines, and portable catalog checkpoints.
2. **Pluggable Profiles (`profiles/*`):** Independently versioned extension specifications for discovery (Nostr, HTTP NDJSON delta-sync), distribution (Canonical Packing v1.1 BitTorrent, Blossom, IPFS, HTTPS), durable anchoring (Bitcoin `OP_RETURN`), and vertical catalog domains (AI models, digital libraries).
3. **Applications:** End-user catalogs, institutional repositories, witnesses, and search indexers composed by combining `oap.core@0.5` with zero or more profiles.

Nostr, BitTorrent, Blossom, Bitcoin, Ethereum, IPFS, and specific HTTP topologies are never mandatory dependencies of `oap.core@0.5`.

---

## 2. Goals, Non-Goals, and Profile Guardrails

### 2.1 Goals

- Define a stable, open, versioned format for immutable catalog manifests covering both single files (`blob`) and multi-file directory hierarchies (`tree`).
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
2. **Explicit Profile Declaration:** Implementations exposing sync endpoints or publishing multi-profile bundles SHOULD advertise their active profile list using canonical `<id>@<version>` strings (e.g., `["oap.core@0.5", "oap.http-sync@0.5", "oap.library@0.5"]`).
3. **Graceful Ignore:** A conforming core parser or indexer MUST successfully parse, validate signatures on, and persist any valid `oap.core@0.5` record containing unrecognized `metadata.extensions`, `relations`, or `location` transport types, preserving unknown fields verbatim inside canonical JCS signing payloads.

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

Conforming `oap.core@0.5` implementations MUST support verifying all three Tier-1 hash algorithms:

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

Implementations MUST enforce exact byte-length checks on all public keys and signatures before invoking cryptographic verification routines.

### 5.2 Publisher ID (`oap-pub`) and Genesis Keyset (`sequence == 0`)

A publisher's permanent identifier is derived from their unsigned canonical Genesis Keyset Descriptor (`sequence == 0`, excluding the top-level `"signatures"` field):

$$\text{publisher\_id} = \text{"oap-pub:blake3:"} \parallel \text{hex}\big(\text{BLAKE3}(\text{"OAP-KEYSET-ID-v0.5\x00"} \parallel \text{jcs}(\text{unsigned\_genesis\_keyset}))\big)$$

On genesis (`sequence == 0`), the keyset's `"publisher_id"` field MUST equal this computed identifier, and `"signatures"` MUST satisfy the genesis keyset's declared `policy`.

### 5.3 Keyset Policies, Verification Tiers, and Strict No-Downgrade Rule

Every `keyset` declares one `policy`:

1. **`"hybrid_required"` (RECOMMENDED Default):** Every manifest, lifecycle event, or keyset rotation MUST carry valid signatures from **both** an active classical key (`ed25519` or `secp256k1-schnorr`) **and** an active post-quantum key (`ml-dsa-65` or `slh-dsa-sha2-128s`). Resulting records achieve verification tier `hybrid_pq`.
2. **`"pq_only"`:** Requires at least one active post-quantum signature (`ml-dsa-65` or `slh-dsa-sha2-128s`). Verification tier: `pq_native`.
3. **`"classical_witness"`:** Requires an active `ed25519` or `secp256k1-schnorr` signature. Designed for bridging existing classical witnesses and Nostr publishers without blocking onboarding. Verification tier: `classical_verified` (upgraded to `pq_checkpointed` once anchored inside a finalized PQ-signed `checkpoint`).
4. **`"classical_ephemeral"`:** Permitted **only** for signing replaceable `location` mirror announcements (`type == "location"`). MUST NOT issue `manifest` or `event` records.

**Strict No-Downgrade Rule:** Once a `publisher_id` establishes or rotates into `"hybrid_required"` or `"pq_only"`, no subsequent `keyset` rotation (`sequence > prev.sequence`) MAY downgrade the policy to `"classical_witness"` or `"classical_ephemeral"`, even if signed by active keys. Any attempted downgrade MUST be rejected as invalid.

### 5.4 Pre-Committed Cold Post-Quantum Recovery (`next_recovery_commitments`)

A `keyset` SHOULD include `next_recovery_commitments`, committing to an unexposed offline `slh-dsa-sha2-128s` public key via dual hashes:

```json
"next_recovery_commitments": {
  "alg": "slh-dsa-sha2-128s",
  "blake3": "<64-char-hex-of-BLAKE3('OAP-REC-KEY-v0.5\\x00' || raw_pubkey)>",
  "sha3_256": "<64-char-hex-of-SHA3-256('OAP-REC-KEY-v0.5\\x00' || raw_pubkey)>"
}
```

Revealing the pre-committed `slh-dsa-sha2-128s` public key and signing a `rotate_keys` event + replacement `keyset` (which commits to a fresh unexposed recovery key) supersedes a compromised hot keyset at the same or higher sequence number.

---

## 6. Core Record Structures

### 6.1 Common Envelope Fields

All signed OAP Core objects (`keyset`, `manifest`, `event`, `location`, `checkpoint`) are JSON objects (or lossless CBOR equivalents) containing:

- `"oap_version"`: `"0.5"`
- `"type"`: `"keyset"` | `"tree"` | `"manifest"` | `"event"` | `"location"` | `"checkpoint"`
- `"created_at"`: Unsigned 64-bit Unix epoch timestamp in integer seconds (no fractional floats).
- Object-specific deterministic ID (`"publisher_id"`, `"tree_object_id"`, `"manifest_id"`, `"event_id"`, `"location_id"`, `"checkpoint_id"`).
- `"signatures"` (omitted on unsigned content-addressed `"tree"` objects): Array of `{ "key_id", "alg", "sig" }` entries where `"sig"` is lowercase hex in JSON and raw `bstr` in CBOR (`"sig_mode": "batch_aggregated"` MAY replace `"signatures"` inside signed Payload Batches; see Section 7.4).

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
- **Extensible `relations`:** Array of `{ "rel": "<verb>", "target_id": "<oap:... | oap-manifest:... | oap-item:...>", "note": "..." }`. Core defines `"part_of_collection"` and `"derived_from"`; domain profiles define specialized verbs (such as `"quantization_of"` or `"edition_of"`).

### 6.3 Location Announcement (`type: "location"`)

`location` records decouple mutable distribution URLs and swarm identifiers from immutable manifests. Any publisher or third-party mirror MAY emit a `location` announcement for any `content_id`:

- Binds `"content_id"` (and optional `"manifest_id"` / `"available_slices"`) to `"announcer_id"` (`oap-pub:...`), `"created_at"`, `"expires_at"`, and `"endpoints"` (e.g., `"https"`, `"bittorrent"`, `"blossom"`, `"ipfs"`).

---

## 7. Canonical Serialization and Wire Containers

### 7.1 Authoritative Signing Serialization: Strict Integer-Only RFC 8785 JCS

All cryptographic IDs and signatures in OAP are computed over **RFC 8785 JSON Canonicalization Scheme (JCS)** UTF-8 bytes subject to three strict profile constraints:

1. **Integers Only (No Floating-Point Numbers):** All numeric values in OAP Core objects MUST be exact integers within signed 64-bit (`int64`) or unsigned 64-bit (`uint64` <= $2^{53}-1$ for IEEE-754 JS compatibility, or string-encoded if larger) bounds. Any JSON number containing a decimal point (`.`) or exponent (`e`/`E`) in core fields MUST be rejected during canonicalization (domain extensions needing decimals MUST use strings or scaled integer micro-units).
2. **Duplicate Key Rejection:** Parsers MUST reject any JSON object containing duplicate member names at the same object level prior to canonicalization.
3. **Valid Lone-Surrogate-Free UTF-8:** Strings MUST be valid Unicode scalar sequences without unpaired UTF-16 surrogates.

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

### 7.3 Lossless Binary Wire Container (`application/oap+cbor`)

For storage snapshots, HTTP sync, and post-quantum signature bundles, OAP defines a lossless **RFC 8949 Section 4.2 Deterministic CBOR** representation (`application/oap+cbor`):

- Known hex-encoded binary fields (`sig`, `pubkey`, raw hash digests inside binary maps) are encoded as native CBOR byte strings (`bstr`, major type 2), reducing wire size by ~45% (e.g., shrinking a 6,618-char hex `ml-dsa-65` signature to 3,309 bytes).
- Decoding `application/oap+cbor` deterministically restores the exact JSON data model so signature verification always runs against the single RFC 8785 JCS signing rule in Section 7.2.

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

1. **Cold Recovery Precedence:** A valid `rotate_keys` event revealing the pre-committed `slh-dsa-sha2-128s` key matching `next_recovery_commitments` (`blake3` **and** `sha3_256`) of the last uncompromised `keyset` overrides any competing hot-key rotation or subsequent hot-key events from the superseded keyset sequence.
2. **Causal Sequence Ordering:** Higher valid `sequence` with unbroken `prev_event_id` supersedes lower `sequence`. Records referencing unknown `prev_event_id` or future `keyset_sequence` MUST be held in a bounded quarantine buffer until dependencies arrive.
3. **Equivocation Tie-Breaking (Same `publisher_id` and `sequence`):**
   - Higher verification tier wins (`pq_native` / `hybrid_pq` > `classical_verified`).
   - Earlier inclusion in a finalized, post-quantum signed `checkpoint` wins.
   - Lexicographically lowest `event_id` hex string wins deterministically, while flagging an `equivocation_detected` warning on the publisher state.

---

## 9. Portable Catalog Checkpoints (`type: "checkpoint"`)

A `checkpoint` captures a tamper-evident snapshot of an entire catalog (or prefix shard `pub-prefix:<bits>:<hex>`) so indexers can cold-sync without replaying years of ephemeral transport history and classical witness records gain durable post-quantum timestamping.

- **Dual Merkle State Roots:** Every checkpoint header commits to the active catalog state sorted lexicographically by `object_id` under **both** `catalog_super_root_blake3` and `catalog_super_root_sha3_256`.
- **Modes:**
  - `"full"` — Consolidated baseline CBOR+Zstd snapshot of all active `keyset`, detached `tree`, `manifest`, and latest `event` records.
  - `"incremental"` — Compact CBOR+Zstd delta bundle containing only records added or superseded since `prev_checkpoint_id`, plus updated shard roots producing the new cumulative Super-Roots.
- **Post-Quantum Signing Recommendation:** Checkpoint authorities SHOULD use `"hybrid_required"` (`ed25519` + `ml-dsa-65`) or `"pq_only"` (`ml-dsa-65` / `slh-dsa-sha2-128s`). How checkpoints are anchored to public ledgers or served over HTTP is specified by anchoring and discovery profiles (e.g., `oap.bitcoin-opreturn@0.5` and `oap.http-sync@0.5`).

---

## 10. Security, Rights, and Governance Boundaries

### 10.1 Mandatory Security Controls

- **Strict Byte-Length & Downgrade Enforcement:** Reject malformed key/signature lengths prior to crypto verification; enforce the Strict No-Downgrade Rule (Section 5.3).
- **Path Traversal & Symlink Containment:** Reject `..`, leading `/`, NUL bytes, duplicate paths, and root-escaping symlinks during `FileTree` walking and extraction.
- **Unsafe Executable Artifact Flagging:** Indexers and clients SHOULD inspect `content.entries` (and `preview_entries`) before download to warn users when repositories contain arbitrary code execution formats (e.g., `.pkl`, `.pickle`, `.pt` without `safetensors`, `.py`, `.sh`, `.exe`).
- **Decompression & Allocation Caps:** Enforce bounded memory limits when decoding Zstd-compressed CBOR bundles, detached `tree` objects, and `inline_blurhash` strings.

### 10.2 Rights and Governance Neutrality

OAP Core is a neutral technical interoperability specification. Publishing or indexing an OAP record conveys no copyright license beyond what the rights-holder lawfully grants in `metadata.license`. Indexer operators retain full local autonomy over curation, moderation, allowlists/denylists, and honoring `revoke` / `tombstone` events.

---

## 11. Reference Go Module Layout (`openarchiveprotocol.org/oap`)

```text
openarchiveprotocol.org/oap/
├── core/
│   ├── jcs/          # Strict integer-only RFC 8785 JCS & duplicate-key rejection
│   ├── cbor/         # Lossless application/oap+cbor & Batch Witness Aggregation
│   ├── crypto/       # BLAKE3, SHA-256, SHA3-256, Ed25519, ML-DSA-65, SLH-DSA-128s, BIP-340
│   ├── filetree/     # Component-wise raw UTF-8 walker, exclusion filter & Merkle builder
│   ├── keyset/       # Genesis ID derivation, Strict No-Downgrade & cold recovery
│   ├── manifest/     # Manifest validation, slices & detached treeobj binding
│   ├── lifecycle/    # Deterministic causal & equivocation state resolver
│   └── checkpoint/   # Dual-hash Super-Root & incremental/full CBOR snapshots
├── profiles/         # Optional pluggable profile implementations
│   ├── nostr/        # oap.nostr@1.0
│   ├── httpsync/     # oap.http-sync@0.5 (/.well-known/open-archive/v0.5/)
│   ├── btcanonical/  # oap.bt-canonical@1.1
│   ├── blossom/      # oap.blossom@1.0
│   ├── bitcoin/      # oap.bitcoin-opreturn@0.5
│   └── domains/      # oap.ai-models@0.5, oap.library@0.5
└── cmd/oap/          # Reference CLI & SQLite indexer
```

---

## 12. Core Conformance Test Requirements

An implementation claiming conformance to `oap.core@0.5` MUST pass the golden test vectors under `spec/schemas/v0.5/vectors/`:

1. **Strict JCS & CBOR Round-Trip:** Float rejection (`1.0`, `1e5`), duplicate-key rejection, Unicode key sorting, and byte-identical CBOR $\leftrightarrow$ JCS restoration.
2. **`FileTree` Walker & Merkle Root:** Component-wise UTF-8 sorting (`"a/b"` before `"a.txt"`), zero Unicode normalization (distinct NFC vs. NFD filenames preserved as distinct byte sequences), `.gitattributes` retention, `.git`/`.pad`/`.DS_Store` exclusion, and odd-leaf promotion without duplication.
3. **Keyset & Signature Policies:** Genesis `oap-pub` derivation, `ed25519` + `ml-dsa-65` hybrid verification, `classical_witness` BIP-340 Schnorr verification, Strict No-Downgrade rejection, and `slh-dsa-sha2-128s` cold recovery override.
4. **Batch Witness Aggregation:** Extraction of a single `"sig_mode": "batch_aggregated"` manifest with its Merkle branch and standalone offline verification.
