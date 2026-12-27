#!/usr/bin/env bash
# Kaynak koddan çalıştırma: ilk seferde .venv kurar.
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
fi
exec .venv/bin/python -m sadetarama "$@"
