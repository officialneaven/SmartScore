#!/bin/zsh
cd "$(dirname "$0")"
if [ ! -d .venv ]; then echo "No .venv yet. Run run_scorelocal_mac.sh first."; exit 1; fi
source .venv/bin/activate
python check_engine.py
printf '\nDiagnostic saved to: %s\n' "$(pwd)/logs/engine_diagnostic.json"
