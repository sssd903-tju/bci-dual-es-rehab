#!/bin/zsh
set -eu
cd "${0:A:h}/clinical-console"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
exec /opt/homebrew/bin/npm run dev -- --open
