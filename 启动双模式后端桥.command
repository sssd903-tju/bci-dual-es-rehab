#!/bin/zsh
set -eu
cd "${0:A:h}"
export PYTHONPATH="$PWD/src"
exec /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 -m bci_tcm_rehab.bridge.server --host 127.0.0.1 --port 8780
