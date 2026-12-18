# OAP Discovery Profile: Nostr (`Kind 3420` & `Kind 33420`)

**Profile ID:** `oap.nostr@1.0`  
**Requires:** `oap.core@0.5`  
**Status:** Working Draft · `v0.6-draft.3`  
**Date:** `2026-12-17`  
**Author:** `@xbtoshi`

---

## 1. Scope

This profile defines how OAP Core records (`keyset`, `manifest`, `event`, and `location`) are published, indexed, queried, and bridged over the Nostr relay protocol (NIP-01) without making Nostr a mandatory dependency of OAP Core.

In accordance with the OAP Profile Guardrails:
- The Nostr event envelope (`pubkey`, `sig`, `tags`, `id`) acts purely as a **transport carrier and relay-filtering index**.
- Inner OAP records MUST still carry and be verified against their native OAP `publisher_id` (`oap-pub:blake3:...`) and OAP `signatures` per `oap.core@0.5` Section 7.2. Any Nostr relay operator or third-party courier MAY rebroadcast a valid signed OAP record under their own Nostr transport `pubkey` without altering publisher authenticity.

---

## 2. Normative Event Kinds

`oap.nostr@1.0` allocates two normative NIP-01 event kinds aligned strictly with NIP-01 kind-range retention semantics and OAP's mutability boundary:

| Nostr Kind | NIP-01 Category | Carried OAP Objects | Delivery Modes | Relay Retention Semantics | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`3420`** | Regular (`1000 <= k < 10000`) | `keyset`, `manifest`, `event` | `"inline"` or `"ref"` (`oap-ref`) | Immutable / append-only across all NIP-01 relays | **NORMATIVE** |
| **`33420`** | Addressable / Parameterized Replaceable (`30000 <= k < 40000`) | `location` | `"inline"` | Latest state per `(pubkey, kind, d-tag)` | **NORMATIVE** |
| `13420` | Legacy OAP v0.5 (`10000..19999` replaceable range) | `keyset`, `manifest`, `event` | `"inline"` or `"ref"` | Deprecated; OAP-aware relays MAY accept read-only with `(kind, pubkey, x)` dedup | **DEPRECATED (Read-Compat Only)** |

### 2.1 Why `Kind 3420` Replaces Historical `Kind 13420`

In NIP-01, kinds `10000 <= kind < 20000` are *replaceable* (standard relays retain only the single latest event per `pubkey`), whereas regular append-only events occupy `1000 <= kind < 10000`. Allocating **`Kind 3420`** guarantees that unmodified public NIP-01 relays store multiple `manifest`, `keyset`, and `event` releases from the same publisher `pubkey` without overwriting earlier catalog items.

- **Producer Rule:** Conforming `oap.nostr@1.0` publishers MUST emit append-only catalog records exclusively as **`Kind 3420`** and MUST NOT emit new `Kind 13420` events.
- **Relay & Indexer Migration Rule:** During pre-1.0 migration, OAP-aware relays and indexers MAY continue accepting historical `Kind 13420` events, deduplicating them by `(kind, pubkey, x)` object digest rather than NIP-01 per-pubkey replacement.

---

## 3. `Kind 3420`: Append-Only Catalog Records (`keyset`, `manifest`, `event`)

### 3.1 Payload Delivery Modes (`m` Tag)

Because many public Nostr relays cap event sizes between `16 KiB` and `64 KiB`—and hybrid post-quantum signatures (`ml-dsa-65` = 6,618 hex chars) plus inline file trees can approach relay limits—`Kind 3420` supports two `.content` encodings indicated by the `["m", "<mode>"]` tag:

1. **Inline Mode (`["m", "inline"]`):**
   - `.content` is the UTF-8 JSON serialization (RECOMMENDED: canonical RFC 8785 JCS) of the complete OAP `keyset`, `manifest`, or `event` object.
   - RECOMMENDED whenever the serialized Nostr event is `<= 16,384` bytes (including `tree_mode: "detached"` manifests).
2. **Reference Pointer Mode (`["m", "ref"]`):**
   - `.content` is a compact `<= 512 byte` JSON `oap-ref` object (`oap.core@0.5` Section 7.5):
     ```json
     {
       "oap_version": "0.5",
       "type": "oap-ref",
       "target_type": "manifest",
       "target_id": "oap-manifest:blake3:<64-char-hex>",
       "content_id": "oap:tree:blake3:<64-char-hex>",
       "encoding": "application/oap+cbor",
       "size": 5120,
       "hints": [
         "/.well-known/open-archive/v0.6/objects/oap-manifest:blake3:<64-char-hex>"
       ]
     }
     ```
   - Indexers resolve one or more `hints` (via `oap.http-sync@0.6` or `oap.blossom@1.0`), decode CBOR/JCS, and verify that the fetched object hashes to `target_id` and passes full OAP keyset signature checks.

