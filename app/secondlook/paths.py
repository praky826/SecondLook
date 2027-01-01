"""Where SecondLook keeps its files on this computer (never inside the code)."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def data_dir() -> Path:
    """The data folder, created if needed. SECONDLOOK_DATA overrides it."""
    override = os.environ.get("SECONDLOOK_DATA")
    if override:
        folder = Path(override)
    elif sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA")
        folder = (Path(local) if local else Path.home() / "AppData" / "Local") / "SecondLook"
    else:
        folder = Path.home() / ".local" / "share" / "secondlook"
    folder.mkdir(parents=True, exist_ok=True)
    return folder
