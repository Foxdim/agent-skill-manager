#!/usr/bin/env bash
# Brain Army: use the bundled installer locally or stream it when run via curl.
set -euo pipefail

python=$(command -v python3 || command -v python || true)
if [[ -z "$python" ]]; then
  echo 'Brain Army requires Python 3.10+.' >&2
  exit 1
fi
if [[ -n "${BASH_SOURCE[0]:-}" ]]; then
  installer="$(dirname "${BASH_SOURCE[0]}")/install.py"
  if [[ -f "$installer" ]]; then
    exec "$python" -I "$installer" "$@"
  fi
fi
curl -fsSL https://raw.githubusercontent.com/Foxdim/brain-army/main/install.py | "$python" -I - "$@"