### 3.2 Standard Indexable Tags on `Kind 3420`

Single-letter tags (`x`, `t`) enable native NIP-01 `REQ` subscription filtering across unmodified Nostr relays, paired with descriptive OAP tags:

```json
[
  ["oap", "0.5"],
  ["t_oap", "manifest"],
  ["m", "inline"],
  ["x", "<64-char-raw-hex-of-object-id>"],
  ["c_oap", "oap:tree:blake3:<64-char-hex>"],
  ["i_oap", "oap-item:ai:org/model-slug"],
  ["p_oap", "oap-pub:blake3:<64-char-hex>"],
  ["s_oap", "Q4_K_M"],
  ["t", "ai-models"]
]
```

- `["oap", "0.5"]` — Core Record Version marker (`oap_version`).
- `["t_oap", "<keyset|manifest|event>"]` — OAP Core record type.
- `["m", "<inline|ref>"]` — Inline payload vs. `oap-ref` pointer.
- `["x", "<64-char-hex>"]` — Raw 64-char lowercase hex digest of the OAP object ID (`manifest_id`, `event_id`, or `publisher_id` keyset digest) for exact relay lookup and idempotent deduplication.
- `["c_oap", "<content_id>"]` — Exact `oap:blob:...` or `oap:tree:...` identifier (present on `manifest` and content-bound `event` records).
- `["i_oap", "<logical_item_id>"]` — Logical item stream (`oap-item:...`).
- `["p_oap", "<publisher_id>"]` — Authoritative OAP `oap-pub:blake3:...` identifier.
- `["s_oap", "<slice_id>"]` — Repeated once per declared sub-tree slice in `content.slices`.

---

## 4. `Kind 33420`: Parameterized Replaceable `location` Heartbeats

Third-party seeders, Blossom mirrors, IPFS pinners, institutional HTTP caches, and original publishers advertise live endpoints using NIP-01 addressable events (`Kind 33420`):

- **Mandatory `d` Tag:** `["d", "<content_id>:<announcer_id>"]`  
  Relays automatically deduplicate older heartbeats from the same announcer for the same `content_id`, preventing relay database bloat while preserving multi-mirror diversity across distinct `announcer_id` seeders.
- **Content:** JSON serialization of an OAP `type: "location"` announcement (`oap.core@0.5` Section 6.3).
- **Required Filter Tags:**
  - `["oap", "0.5"]`
  - `["c_oap", "<content_id>"]`
  - `["p_oap", "<announcer_id>"]`
  - `["s_oap", "<slice_id>"]` *(optional, repeated for partial slice mirrors)*
  - `["expiration", "<unix_seconds>"]` *(NIP-40 relay auto-pruning matching `location.expires_at`)*

---

## 5. Zero-Download Bridge for Legacy Nostr Torrents (NIP-35 `kind:2003`)

Existing Nostr catalogs (such as `wss://relay.nostrface.co`) publish NIP-35 `kind:2003` torrent events signed by BIP-340 `secp256k1` `npub` keys and carrying file lists + `btih` / `btmh` / SHA-256 hashes.

Bridge importers (`oap.nostrface@0.1`) convert a `kind:2003` event into native OAP records with **zero artifact re-downloading**:

1. **Verify Original NIP-01 Event:** Verify the 32-byte SHA-256 NIP-01 event ID and 64-byte BIP-340 Schnorr signature before importing.
2. **Synthesize Deterministic `classical_witness` Genesis Keyset:** Create a `sequence == 0`, `created_at == 0` keyset with `"policy": "classical_witness"` containing the Nostr author's 32-byte x-only BIP-340 public key (`"alg": "secp256k1-schnorr"`), yielding a stable `oap-pub:blake3:<digest>`.
3. **Map Content Identity & Guard Against Truncated File Lists:** When complete per-file SHA-256 hashes are present (and declared total byte size equals the sum of inline file sizes), compute `oap:tree:sha256:<digest>` and embed the verbatim signed NIP-01 event under `provenance.nostr_event` (`"sig_mode": "bridged_nostr_nip01"`, `"verification_tier": "classical_verified"`). Events with missing file hashes or compacted partial file lists retain their legacy torrent entry with `content_id` unresolved.
4. **Separate Mutable Trackers/Magnets:** Emit `btih` / `btmh` magnets and trackers as linked `location` records rather than baking mutable trackers into the immutable manifest.

---

## 6. Protocol Identity Convention

Official OAP protocol advisories, test-vector announcements, and reference relay lists use NIP-05 identifier `_@openarchiveprotocol.org` served from `openarchiveprotocol.org/.well-known/nostr.json`.
