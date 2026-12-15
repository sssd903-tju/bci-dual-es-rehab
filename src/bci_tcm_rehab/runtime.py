"""Read-only resources and writable runtime state for the bridge."""

import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sys


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resolve_resource_path(relative_path: str) -> Path:
    root = Path(sys._MEIPASS) if is_frozen() else Path(__file__).resolve().parents[2]
    return root / relative_path


def resolve_app_data_dir(explicit: Path | None = None) -> Path:
    override = explicit or os.getenv("BCI_TCM_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    if sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    elif sys.platform == "win32":
        base = Path(os.getenv("LOCALAPPDATA") or Path.home() / "AppData/Local")
    else:
        base = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share")
    return base / "bci-tcm-rehab"


def ensure_runtime_dirs(data_dir: Path) -> dict[str, Path]:
    paths = {"data_dir": data_dir}
    for name in ("recordings", "logs", "configs"):
        paths[name] = data_dir / name
        paths[name].mkdir(parents=True, exist_ok=True)
    return paths


def configure_logging(log_dir: Path) -> Path:
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / "bridge.log"
    rotating = RotatingFileHandler(path, maxBytes=2 * 1024**2, backupCount=3, encoding="utf-8")
    rotating.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    root = logging.getLogger()
    for handler in root.handlers[:]:
        if handler.name in ("bridge.file", "bridge.stderr"):
            root.removeHandler(handler)
            handler.close()
    rotating.name = "bridge.file"
    console.name = "bridge.stderr"
    root.addHandler(rotating)
    root.addHandler(console)
    root.setLevel(logging.INFO)
    return path
