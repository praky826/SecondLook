"""Start SecondLook: ``python -m secondlook``."""
from __future__ import annotations

import argparse
import importlib


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="secondlook",
        description="Control the computer with your eyes: look, long blink to click, "
                    "widen your eyes for the next one.")
    parser.add_argument("--dev", action="store_true",
                        help="developer mode: mouse = gaze, B = long blink, W = widen")
    parser.add_argument("--fake", action="store_true",
                        help="use a made-up desktop and inbox")
    parser.add_argument("--show-gaze", action="store_true",
                        help="draw a ring where the gaze is estimated")
    parser.add_argument("--no-learning", action="store_true",
                        help="do not learn from clicks")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        app = importlib.import_module(".app", __package__)
    except ModuleNotFoundError as error:
        if error.name != f"{__package__}.app":
            raise
        print("The app itself is not built yet (secondlook/app.py).")
        return 1
    app.build(args).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
