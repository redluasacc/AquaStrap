#!/usr/bin/env bash
set -Eeuo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if [[ ! -f LICENSE || -f LICENSE_PENDING ]]; then
    printf 'Publishing is blocked pending original code/artwork rights confirmation. See THIRD_PARTY.md.\n' >&2
    exit 1
fi
command -v gh >/dev/null || { echo 'Install GitHub CLI, then run gh auth login using its browser flow.' >&2; exit 1; }
gh auth status >/dev/null 2>&1 || { echo 'Run gh auth login using the browser flow. Do not paste a token into chat.' >&2; exit 1; }
git rev-parse --is-inside-work-tree >/dev/null
[[ -z "$(git status --porcelain)" ]] || { echo 'Review and commit your changes before publishing.' >&2; exit 1; }
if git remote get-url origin >/dev/null 2>&1; then
    echo 'An origin remote already exists. Review it and push manually; this script will not overwrite it.' >&2
    exit 1
fi
gh repo create AquaStrap --public --description 'AquaStrap version RIP — a Linux launcher and configuration app' --source=. --remote=origin --push
