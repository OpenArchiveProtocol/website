<img src="./.github/heading.svg" alt="Open Archive Protocol" width="100%">

# Website and documentation

The static site for Open Archive Protocol. Read the working draft, inspect real test vectors and follow a signed NostrFace event from its file list to a verifiable tree ID.

[Homepage](index.html) · [Specification index](reference.html) · [Developer guide](start.html) · [Documentation renderer](render-docs.mjs)

## Preview locally

```sh
python3 -m http.server 8080 --bind 127.0.0.1
```

Open [the local site](http://127.0.0.1:8080/). All pages work without a build step. Node.js is needed only to regenerate the reader.

## Layout

- `index.html` — Zero-JavaScript overview, signed catalog example and profile registry.
- `oap/index.html` — Go vanity module endpoint (`openarchiveprotocol.org/oap?go-get=1`).
- `.well-known/nostr.json` — NIP-05 protocol identity (`_@openarchiveprotocol.org`).
- `schemas/v0.5/` — Static JSON Schema hosting directory (`/.well-known/open-archive/v0.5/` compatible).

## Local preview and updates

Open `index.html` directly or serve this directory as a static site. The overview links to the ecosystem roadmap, specification reference and CLI guide. All four pages share `style.css` and require no build or browser scripts.

Run `sh sync-spec.sh` from this directory with sibling `spec` and `oap-go` Git repositories to refresh the ZIP downloads, Markdown, JSON schemas and vectors using the pinned v0.5 spec commit, the v0.6-draft.2 spec tag and the committed Go HEAD. Requires Git, unzip and the build dependencies below. Review removed or renamed files separately and update the links in `reference.html`. For a local preview of the next committed spec revision use `SPEC_REF=HEAD sh sync-spec.sh`. The ZIPs contain their source commit IDs in the archive comment (`unzip -z`).

Before deploying, set the Go import metadata in `oap/index.html` to the confirmed public Git repository URL. The current organization URL is a placeholder.

## Rendering the specification

The fourteen reader pages are generated static HTML. Install Node.js and run `npm ci --ignore-scripts` once before regenerating. Run `npm run build` to render the local Markdown snapshot, or `sh sync-spec.sh` to refresh it from the sibling repositories and rebuild. Run from this directory. Commit the resulting HTML alongside the Markdown and serve only the tracked site files, excluding `node_modules/`.

The renderer uses Markdown-it, Highlight.js for JSON and KaTeX for native MathML. No browser JavaScript, remote fonts or runtime dependencies are required. Edit the original Markdown in the spec repository. For a new profile, also add its path and title to `render-docs.mjs` and link it from `reference.html`.

Raw Markdown and the source ZIP are always linked. After the GitHub mirror is public, build with `SPEC_GITHUB_REPO=OpenArchiveProtocol/spec npm run build` to include GitHub source and edit links to its main branch. Use the same variable with `sh sync-spec.sh` for subsequent refreshes.

## Visual assets

The homepage uses a locally hosted folio illustration generated with Google Stitch. Newsreader, IBM Plex Sans and IBM Plex Mono are served as Latin WOFF2 files from `fonts/`, with the original Fontsource package licenses alongside them. The NostrFace example uses case 0 in `spec/vectors/v0.5/05-nostr-kind2003-bridge/vectors.json`. Check its filenames, sizes and identifiers whenever replacing the baseline fixture.
