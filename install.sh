#!/usr/bin/env bash
# Agent Skill Manager - bootstrap installer (macOS/Linux).
#
# Usage:
#   ./install.sh                                  # install for Kilo (global)
#   ./install.sh --agent claude                   # install for Claude Code
#   ./install.sh --agent codex                    # install for OpenAI Codex
#   ./install.sh --tag <reviewed-tag>
set -euo pipefail

AGENT="kilo"
REPO="${AGENT_SKILL_MANAGER_REPO:-https://github.com/Foxdim/agent-skill-manager.git}"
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

case "$AGENT" in
  kilo|claude|codex|openclaw|hermes) ;;
  *) echo "unknown agent: $AGENT" >&2; exit 1 ;;
esac
command -v git >/dev/null 2>&1 || { echo "error: git is required" >&2; exit 1; }
PY="$(command -v python3 || command -v python || true)"
[[ -n "$PY" ]] || { echo "error: Python 3 is required" >&2; exit 1; }
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else "Python 3.10+ required")'

if [[ -z "$DEST" ]]; then
  case "$AGENT" in
    claude) SKILLS_ROOT="$HOME/.claude/skills" ;;
    codex) SKILLS_ROOT="$HOME/.codex/skills" ;;
    openclaw) SKILLS_ROOT="$HOME/.openclaw/skills" ;;
    hermes) SKILLS_ROOT="$HOME/.hermes/skills" ;;
    *) SKILLS_ROOT="$HOME/.agents/skills" ;;
  esac
  DEST="$SKILLS_ROOT/agent-skill-manager"
fi

SCRIPT="$DEST/scripts/skill_manager.py"
REF="${TAG:-$BRANCH}"

if [[ -d "$DEST/.git" ]]; then
  [[ "$(git -C "$DEST" config --get remote.origin.url)" == "$REPO" ]] || { echo "error: unexpected origin in $DEST" >&2; exit 1; }
  [[ -z "$(git -C "$DEST" status --porcelain)" ]] || { echo "error: preserve local changes in $DEST first" >&2; exit 1; }
  echo "updating existing install at $DEST ($REF)"
  if [[ -n "$TAG" ]]; then
    git -C "$DEST" fetch --tags origin
    git -C "$DEST" checkout --detach "refs/tags/$TAG"
  else
    git -C "$DEST" fetch origin "refs/heads/$BRANCH:refs/remotes/origin/$BRANCH"
    git -C "$DEST" checkout "$BRANCH"
    git -C "$DEST" merge --ff-only "origin/$BRANCH"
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

"$PY" "$SCRIPT" check --strict
if [[ "$AGENT" == kilo || "$AGENT" == claude ]]; then
  "$PY" "$SCRIPT" commands --agent "$AGENT" --scope global
fi

if [[ "$INIT" -eq 1 ]]; then
  INIT_ARGS=(init --agent "$AGENT")
  if [[ "$YES" -eq 1 ]]; then INIT_ARGS+=(--yes); fi
  for s in "${SKILLS[@]}"; do INIT_ARGS+=(--skill "$s"); done
  "$PY" "$SCRIPT" "${INIT_ARGS[@]}"

  if [[ "${#SKILLS[@]}" -gt 0 ]]; then
    SYNC_ARGS=(sync --no-deps)
    if [[ "$YES" -eq 1 ]]; then SYNC_ARGS+=(--yes); fi
    "$PY" "$SCRIPT" "${SYNC_ARGS[@]}"
  fi
fi

echo ""
echo "done. manager installed at: $DEST"
echo "next steps:"
echo "  $PY \"$SCRIPT\" list"
echo "  /skill-manager-init (Kilo / Claude Code) or $PY \"$SCRIPT\" init"
