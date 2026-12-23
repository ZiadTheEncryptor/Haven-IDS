#!/bin/sh
# Check the index only. A dirty working copy is not sufficient.
set -eu
if git diff --cached --quiet --; then
    exit 0
fi
if git diff --cached --quiet -- README_AI.md || ! git show :README_AI.md | grep -q '^## Change log and evidence'; then
    echo 'Haven: update README_AI.md and stage it with this change (include dated verification notes).' >&2
    exit 1
fi
