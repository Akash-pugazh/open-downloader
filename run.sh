#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if [[ ! -x .venv/bin/python ]]; then
    printf '%s\n' 'Create .venv first; see Ubuntu / WSL 2 setup in README.md.' >&2
    exit 1
fi
export PATH="$PWD/.venv/bin:$HOME/.local/bin:$HOME/.deno/bin:$PATH"
for tool in yt-dlp ffmpeg ffprobe deno; do
    if ! command -v "$tool" >/dev/null; then
        printf 'Missing %s; see Ubuntu / WSL 2 setup in README.md.\n' "$tool" >&2
        exit 1
    fi
done
exec .venv/bin/python server.py
