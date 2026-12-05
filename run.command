#!/usr/bin/env bash
# Double-click to start the radio (macOS/Linux). Needs uv: https://docs.astral.sh/uv/
set -e
cd "$(dirname "$0")"
command -v uv >/dev/null || { echo "uv is not installed. Install it with: brew install uv"; exit 1; }

uv run -m radio.import_words --auto || echo "Word import skipped (see message above)."
uv run -m radio
