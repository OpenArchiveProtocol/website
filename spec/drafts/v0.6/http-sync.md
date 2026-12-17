# HTTP sync capability negotiation

**Profile ID:** `oap.http-sync@0.6`  
**Status:** v0.6 proposal

This proposal inherits the v0.5 HTTP sync operations, response encodings, object checks and ordering. It changes the URL prefix and capability declaration only.

## 1. Discovery

Request `GET /.well-known/open-archive/v0.6/node`. The node response retains the v0.5 fields and adds `spec_version`. The following fragment describes a node serving existing records with two new mirror types.

```json
{
  "spec_version": "0.6",
  "oap_version": "0.5",
  "profiles": ["oap.core@0.6", "oap.http-sync@0.6", "oap.https@1.0", "oap.ipfs@1.0"]
}
```

Advertise only implemented profiles. A server can relay signed records containing endpoints it does not implement.

## 2. Compatibility

Mount all inherited resources under the selected version prefix. On 404 or 410 a client MAY discover the v0.5 node independently. Never downgrade after a signature failure, TLS error or inconsistent response. Keep cursors scoped to origin, catalog namespace, version and filters. Establish a new cursor when switching versions and deduplicate by verified record ID.

## 3. Bootstrap

A client restoring a checkpoint MUST verify its authority, namespace and complete chain of required increments before applying updates. Use a cursor supplied by the same node for that snapshot. If none is available, replay from the beginning and deduplicate. A Bitcoin anchor sequence is not a sync cursor.
