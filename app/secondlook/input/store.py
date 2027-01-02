"""Saved calibration: a JSON file of numbers only, never pictures."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

from .. import paths
from .features import FEATURE_COUNT

# 2: features no longer depend on the head, and the head's place is saved. A version 1
# file has no head place, so it cannot be converted: it is ignored and setup runs again.
VERSION = 2


def calibration_file() -> Path:
    return paths.data_dir() / "calibration.json"


def save(data: dict, path: Path | None = None) -> None:
    """Write the calibration. Raises OSError if it cannot be written."""
    target = Path(path or calibration_file())
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    part.write_text(json.dumps({"version": VERSION, **data}), encoding="utf-8")
    os.replace(part, target)


def _numbers(value, count: int) -> bool:
    return (isinstance(value, list) and len(value) == count
            and all(isinstance(v, (int, float)) and math.isfinite(v) for v in value))


def load(path: Path | None = None) -> dict | None:
    """The saved calibration, or None if there is none, it is broken or it is old."""
    try:
        data = json.loads(Path(path or calibration_file()).read_text(encoding="utf-8"))
        if data["version"] != VERSION:
            return None
        count = len(data["rows"])
        good = (count > 0
                and _numbers(data["screen"], 2) and min(data["screen"]) > 0
                and _numbers(data["straight"], 2) and _numbers(data["home"], 6)
                and _numbers([data["normal"], data["width_mm"]], 2)
                and data["width_mm"] > 0
                and (data["wide"] is None or _numbers([data["wide"]], 1))
                and (data["lid"] is None or _numbers(data["lid"], FEATURE_COUNT))
                and len(data["directions"]) == count
                and _numbers(data["weights"], count)
                and min(data["weights"]) >= 0 and sum(data["weights"]) > 0
                and all(_numbers(r, FEATURE_COUNT) for r in data["rows"])
                and all(_numbers(d, 2) for d in data["directions"])
                and all(len(e) == 3 and _numbers(e[0], 2) and _numbers(e[1], 2)
                        and _numbers([e[2]], 1) and e[2] > 0 for e in data["looks"]))
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        return None
    return data if good else None
