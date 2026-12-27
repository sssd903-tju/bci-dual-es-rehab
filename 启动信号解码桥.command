#!/bin/zsh
set -eu
cd "${0:A:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
export PYTHONPATH="$PWD/eeg-bridge"
unset EEG_BRIDGE_PARENT_PIPE
PYTHON="/Library/Frameworks/Python.framework/Versions/3.11/bin/python3"
[[ -x "$PYTHON" ]] || PYTHON=python3
exec "$PYTHON" -m eeg_bridge.server "$@"
