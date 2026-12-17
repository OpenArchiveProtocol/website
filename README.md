# `website` — `openarchiveprotocol.org` Static Docs & Vanity Go Root

**Organization:** `https://github.com/OpenArchiveProtocol` (`website` repository)  
**Domain:** `openarchiveprotocol.org`  
**Design:** Zero-JavaScript static HTML, schema hosting, NIP-05 identity, and `<meta name="go-import">` vanity module routing (`openarchiveprotocol.org/oap`) decoupling Go imports from any single code forge (GitHub, Codeberg, Radicle).

## Layout

- `index.html` — Zero-JS protocol overview, `oap.core@0.5` architecture, and pluggable profile registry.
- `oap/index.html` — Go vanity module endpoint (`openarchiveprotocol.org/oap?go-get=1`).
- `.well-known/nostr.json` — NIP-05 protocol identity (`_@openarchiveprotocol.org`).
- `schemas/v0.5/` — Static JSON Schema hosting directory (`/.well-known/open-archive/v0.5/` compatible).
