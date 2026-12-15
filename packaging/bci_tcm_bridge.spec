# Paths in datas and scripts are relative to this spec.
from pathlib import Path

root = Path(SPECPATH).parent
analysis = Analysis(
    ["bridge_entry.py"],
    pathex=[str(root / "src")],
    datas=[("../configs/default_system.json", "configs")],
    hiddenimports=[
        "numpy.linalg", "numpy.random", "numpy.typing",
        "scipy.linalg", "scipy.signal", "scipy.special",
    ],
    excludes=["tkinter", "matplotlib", "PyQt5", "PyQt6", "PySide2", "PySide6"],
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    [],
    name="bci-tcm-bridge",
    console=True,
    upx=False,
    strip=False,
)
