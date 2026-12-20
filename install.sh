#!/usr/bin/env bash
# FOXDIM Agent Skill Manager - bootstrap installer (macOS/Linux).
#
# Usage:
#   ./install.sh                                  # install for Kilo (global)
#   ./install.sh --agent claude                   # install for Claude Code
#   ./install.sh --agent codex                    # install for OpenAI Codex
#   curl -fsSL https://raw.githubusercontent.com/Foxdim/agent-skill-manager/v2.0.2/install.sh | bash -s -- --tag v2.0.2
set -euo pipefail

AGENT="kilo"
REPO="${FOXDIM_SKILLS_REPO:-https://github.com/Foxdim/agent-skill-manager.git}"
BRANCH="main"
TAG=""
DEST=""
SKILLS=()
INIT=0
YES=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --agent) AGENT="$2"; shift 2 ;;
    --repo) REPO="$2"; shift 2 ;;
    --branch) BRANCH="$2"; shift 2 ;;
    --tag) TAG="$2"; shift 2 ;;
    --dest) DEST="$2"; shift 2 ;;
    --skill) SKILLS+=("$2"); shift 2 ;;
    --init) INIT=1; shift ;;
    --yes) YES=1; shift ;;
    -h|--help) grep '^#' "$0" | head -20; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 1 ;;
  esac
done

command -v git >/dev/null 2>&1 || { echo "error: git is required" >&2; exit 1; }
PY="$(command -v python3 || command -v python || true)"
[[ -n "$PY" ]] || { echo "error: Python 3 is required" >&2; exit 1; }

if [[ -z "$DEST" ]]; then
  case "$AGENT" in
    claude) SKILLS_ROOT="$HOME/.claude/skills" ;;
    codex) SKILLS_ROOT="$HOME/.codex/skills" ;;
    openclaw) SKILLS_ROOT="$HOME/.openclaw/skills" ;;
    hermes) SKILLS_ROOT="$HOME/.hermes/skills" ;;
    *) SKILLS_ROOT="$HOME/.agents/skills" ;;
  esac
  DEST="$SKILLS_ROOT/agent-skill-manager"
  LEGACY_DEST="$SKILLS_ROOT/foxdim-skill-manager"
  if [[ ! -e "$DEST" && -d "$LEGACY_DEST/.git" ]]; then
    echo "migrating legacy directory $LEGACY_DEST -> $DEST"
    mv "$LEGACY_DEST" "$DEST"
  fi
fi

SCRIPT="$DEST/scripts/foxdim_skills.py"
REF="${TAG:-$BRANCH}"

if [[ -d "$DEST/.git" ]]; then
  echo "updating existing install at $DEST ($REF)"
  if [[ -n "$TAG" ]]; then
    git -C "$DEST" fetch --tags origin
    git -C "$DEST" checkout "$TAG"
  else
    git -C "$DEST" checkout "$BRANCH"
    git -C "$DEST" pull --ff-only
  fi
else
  if [[ -e "$DEST" ]]; then
    echo "error: destination exists but is not a git checkout: $DEST" >&2
    exit 1
  fi
  mkdir -p "$(dirname "$DEST")"
  echo "cloning $REPO ($REF) -> $DEST"
  git clone --depth 1 --branch "$REF" "$REPO" "$DEST"
fi

"$PY" "$SCRIPT" check

if [[ "$INIT" -eq 1 ]]; then
  INIT_ARGS=(init --agent "$AGENT")
  if [[ "$YES" -eq 1 ]]; then INIT_ARGS+=(--yes); fi
  for s in "${SKILLS[@]}"; do INIT_ARGS+=(--skill "$s"); done
  "$PY" "$SCRIPT" "${INIT_ARGS[@]}"

  if [[ "${#SKILLS[@]}" -gt 0 ]]; then
    SYNC_ARGS=(sync)
    if [[ "$YES" -eq 1 ]]; then SYNC_ARGS+=(--yes); fi
    "$PY" "$SCRIPT" "${SYNC_ARGS[@]}"
  fi
fi

echo ""
echo "done. manager installed at: $DEST"
echo "next steps:"
echo "  $PY \"$SCRIPT\" list"
echo "  $PY \"$SCRIPT\" init"
