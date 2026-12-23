#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
[ -f AGENTS.local.md ] || exit 0
if [ ! -e .git ] || ! command -v git >/dev/null; then
    echo 'Haven: use a Git clone to enable the handoff check.' >&2
    exit 0
fi
if git config --get core.hooksPath >/dev/null; then
    echo 'Haven: custom hooks path preserved. Integrate tools/check-handoff.sh manually.' >&2
    exit 0
fi
hook=$(git rev-parse --git-path hooks/pre-commit)
if [ -e "$hook" ] || [ -L "$hook" ]; then
    if ! cmp -s tools/check-handoff.sh "$hook" || [ ! -x "$hook" ]; then
        echo 'Haven: existing hook preserved. Integrate tools/check-handoff.sh manually.' >&2
    fi
    exit 0
fi
mkdir -p "$(dirname "$hook")"
(set -C; cat tools/check-handoff.sh > "$hook")
[ -x "$hook" ] || chmod +x "$hook"
echo 'Haven handoff check installed.'
