from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QIcon


def resource_root() -> Path:
    """Pasta onde ficam os assets empacotados (dev ou PyInstaller onedir)."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass)
        # onedir: EXE ao lado de _internal/
        exe_dir = Path(sys.executable).resolve().parent
        internal = exe_dir / "_internal"
        return internal if internal.is_dir() else exe_dir
    return Path(__file__).resolve().parent.parent


def brand_asset(*parts: str) -> Path:
    return resource_root().joinpath("treblo_app", "assets", *parts)


def brand_icon() -> QIcon:
    """Ícone da marca: prefere ICO multi-tamanho; cai para PNG."""
    icon = QIcon()
    ico = brand_asset("treblo-mark.ico")
    png = brand_asset("treblo-mark.png")
    if ico.is_file():
        icon = QIcon(str(ico))
    if icon.isNull() and png.is_file():
        icon = QIcon(str(png))
    return icon
