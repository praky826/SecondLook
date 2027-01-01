"""The top-level windows on the screen and the primary screen's size.

Importing this file is safe anywhere; Windows is only touched inside functions.
Sizes are physical pixels once the process is per-monitor DPI aware (Qt does
that for the app; tools/doctor.py does it itself).
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from ..contracts import Rect

DESKTOP_CLASSES = ("Progman", "WorkerW")
TASKBAR_CLASS = "Shell_TrayWnd"
EXPLORER_CLASS = "CabinetWClass"
MENU_CLASSES = ("#32768", "Xaml_WindowedPopupClass",
                "Microsoft.UI.Content.PopupWindowSiteBridge", "ComboLBox")
TOOLTIP_CLASSES = ("tooltips_class32", "Xaml_ToolTip")

_GWL_STYLE, _GWL_EXSTYLE = -16, -20
_WS_POPUP = 0x80000000
_EX_TRANSPARENT, _EX_TOOLWINDOW, _EX_LAYERED = 0x20, 0x80, 0x80000
_DWM_FRAME_BOUNDS, _DWM_CLOAKED = 9, 14
_LWA_ALPHA = 2


@dataclass(frozen=True)
class WindowInfo:
    hwnd: int
    title: str
    process: str            # program file name, for example "chrome.exe"
    class_name: str
    rect: Rect
    pid: int
    popup: bool = False     # WS_POPUP style
    tool: bool = False      # WS_EX_TOOLWINDOW style


def pick_roots(windows: list[WindowInfo], foreground: int
               ) -> tuple[WindowInfo | None, list[WindowInfo]]:
    """From windows listed front to back: (the window in front, open popups).

    If the system's foreground window is not in the list (it is ours, or it
    just closed), the first ordinary window counts as the one in front.
    """
    front = next((w for w in windows if w.hwnd == foreground), None)
    if front is None:
        front = next((w for w in windows if not w.tool and not w.popup
                      and w.class_name != TASKBAR_CLASS), None)
    popups = []
    above = True
    for w in windows:
        if front is not None and w.hwnd == front.hwnd:
            above = False
            continue
        if w.class_name in TOOLTIP_CLASSES or w.class_name == TASKBAR_CLASS:
            continue
        own_popup = (above and front is not None and w.popup and w.pid == front.pid
                     and w.class_name not in DESKTOP_CLASSES)
        if w.class_name in MENU_CLASSES or own_popup:
            popups.append(w)
    return front, popups


def covers_for(windows: list[WindowInfo], hwnd: int) -> tuple[Rect, ...]:
    """The boxes of the windows further in front than hwnd."""
    boxes = []
    for w in windows:
        if w.hwnd == hwnd:
            break
        if w.class_name not in DESKTOP_CLASSES and w.class_name not in TOOLTIP_CLASSES:
            boxes.append(w.rect)
    return tuple(boxes)


# --- Windows calls -------------------------------------------------------------

def _user32():
    """A private handle, so other modules' argument types cannot clash."""
    import ctypes
    from ctypes import wintypes as wt

    u = ctypes.WinDLL("user32", use_last_error=True)
    u.GetForegroundWindow.restype = wt.HWND
    u.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
    u.IsWindowVisible.argtypes = u.IsIconic.argtypes = [wt.HWND]
    u.IsHungAppWindow.argtypes = [wt.HWND]
    u.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    u.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    u.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    u.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    u.GetLayeredWindowAttributes.argtypes = [
        wt.HWND, ctypes.POINTER(wt.DWORD), ctypes.POINTER(ctypes.c_ubyte),
        ctypes.POINTER(wt.DWORD)]
    u.FindWindowExW.argtypes = [wt.HWND, wt.HWND, wt.LPCWSTR, wt.LPCWSTR]
    u.FindWindowExW.restype = wt.HWND
    return u


def screen_size() -> tuple[int, int]:
    """The primary screen."""
    u = _user32()
    return (u.GetSystemMetrics(0), u.GetSystemMetrics(1))


