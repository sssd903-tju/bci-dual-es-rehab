#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="/opt/homebrew/bin:$PATH"
export CARGO_NET_OFFLINE=true
export npm_config_offline=true
python=/Library/Frameworks/Python.framework/Versions/3.11/bin/python3
PYTHONPATH=src "$python" -m unittest discover -s tests -v
"$python" scripts/build_sidecar.py
/opt/homebrew/bin/npm --prefix clinical-console run build
/opt/homebrew/bin/npm --prefix clinical-console run tauri -- build --bundles app,dmg
