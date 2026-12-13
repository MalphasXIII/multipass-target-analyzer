#!/bin/bash
# Lance l'application. Au premier lancement, installe les bibliothèques.
cd "$(dirname "$0")" || exit 1
if [ ! -f .venv/ok ]; then
  python3 -c 'import sys; sys.exit(sys.version_info < (3,9))' || { echo "Il faut Python 3.9 ou plus récent (python.org)."; exit 1; }
  python3 -m venv .venv && .venv/bin/pip install --upgrade pip && .venv/bin/pip install -r requirements.txt && touch .venv/ok || exit 1
fi
.venv/bin/python -m multipass
