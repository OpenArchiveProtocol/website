#!/bin/sh
# Export versioned snapshots with their source commit IDs. Run with sibling spec and oap-go checkouts.
set -eu
cd "$(dirname "$0")"
out=$PWD
baseline=2635a9cc28516e7e1dbe2d814a356f70d22ba538
git -C ../spec archive --format=zip --prefix=spec/ -o "$out/spec.zip" "$baseline" \
  LICENSE README.md core.md profiles schemas vectors
git -C ../oap-go archive --format=zip --prefix=oap-go/ -o "$out/oap-go.zip" HEAD \
  .github/heading.svg LICENSE README.md go.mod go.sum conformance_test.go core adapters cmd
# Export one tree so the ZIP comment and every reconciled v0.6-draft.3 file share the same commit.
draft_ref=${SPEC_REF:-v0.6-draft.3}
git -C ../spec archive --format=zip --prefix=spec/ -o "$out/spec-v0.6.zip" "$draft_ref" \
  LICENSE README.md core.md profiles schemas vectors drafts/v0.6
unzip -oq spec-v0.6.zip 'spec/core.md' 'spec/LICENSE' 'spec/README.md' 'spec/profiles/*.md' 'spec/vectors/v0.5/*/vectors.json' 'spec/drafts/v0.6/*'
unzip -ojq spec-v0.6.zip 'spec/schemas/v0.5/*.json' -d schemas/v0.5
npm run build
