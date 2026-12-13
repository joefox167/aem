#!/usr/bin/env bash
# Verify the app and shared engineering configuration.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

py=python3
if [[ -n "${TASK_RUNTIME_DIR:-}" && -x "$TASK_RUNTIME_DIR/venv/bin/python" ]]; then
  py="$TASK_RUNTIME_DIR/venv/bin/python"
elif [[ -x .venv/bin/python ]]; then
  py=.venv/bin/python
fi

case "${1:-}" in
  --secrets)
    exec gitleaks git --redact --no-banner .
    ;;
  ""|--all|--ci)
    if [[ "${1:-}" == --ci && -n "${AEM_VERIFY_BASE:-}" ]] &&
       git cat-file -e "$AEM_VERIFY_BASE^{commit}" 2>/dev/null; then
      git diff --check "$AEM_VERIFY_BASE" HEAD
    else
      git diff --check HEAD
    fi
    AEM_CHECK_PYTHON="$py" scripts/check.sh
    "$py" -I scripts/engineering/validate.py
    "$py" -I scripts/tests/test_engineering.py
    if [[ "${1:-}" == --all || "${1:-}" == --ci ]]; then
      "$py" -m pip_audit --skip-editable --progress-spinner off
    fi
    if [[ "${1:-}" == --all ]]; then
      scripts/verify.sh --secrets
    fi
    ;;
  *)
    echo "usage: scripts/verify.sh [--all | --ci | --secrets]" >&2
    exit 2
    ;;
esac
