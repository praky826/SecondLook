"""Start with Windows: one entry in the current user's Run key. No administrator
rights. Off until someone turns it on.

Importing this file is safe anywhere; on other systems available() is False.
Windows also runs this file as a script (that is what the entry starts), so
only the standard library is imported at the top.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "SecondLook"
MAX_COMMAND = 260               # Windows ignores longer Run entries
NOT_AVAILABLE = "Start with Windows is only available on Windows."


def available() -> bool:
    return sys.platform == "win32"


def command() -> str:
    """What Windows runs at sign-in: this Python, without a console window."""
    if getattr(sys, "frozen", False):           # a packaged SecondLook.exe
        return f'"{sys.executable}"'
    python = Path(sys.executable)
    windowless = python.with_name("pythonw.exe")
    if windowless.is_file():
        python = windowless
    return f'"{python}" "{Path(__file__).resolve()}"'


def is_on() -> bool:
    if not available():
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            winreg.QueryValueEx(key, NAME)
    except OSError:
        return False
    return True


def set_on(on: bool) -> None:
    """Raises OSError if it could not be done."""
    if not available():
        raise OSError(NOT_AVAILABLE)
    import winreg

    if on:
        line = command()
        if len(line) > MAX_COMMAND:
            raise OSError("The SecondLook folder's path is too long.")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, line)
        return
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, NAME)
    except FileNotFoundError:
        pass                                    # already off


def _launch() -> None:
    """Start SecondLook from the Run entry: no folder, console or arguments."""
    app = Path(__file__).resolve().parents[2]
    sys.path[0] = str(app)                      # instead of this file's folder
    os.chdir(app)
    for name in ("stdout", "stderr"):           # pythonw has neither
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
    from secondlook.__main__ import main

    raise SystemExit(main([]))


if __name__ == "__main__":
    _launch()
