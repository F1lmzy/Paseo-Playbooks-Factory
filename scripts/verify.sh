#!/usr/bin/env bash
set -euo pipefail
export PATH="$PATH:$HOME/.cargo/bin"
exec python3 -B "$(dirname "$0")/verify.py"
