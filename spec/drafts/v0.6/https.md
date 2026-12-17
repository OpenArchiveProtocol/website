# HTTPS mirrors and resumable downloads

**Profile ID:** `oap.https@1.0`  
**Status:** Working Draft · v0.6-draft.2

This optional distribution profile serves artifact bytes. HTTP sync separately exchanges catalog records.

## 1. Endpoint

```json
{"transport":"https","url":"https://mirror.example/archive/weights.bin"}
```

The absolute HTTPS URL selects a blob, or a directory base ending in `/` for a tree. Reject credentials and fragments. Directory bases MUST omit queries. Resolve only paths from the verified tree, encoding each component independently. Reject traversal, separators within components and NUL. Never depend on a server directory listing.

## 2. Fetch

Validate the origin certificate. Apply local network restrictions to every target, including redirects. Reject downgrade to HTTP and do not forward credentials across origins. Send `Accept-Encoding: identity` and reject other content encodings. Bound response size against the manifest when known and enforce local limits otherwise.

## 3. Resume

Follow [RFC 9110 range semantics](https://www.rfc-editor.org/rfc/rfc9110.html#name-range-requests). Keep partial bytes with the final URL, a strong ETag and the expected content ID. For a retained prefix of N bytes, request `Range: bytes=N-` with `If-Range` set to the saved strong ETag. Restart when the URL changes or no strong validator exists.

| Response | Action |
| --- | --- |
| 206 | Require a single matching Content-Range starting at N, the same strong validator, consistent total size and the exact declared byte count before appending. |
| 200 | Discard the partial prefix and treat the response as a fresh transfer. |
| 416 | Verify a possibly complete local copy or restart from zero. Never append the error body. |
| Other or malformed | Stop the transfer and try another endpoint within the retry budget. |

## 4. Completion

Recompute the full blob ID or verify each path, size and digest against the authenticated tree and check its root. Never accept an ETag as the OAP digest. Expose bytes as verified only after the final check. A mismatched mirror does not invalidate other locations.
