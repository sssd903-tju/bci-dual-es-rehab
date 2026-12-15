$ErrorActionPreference = "Stop"
Push-Location (Join-Path $PSScriptRoot "..")
$previousPythonPath = $env:PYTHONPATH
$previousOffline = $env:CARGO_NET_OFFLINE
$previousNpmOffline = $env:npm_config_offline
try {
    $env:CARGO_NET_OFFLINE = "true"
    $env:npm_config_offline = "true"
    $env:PYTHONPATH = "src"
    py -3.11 -X utf8 -m unittest discover -s tests -v
    if ($LASTEXITCODE -ne 0) { throw "Python tests failed" }
    $env:PYTHONPATH = $previousPythonPath
    py -3.11 scripts/build_sidecar.py
    if ($LASTEXITCODE -ne 0) { throw "Sidecar build failed" }
    npm.cmd --prefix clinical-console run build
    if ($LASTEXITCODE -ne 0) { throw "Frontend build failed" }
    npm.cmd --prefix clinical-console run tauri -- build --bundles msi,nsis
    if ($LASTEXITCODE -ne 0) { throw "Windows bundling failed" }
} finally {
    $env:PYTHONPATH = $previousPythonPath
    $env:CARGO_NET_OFFLINE = $previousOffline
    $env:npm_config_offline = $previousNpmOffline
    Pop-Location
}
