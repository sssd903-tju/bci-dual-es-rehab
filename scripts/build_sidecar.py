"""Build the native one-file bridge and stage it for Tauri externalBin."""

import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def host_triple() -> str:
    version = subprocess.check_output(["rustc", "-vV"], text=True)
    for line in version.splitlines():
        if line.startswith("host: "):
            return line.split()[1]
    raise RuntimeError("Missing host triple in rustc -vV")


def main() -> None:
    triple = host_triple()
    suffix = ".exe" if os.name == "nt" else ""
    env = os.environ.copy()
    env["PYINSTALLER_CONFIG_DIR"] = str(ROOT / "build" / "pyinstaller-cache")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "packaging/bci_tcm_bridge.spec",
        ],
        cwd=ROOT,
        env=env,
        check=True,
    )
    target = ROOT / "clinical-console/src-tauri/binaries" / f"bci-tcm-bridge-{triple}{suffix}"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "dist" / f"bci-tcm-bridge{suffix}", target)
    target.chmod(target.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    print(target)


if __name__ == "__main__":
    main()
