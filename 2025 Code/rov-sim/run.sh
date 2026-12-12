#!/bin/zsh
# Usage: ./run.sh [--demo] [--shot out.png --seconds N] [--no-arm] [--no-remap]
D="$(cd "$(dirname "$0")" && pwd)"
PYTHONUNBUFFERED=1 exec "$D/venv/bin/python" "$D/sim_main.py" "$@"
