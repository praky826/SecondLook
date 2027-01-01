"""Measure how far off the gaze is: ``python -m secondlook.tools.gaze_check``.

Starts SecondLook with the five check dots as its first screen and closes it
afterwards. Takes the same options as SecondLook itself.
"""
from __future__ import annotations

from ..__main__ import parse_args
from ..screens.gaze_check import GazeCheck


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    from .. import app          # Qt loads only now

    running = None
    screen = GazeCheck(lambda: running.qt.quit(), dev=args.dev)
    try:
        running = app.build(args, first_screen=screen)
        code = running.run()
    except app.CannotRun as error:
        print(error)
        return 1
    except Exception as error:
        where = app.write_error(error)
        print(app.PROBLEM + (f"\nDetails: {where}" if where else ""))
        return 1
    print(screen.result or "No gaze miss was measured.")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
