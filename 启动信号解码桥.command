#!/bin/zsh
set -eu
cd "${0:A:h}"
export PYTHONPATH="$PWD/eeg-bridge"
exec /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 -m eeg_bridge.server
