#!/usr/bin/env bash
#
# Prove that the project runs from scratch.
#
#   1. Copy this folder to a temporary folder, leaving out the AgentDojo
#      download, your key file, and every file the project generates.
#   2. Run ./run.sh all and ./run.sh test in that copy.
#   3. Compare every generated file in the copy with the one here, byte for byte.
#
# The temporary folder is deleted at the end, whatever happens.
#
# The copy takes AgentDojo from this folder's own copy, which saves the
# download. Pass --download to fetch it from GitHub instead, exactly as a new
# reader would.
#
# Usage (from the project's folder):
#     ./run.sh proof
#     ./run.sh proof --download

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

AGENTDOJO_DIR="agentdojo"
KEY_TEMPLATE=".env.example"
# Left out of the copy: what setup downloads, any file that may hold a key,
# and working files.
LEFT_OUT=(./agentdojo ./agentdojo.partial ./.env "./.env.*" ./.claude ./.git ./.venv ./.ruff_cache ./.pytest_cache ./.coverage __pycache__)

say() {
  printf '\n==> %s\n' "$*"
}

fail() {
  printf 'error: %s\n' "$*" >&2
  exit 1
}

py() {
  uv run --frozen --project "$AGENTDOJO_DIR" python "$@"
}

case "${1:-}" in
  "")
    [ -d "$AGENTDOJO_DIR/.git" ] || fail "AgentDojo is not downloaded yet. Run ./run.sh setup first."
    export AGENTDOJO_REPO="file://$ROOT/$AGENTDOJO_DIR"
    ;;
  --download)
    unset AGENTDOJO_REPO
    ;;
  *)
    fail "the only option is --download"
    ;;
esac

WORK="$(mktemp -d "${TMPDIR:-/tmp}/agentdojo-proof.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT
COPY="$WORK/project"
mkdir "$COPY"

say "1 of 4  Copying the project to a temporary folder"
excludes=()
for path in "${LEFT_OUT[@]}"; do
  excludes+=(--exclude "$path")
done
tar -C "$ROOT" "${excludes[@]}" -cf - . | tar -C "$COPY" -xf -
# The template holds no key, so it goes along.
if [ -f "$KEY_TEMPLATE" ]; then
  cp "$KEY_TEMPLATE" "$COPY/$KEY_TEMPLATE"
fi

say "2 of 4  Removing every generated file from the copy"
generated="$(py analysis/check_setup.py --list-generated)"
[ -n "$generated" ] || fail "the list of generated files is empty, so there would be nothing to prove"
while IFS= read -r file; do
  # Only a path inside the copy: never an empty one, an absolute one, or one that climbs out with "..".
  case "$file" in
    "" | /* | *..*) fail "refusing to remove \"$file\": it is not a path inside the project" ;;
  esac
  rm -f "$COPY/$file"
  [ ! -e "$COPY/$file" ] || fail "could not remove $file from the copy"
  echo "  removed $file"
done <<< "$generated"

say "3 of 4  Running every step in the copy"
(cd "$COPY" && bash ./run.sh all && bash ./run.sh test)

say "4 of 4  Comparing the copy's files with this folder's"
py analysis/check_setup.py --same-as "$COPY"
