"""Saved calibration: a JSON file of numbers only, never pictures."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

from .. import paths
from .features import FEATURE_COUNT

VERSION = 1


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
    """The saved calibration, or None if there is none or it is broken."""
    try:
        data = json.loads(Path(path or calibration_file()).read_text(encoding="utf-8"))
        if data["version"] != VERSION:
            return None
        pairs = ("screen", "straight", "place", "offset")
        good = (all(_numbers(data[name], 2) for name in pairs)
                and _numbers([data["normal"]], 1)
                and (data["wide"] is None or _numbers([data["wide"]], 1))
                and len(data["rows"]) == len(data["targets"]) > 0
                and all(_numbers(r, FEATURE_COUNT) for r in data["rows"])
                and all(_numbers(t, 2) for t in data["targets"])
                and all(len(e) == 3 and _numbers(e[0], FEATURE_COUNT)
                        and _numbers(e[1], 2) and _numbers([e[2]], 1) and e[2] > 0
                        for e in data["learned"]))
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None
    return data if good else None
