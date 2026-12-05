#!/usr/bin/env bash
# Double-click to start the radio (macOS/Linux). Needs uv: https://docs.astral.sh/uv/
set -e
cd "$(dirname "$(readlink -f "$0")")"  # follows links, so an alias/link elsewhere still works
[ -f pyproject.toml ] || { echo "This launcher only works inside the radio's project folder."
    echo "To start it from e.g. the Desktop, use an alias (Finder: right-click > Make Alias), not a copy."; exit 1; }
command -v uv >/dev/null || { echo "uv is not installed. Install it with: brew install uv"; exit 1; }

uv run -m radio.import_words --auto || echo "Word import skipped (see message above)."
uv run -m radio
