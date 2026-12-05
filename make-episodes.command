#!/usr/bin/env bash
# Double-click to render radio episodes for your phone (macOS/Linux). Needs uv: https://docs.astral.sh/uv/
# From a terminal you can also pass options straight through, e.g. ./make-episodes.command -n 3 -m 30
set -e
cd "$(dirname "$(readlink -f "$0")")"  # follows links, so an alias/link elsewhere still works
[ -f pyproject.toml ] || { echo "This launcher only works inside the radio's project folder."
    echo "To start it from e.g. the Desktop, use an alias (Finder: right-click > Make Alias), not a copy."; exit 1; }
command -v uv >/dev/null || { echo "uv is not installed. Install it with: brew install uv"; exit 1; }

args=("$@")
if [ ${#args[@]} -eq 0 ]; then
    read -r -p "How many episodes? [1] " count
    [[ "$count" =~ ^[1-9][0-9]*$ ]] || count=1
    args=(-n "$count")
fi

uv run -m radio.import_words --auto || echo "Word import skipped (see message above)."
uv run -m radio.episodes "${args[@]}"
