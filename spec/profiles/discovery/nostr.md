# OAP Discovery Profile: Nostr (`Kind 13420` & `Kind 33420`)

**Profile ID:** `oap.nostr@1.0`  
**Requires:** `oap.core@0.5`  
**Status:** Working Draft  
**Date:** `2026-12-17`  
**Author:** `@xbtoshi`

---

## 1. Scope

This profile defines how OAP Core records (`keyset`, `manifest`, `event`, and `location`) are published, indexed, queried, and bridged over the Nostr relay protocol (NIP-01) without making Nostr a mandatory dependency of `oap.core@0.5`.

In accordance with the OAP Profile Guardrails:
- The Nostr event envelope (`pubkey`, `sig`, `tags`, `id`) acts purely as a **transport carrier and relay-filtering index**.
- Inner OAP records MUST still carry and be verified against their native OAP `publisher_id` (`oap-pub:blake3:...`) and OAP `signatures` per `oap.core@0.5` Section 7.2. Any Nostr relay operator or third-party courier MAY rebroadcast a valid signed OAP record under their own Nostr transport `pubkey` without altering publisher authenticity.

---

## 2. Event Kinds

`oap.nostr@1.0` allocates two distinct NIP-01 event kinds matching OAP's mutability boundary:

| Nostr Kind | NIP-01 Category | Carried OAP Objects | Delivery Modes | Relay Retention Semantics |
| :--- | :--- | :--- | :--- | :--- |
| **`13420`** | Regular (Append-Only, `10000 > k` or regular range `1000..9999` / `13420` check — see Section 2.1) | `keyset`, `manifest`, `event` | `"inline"` or `"ref"` (`oap-ref`) | Immutable / append-only history |
| **`33420`** | Addressable / Parameterized Replaceable (`30000 <= k < 40000`) | `location` | `"inline"` | Latest state per `(pubkey, kind, d-tag)` |

### 2.1 NIP-01 Range Note for `Kind 13420` vs. Replaceable Kinds

Note on NIP-01 kind ranges: in NIP-01, kinds `10000 <= kind < 20000` are treated by standard relays as *replaceable* (only latest per `pubkey` retained), whereas regular append-only events occupy `1000 <= kind < 10000` (or addressable `30000..39999` keyed by unique `d` tag). Therefore:

- Relays and clients implementing `Kind 13420` MUST either configure `13420` with **append-only retention** on OAP-aware relays OR, when publishing through generic NIP-01 relays that enforce `10000..19999` per-pubkey replacement, publishers MUST check relay NIP-11 policy and SHOULD mirror records via `oap.http-sync@0.5` (or evaluate migrating to a `1000..9999` regular kind / `d`-tagged addressable kind before `1.0` freeze during registry verification).

---

## 3. `Kind 13420`: Append-Only Catalog Records (`keyset`, `manifest`, `event`)

### 3.1 Payload Delivery Modes (`m` Tag)

Because many public Nostr relays cap event sizes between `16 KiB` and `64 KiB`—and hybrid post-quantum signatures (`ml-dsa-65` = 6,618 hex chars) plus inline file trees can approach relay limits—`Kind 13420` supports two `.content` encodings indicated by the `["m", "<mode>"]` tag:

1. **Inline Mode (`["m", "inline"]`):**
   - `.content` is the UTF-8 JSON serialization (RECOMMENDED: canonical RFC 8785 JCS) of the complete OAP `keyset`, `manifest`, or `event` object.
   - RECOMMENDED whenever the serialized Nostr event is `<= 16,384` bytes (including `tree_mode: "detached"` manifests).
2. **Reference Pointer Mode (`["m", "ref"]`):**
   - `.content` is a compact `< 512 byte` JSON `oap-ref` object (`oap.core@0.5` Section 7.5):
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
         "/.well-known/open-archive/v0.5/objects/oap-manifest:blake3:<64-char-hex>"
       ]
     }
     ```
   - Indexers resolve one or more `hints` (via `oap.http-sync@0.5` or `oap.blossom@1.0`), decode CBOR/JCS, and verify that the fetched object hashes to `target_id` and passes full OAP keyset signature checks.

### 3.2 Standard Indexable Tags on `Kind 13420`

Single-letter tags enable native NIP-01 `REQ` subscription filtering across unmodified Nostr relays, paired with descriptive OAP tags:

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

- `["oap", "0.5"]` — Protocol version marker.
- `["t_oap", "<keyset|manifest|event>"]` — OAP Core record type.
- `["m", "<inline|ref>"]` — Inline payload vs. `oap-ref` pointer.
- `["c_oap", "<content_id>"]` — Exact `oap:blob:...` or `oap:tree:...` identifier (present on `manifest` and content-bound `event` records).
- `["i_oap", "<logical_item_id>"]` — Logical item stream (`oap-item:...`).
- `["p_oap", "<publisher_id>"]` — Authoritative OAP `oap-pub:blake3:...` identifier.
- `["s_oap", "<slice_id>"]` — Repeated once per declared sub-tree slice in `content.slices`.

---

## 4. `Kind 33420`: Parameterized Replaceable `location` Heartbeats

Third-party seeders, Blossom mirrors, institutional HTTP caches, and original publishers advertise live endpoints using NIP-01 addressable events (`Kind 33420`):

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

Existing Nostr catalogs (such as `wss://relay.nostrface.co`) publish NIP-35 `kind:2003` torrent events signed by BIP-340 `secp256k1` `npub` keys and carrying file lists + `btih` / SHA-256 hashes.

Bridge importers convert a `kind:2003` event into native OAP records with **zero artifact re-downloading**:

1. **Synthesize Deterministic `classical_witness` Genesis Keyset:** Create a `sequence == 0` keyset with `"policy": "classical_witness"` containing the Nostr author's 32-byte x-only BIP-340 public key (`"alg": "secp256k1-schnorr"`), yielding a stable `oap-pub:blake3:<digest>`.
2. **Map Content Identity:** When per-file SHA-256 hashes or `canonical-v1.1` tree entries are available, compute `oap:tree:sha256:<digest>` (or `oap:blob:sha256:<digest>`) and label the ingested record `"verification_tier": "classical_verified"` with `"bridge_source": "nostr:kind:2003:<event_id>"` in `provenance`.
3. **Separate Mutable Trackers/Magnets:** Emit the `btih` / `btmh` magnet and tracker list as a linked `location` record rather than baking trackers into the immutable manifest.

---

## 6. Protocol Identity Convention

Official OAP protocol advisories, test-vector announcements, and reference relay lists use NIP-05 identifier `_@openarchiveprotocol.org` served from `openarchiveprotocol.org/.well-known/nostr.json`.
