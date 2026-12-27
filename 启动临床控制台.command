#!/bin/zsh
set -eu
ROOT_DIR="${0:A:h}"
APP_BUNDLE="$ROOT_DIR/clinical-console/src-tauri/target/release/bundle/macos/脑机双模电刺激.app"
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.cargo/bin:$PATH"
if [[ -f "$APP_BUNDLE/Contents/Info.plist" && -x "$APP_BUNDLE/Contents/MacOS/bci-dual-es-console" ]]; then
  exec open "$APP_BUNDLE"
fi
cd "$ROOT_DIR/clinical-console"
export CARGO_NET_OFFLINE=true
exec npm run tauri dev
