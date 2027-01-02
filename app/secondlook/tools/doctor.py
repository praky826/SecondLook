"""The checking tool: what works on this laptop.

    python -m secondlook.tools.doctor [--save]

It waits a few seconds so you can switch to the window to check (for example a
test mail open in "Gmail (SecondLook)"), then prints numbers and yes/no only.
--save also writes what was found, including screen text, to the data folder.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import os
import platform
import sys
import time

from .. import paths
from ..mail import gmail

KEY_SETTINGS = ("OPENAI_API_KEY", "OPENAI_MODEL", "INFERENCE_API_KEY",
                "INFERENCE_BASE_URL", "INFERENCE_MODEL", "SECONDLOOK_AI_PROVIDER")
WAIT_SECONDS = 5


def set_dpi_awareness() -> None:
    """The same per-monitor setting Qt uses, so all numbers are physical pixels."""
    import ctypes

    user32 = ctypes.WinDLL("user32")
    user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))


def camera_status() -> str:
    """Opens the camera and reads one picture, which is thrown away."""
    try:
        import cv2

        # Opened the way input/webcam.py does it: default method, then DirectShow.
        camera = cv2.VideoCapture(0)
        if not camera.isOpened():
            camera.release()
            camera = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        try:
            if not camera.isOpened():
                return "did NOT open"
            ok, frame = camera.read()
            if not ok:
                return "opens, but gave no picture"
            dark = " (very dark)" if frame.mean() < 20 else ""
            return f"opens, {frame.shape[1]}x{frame.shape[0]}{dark}"
        finally:
            camera.release()
    except Exception as error:
        return f"could not be checked: {type(error).__name__}"


def width_report(reported: float | None) -> list[str]:
    """The width of the screen that the gaze calculation will use, in plain words."""
    from ..input.webcam import usable_width_mm

    used = usable_width_mm(reported)
    if reported is None:
        said = "Screen width: Windows did not say"
    else:
        said = f"Screen width reported by Windows: {reported:.0f} mm ({reported / 10:.1f} cm)"
    if used != reported:
        said += f". SecondLook will use {used:.0f} mm ({used / 10:.1f} cm) instead"
    return [said, "  Measure the lit part of the screen from left to right with a ruler. "
                  "If it differs by more than 1 cm, please report both numbers."]


def mail_report(page, size: tuple[int, int] | None = None) -> list[str]:
    """What the reply flow's own reader gets from this page: yes/no and lengths."""
    if not gmail.is_gmail(page):
        return ["Gmail in front: no (mail text not checked)"]
    length = len(gmail.mail_text(page))
    found = f"yes, {length} characters" if length else "no"
    return ["Gmail in front: yes",
            f"Mail text found: {found}",
            f"Reply button found: {'yes' if gmail.reply_button(page, size) else 'no'}"]


def _check_windows() -> dict:
    """Scan and read the window in front. Returns what --save writes."""
    from ..win import desktop, filters, uia, windows

    width, height = windows.screen_size()
    print(f"Screen: {width}x{height} physical pixels")
    dump: dict = {"screen": [width, height]}
    try:
        from ..input.webcam import reported_width_mm

        reported = reported_width_mm()
        dump["screen_width_mm"] = reported
        for line in width_report(reported):
            print(line)
    except Exception as error:
        print(f"Screen width: could not be checked ({type(error).__name__})")
    try:
        reader = uia.reader()
    except Exception as error:
        print(f"UI Automation: could not start ({type(error).__name__})")
        return dump
    try:
        keeper = filters.IdKeeper()
        desktop.scan(reader, keeper)        # a browser may only wake up now
        time.sleep(1.0)
        snapshot, reports = desktop.scan(reader, keeper)
    except Exception as error:
        print(f"Scan: failed ({type(error).__name__})")
    else:
        print(f"Window in front: {snapshot.process or 'none'}")
        print("Clickable things per window:")
        for r in reports:
            note = f"  SKIPPED: {r.error}" if r.error else ""
            print(f"  {r.kind:8} {r.process or '?':28} {r.found:4}  "
                  f"{r.ms:6.0f} ms{note}")
        print(f"Targets after removing doubles: {len(snapshot.targets)}")
        print(f"Scan time: {snapshot.scan_ms:.0f} ms")
        dump["snapshot"] = dataclasses.asdict(snapshot)
    try:
        start = time.monotonic()
        page = desktop.read_front_page(reader)
        took = (time.monotonic() - start) * 1000
    except Exception as error:
        print(f"Reading the window: failed ({type(error).__name__})")
    else:
        total = sum(len(n.name) for n in page.nodes if n.role == "text")
        print(f"Reading the window: {len(page.nodes)} elements, "
              f"{total} characters of text, {took:.0f} ms")
        for line in mail_report(page, (width, height)):
            print(line)
        dump["page"] = dataclasses.asdict(page)
    return dump


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="secondlook.tools.doctor",
                                     description="Check what works here.")
    parser.add_argument("--save", action="store_true",
                        help="write a local dump (it contains screen text)")
    args = parser.parse_args(argv)
    on_windows = sys.platform == "win32"

    print("SecondLook check")
    print(f"Python: {platform.python_version()}")
    dump: dict = {}
    if on_windows:
        set_dpi_awareness()
        import ctypes

        print(f"Windows: {platform.release()} (build {platform.version()})")
        scale = ctypes.WinDLL("user32").GetDpiForSystem() / 96
        print(f"Scaling: {scale * 100:.0f}%")
        print(f"Switch to the window you want checked. Scanning in "
              f"{WAIT_SECONDS} seconds...", flush=True)
        time.sleep(WAIT_SECONDS)
        dump = _check_windows()
        print(f"Camera: {camera_status()}")
    else:
        print(f"This is {platform.system()}, not Windows. NOT checked here: Windows "
              "version, scaling, screen size and width, camera, clickable things, scan time, "
              "mail text.")

    print("Key settings (present or not; values are never shown):")
    for name in KEY_SETTINGS:
        print(f"  {name}: {'yes' if os.environ.get(name) else 'no'}")

    if args.save:
        if not dump:
            print("Nothing to save.")
        else:
            target = paths.data_dir() / f"doctor-{time.strftime('%Y%m%d-%H%M%S')}.json"
            target.write_text(json.dumps(dump, indent=1), encoding="utf-8")
            print(f"WARNING: this file contains text from your screen. Do not share "
                  f"it or commit it. Delete it when done:\n  {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
