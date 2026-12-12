#!/bin/zsh
# Usage: ./lab.sh [--shot out.png --seconds N]     the Lab app; run ./run.sh in another window for it to watch
D="$(cd "$(dirname "$0")" && pwd)"
PYTHONUNBUFFERED=1 exec "$D/venv/bin/python" "$D/lab_main.py" "$@"
