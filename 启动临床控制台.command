#!/bin/zsh
set -eu
ROOT_DIR="${0:A:h}"
APP_BUNDLE="$ROOT_DIR/clinical-console/src-tauri/target/release/bundle/macos/脑机双模电刺激.app"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if [[ -d "$APP_BUNDLE" ]]; then
  exec open "$APP_BUNDLE"
fi
cd "$ROOT_DIR/clinical-console"
export CARGO_NET_OFFLINE=true
exec /opt/homebrew/bin/npm run tauri dev