def foreground() -> int:
    return _user32().GetForegroundWindow() or 0


def process_name(pid: int) -> str:
    import ctypes
    from ctypes import wintypes as wt

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    k.OpenProcess.restype = wt.HANDLE
    k.QueryFullProcessImageNameW.argtypes = [
        wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
    k.CloseHandle.argtypes = [wt.HANDLE]
    handle = k.OpenProcess(0x1000, False, pid)      # limited information only
    if not handle:
        return ""
    try:
        buffer = ctypes.create_unicode_buffer(1024)
        size = wt.DWORD(len(buffer))
        if not k.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return ""
        return buffer.value.rsplit("\\", 1)[-1]
    finally:
        k.CloseHandle(handle)


def list_windows(skip_pid: int | None = None) -> list[WindowInfo]:
    """Visible top-level windows, front to back.

    Leaves out cloaked, minimised, hung, see-through and empty windows, and our
    own process (the overlay).
    """
    import ctypes
    from ctypes import wintypes as wt

    skip_pid = os.getpid() if skip_pid is None else skip_pid
    u = _user32()
    dwm = ctypes.WinDLL("dwmapi")
    dwm.DwmGetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]

    handles: list[int] = []
    callback_type = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def collect(hwnd, _):
        handles.append(hwnd)
        return True

    u.EnumWindows.argtypes = [callback_type, wt.LPARAM]
    u.EnumWindows(callback_type(collect), 0)        # goes front to back

    found = []
    names: dict[int, str] = {}
    for hwnd in handles:
        if not u.IsWindowVisible(hwnd) or u.IsIconic(hwnd) or u.IsHungAppWindow(hwnd):
            continue
        pid = wt.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == skip_pid:
            continue
        cloaked = wt.DWORD()
        dwm.DwmGetWindowAttribute(hwnd, _DWM_CLOAKED, ctypes.byref(cloaked),
                                  ctypes.sizeof(cloaked))
        if cloaked.value:
            continue
        ex_style = u.GetWindowLongW(hwnd, _GWL_EXSTYLE)
        if ex_style & _EX_TRANSPARENT:
            continue
        if ex_style & _EX_LAYERED:
            alpha, flags = ctypes.c_ubyte(255), wt.DWORD()
            if (u.GetLayeredWindowAttributes(hwnd, None, ctypes.byref(alpha),
                                             ctypes.byref(flags))
                    and flags.value & _LWA_ALPHA and alpha.value == 0):
                continue
        box = wt.RECT()
        if dwm.DwmGetWindowAttribute(hwnd, _DWM_FRAME_BOUNDS, ctypes.byref(box),
                                     ctypes.sizeof(box)) != 0:
            if not u.GetWindowRect(hwnd, ctypes.byref(box)):
                continue
        if box.right <= box.left or box.bottom <= box.top:
            continue
        title = ctypes.create_unicode_buffer(512)
        u.GetWindowTextW(hwnd, title, len(title))
        class_name = ctypes.create_unicode_buffer(256)
        u.GetClassNameW(hwnd, class_name, len(class_name))
        if pid.value not in names:
            names[pid.value] = process_name(pid.value)
        found.append(WindowInfo(
            hwnd=hwnd, title=title.value, process=names[pid.value],
            class_name=class_name.value,
            rect=Rect(box.left, box.top, box.right - box.left, box.bottom - box.top),
            pid=pid.value,
            popup=bool(u.GetWindowLongW(hwnd, _GWL_STYLE) & _WS_POPUP),
            tool=bool(ex_style & _EX_TOOLWINDOW)))
    return found


def desktop_icons(windows: list[WindowInfo]) -> tuple[WindowInfo, int] | None:
    """(the desktop window, the handle of its icon list), if found."""
    u = _user32()
    for w in windows:
        if w.class_name in DESKTOP_CLASSES:
            view = u.FindWindowExW(w.hwnd, None, "SHELLDLL_DefView", None)
            if view:
                icons = u.FindWindowExW(view, None, "SysListView32", None)
                if icons:
                    return w, icons
    return None
