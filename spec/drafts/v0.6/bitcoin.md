# Bitcoin recovery and independent discovery

**Profile ID:** `oap.bitcoin-opreturn@0.6`  
**Status:** v0.6 proposal

Proposed wire change for testing before genesis. No production deployment is implied. The v0.5 anchoring profile supplies the base layout, baton spend rule and recursive digest.

## 1. Envelope

Dispatch by the first four bytes. Decode `4f415005` only as v0.5. The new magic `4f415006` selects the following rules. Never reinterpret an old slug as a locator.

| Offset | Meaning |
| --- | --- |
| 0–3 | New magic and envelope version |
| 4–22 | Inherit v0.5 mode, domain, namespace tag, sequence, count and hash selector |
| 23 | Preserve bits 0, 2 and 3. Bit 1 now signals a locator. Bits 4–7 MUST be zero. |
| 24–55 | Unchanged v0.5 recursive commitment, including its original domain separator |
| 56–59 | With a locator, four ASCII bytes `BTIH` |
| 60–79 | Raw 20-byte BitTorrent v1 infohash, in displayed hex order |

Modes 1 and 2 MUST set bit 1 and carry exactly 80 bytes. Modes 3 and 4 MUST clear it and carry exactly 56 bytes. Other modes, lengths and locator tags are unsupported and MUST NOT advance a verified tip. This first encoding supports BitTorrent only. A full CID does not fit this field. Never truncate a CID.

## 2. Bundle and locator

For each full or incremental checkpoint, package exactly one file named `checkpoint.oap.cbor` using the canonical BitTorrent 1.1 hybrid directory layout with root name `oap-checkpoint`. Virtual padding is excluded from the file count. Compute the locator from the final bencoded info dictionary. The bundle MUST NOT include its own torrent locator or current transaction ID.

Obtain metadata via the swarm using the v1 infohash. Verify that the info dictionary matches the locator and enforce the expected layout and size budget. The locator assists discovery only. It does not authorize content. Alternative HTTPS or IPFS sources MAY supply the identical bundle bytes.

## 3. Restore

1. Begin with a trusted genesis transaction, namespace and publisher authority. Follow confirmed baton spends on the selected chain. Reject sequence gaps and unapproved resets.
2. Locate the latest full checkpoint on that lineage and all later increments. Require a new full snapshot after at most eleven increments. Stop if any required bundle is unavailable.
3. For each bundle in order, check its bytes against the corresponding commitment using the previous on-chain digest and transaction ID, with zero predecessors at genesis. Validate the checkpoint signatures, key history, namespace, sequence and computed catalog roots. A snapshot with insufficient authority history requires a separately trusted key history.
4. Apply only to staged state. Publish the restored catalog after the final root matches. This recovers catalog records. Model files still need reachable mirrors.

## 4. Explorer integration

An observer such as opreturn.xyz can index block hash, height, transaction ID, first input outpoint, baton output, header and locator. Validate the transaction layout before checking the v0.5 baton rule. Track tips by network and trusted genesis, never by the short namespace tag alone. Roll back orphaned records and replay the replacement branch on reorganization.

Expose chain continuity separately from bundle verification. An unfamiliar genesis is a candidate. A reset is a claim until independently authorized. A chain-only observer MUST NOT report a verified catalog or post-quantum signature based solely on flags. Suppress automatic recovery links for untrusted lineages.
