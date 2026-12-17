#!/bin/sh
# Export versioned snapshots with their source commit IDs. Run with sibling spec and oap-go checkouts.
set -eu
cd "$(dirname "$0")"
out=$PWD
baseline=d78bad62d5f043db6d1824fc9b3b9454ddce8cbf
git -C ../spec archive --format=zip --prefix=spec/ -o "$out/spec.zip" "$baseline" \
  LICENSE README.md core.md profiles schemas vectors
git -C ../oap-go archive --format=zip --prefix=oap-go/ -o "$out/oap-go.zip" HEAD \
  .github/heading.svg LICENSE README.md go.mod go.sum conformance_test.go core adapters cmd
unzip -oq spec.zip 'spec/core.md' 'spec/LICENSE' 'spec/profiles/*.md' 'spec/vectors/v0.5/*/vectors.json'
unzip -ojq spec.zip 'spec/schemas/v0.5/*.json' -d schemas/v0.5
# Export one tree so the ZIP comment and every draft file share the same commit.
draft_ref=${SPEC_REF:-v0.6-draft.2}
git -C ../spec archive --format=zip --prefix=spec/ -o "$out/spec-v0.6.zip" "$draft_ref" \
  LICENSE README.md core.md profiles schemas vectors drafts/v0.6
unzip -oq spec-v0.6.zip 'spec/README.md' 'spec/drafts/v0.6/*'
npm run build
