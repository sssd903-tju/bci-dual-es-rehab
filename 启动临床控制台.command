#!/bin/zsh
set -eu
cd "${0:A:h}/clinical-console"
export PATH="/opt/homebrew/bin:$PATH"
echo "智针脑康 · http://127.0.0.1:5173"
exec npm run dev
