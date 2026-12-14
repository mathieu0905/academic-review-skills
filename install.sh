#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILLS_DIR="${HOME}/.agents/skills"
PKG_DIR="${REPO_ROOT}/packages/p-accept"

echo "==> Symlinking skills into ${SKILLS_DIR}"
mkdir -p "${SKILLS_DIR}"
for skill in p-accept paper-review-evaluator sequential-reader-audit paper-framework-figure interactive-paper-revision; do
  ln -sfn "${REPO_ROOT}/skills/${skill}" "${SKILLS_DIR}/${skill}"
  echo "  linked ${SKILLS_DIR}/${skill} -> ${REPO_ROOT}/skills/${skill}"
done

echo "==> Installing p-accept Python CLI (editable, preserving configs/ & data/presets/)"
if command -v uv >/dev/null 2>&1; then
  uv tool install --force --editable "${PKG_DIR}"
elif command -v python3 >/dev/null 2>&1; then
  python3 -m pip install -e "${PKG_DIR}"
else
  echo "ERROR: Neither 'uv' nor 'python3' found. Please install uv or Python 3.10+ first." >&2
  exit 1
fi

P_ACCEPT_BIN=""
if command -v p-accept >/dev/null 2>&1; then
  P_ACCEPT_BIN="$(command -v p-accept)"
elif [[ -x "${HOME}/.local/bin/p-accept" ]]; then
  P_ACCEPT_BIN="${HOME}/.local/bin/p-accept"
fi

if [[ -n "${P_ACCEPT_BIN}" ]]; then
  echo "==> Verifying ${P_ACCEPT_BIN} presets"
  "${P_ACCEPT_BIN}" presets | head -n 8
  if ! command -v p-accept >/dev/null 2>&1; then
    echo ""
    echo "NOTE: '${HOME}/.local/bin' is not in your PATH."
    echo "Add this line to ~/.zshrc or ~/.bashrc:"
    echo '  export PATH="$HOME/.local/bin:$PATH"'
  fi
else
  echo "WARNING: p-accept binary not found on PATH or ~/.local/bin." >&2
  exit 1
fi

echo "==> Done!"
