#!/usr/bin/env bash
set -euo pipefail

# PUBLIC repositories only.
# Never use this script for private repositories, authenticated URLs, tokens, or write/push operations.
# It is intentionally a manual helper and does not rewrite global git config or repository remotes.

MIRROR_BASE="${EGAB_GITHUB_MIRROR:-https://hub.gitmirror.com/}"
DRY_RUN=0

usage() {
  cat >&2 <<'EOF'
Usage:
  scripts/public_clone_mirror.sh [--dry-run] [--mirror MIRROR_BASE] https://github.com/OWNER/REPO[.git] DEST

Safety:
  PUBLIC repositories only.
  Never use this script for private repositories, SSH URLs, authenticated URLs, tokens, or push/write operations.
EOF
}

if [[ "${1:-}" == "--dry-run" ]]; then
  DRY_RUN=1
  shift
fi

if [[ "${1:-}" == "--mirror" ]]; then
  MIRROR_BASE="${2:-}"
  shift 2
fi

if [[ $# -ne 2 ]]; then
  usage
  exit 2
fi

URL="$1"
DEST="$2"

if [[ "$URL" == git@* || "$URL" == ssh://* ]]; then
  echo "Refusing private or SSH-style repositories. Use this helper only for public HTTPS GitHub repositories." >&2
  exit 2
fi

if [[ "$URL" == *"@github.com"* || "$URL" == *"ghp_"* || "$URL" == *"gho_"* || "$URL" == *"github_pat_"* ]]; then
  echo "Refusing authenticated or token-bearing URLs." >&2
  exit 2
fi

if [[ ! "$URL" =~ ^https://github\.com/[^/]+/[^/]+(\.git)?$ ]]; then
  echo "Refusing non-GitHub or non-repository URL. Expected https://github.com/OWNER/REPO[.git]." >&2
  exit 2
fi

case "$MIRROR_BASE" in
  */) ;;
  *) MIRROR_BASE="${MIRROR_BASE}/" ;;
esac

MIRRORED_URL="${MIRROR_BASE}${URL}"

if [[ "$DRY_RUN" -eq 1 ]]; then
  printf 'git clone %q %q\n' "$MIRRORED_URL" "$DEST"
  exit 0
fi

GIT_TERMINAL_PROMPT=0 git clone "$MIRRORED_URL" "$DEST"
