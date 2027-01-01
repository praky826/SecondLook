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
    app = importlib.import_module(".app", __package__)     # Qt loads only now
    try:
        return app.build(args).run()
    except app.CannotRun as error:
        print(error)
    except Exception as error:
        where = app.write_error(error)
        print(app.PROBLEM + (f"\nDetails: {where}" if where else ""))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
