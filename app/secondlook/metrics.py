"""One JSON line per logged event, in the data folder.

Each line: {"time": seconds since 1970, "event": name, "numbers": {...},
"session": id of this run, "learning": true or false}. Names and numbers only,
never text from the screen.
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

from . import paths

FILE_NAME = "metrics.jsonl"


class Metrics:
    """Use log() as the engine's log function."""

    def __init__(self, learning: bool, path: Path | None = None) -> None:
        self.learning = learning
        self.path = Path(path) if path else paths.data_dir() / FILE_NAME
        self.session = uuid.uuid4().hex[:12]

    def log(self, event: str, **numbers: float) -> None:
        line = json.dumps({
            "time": round(time.time(), 3),
            "event": str(event),
            "numbers": {k: v for k, v in numbers.items() if isinstance(v, (int, float))},
            "session": self.session,
            "learning": self.learning,
        })
        try:
            with open(self.path, "a", encoding="utf-8") as out:
                out.write(line + "\n")
        except OSError:
            pass        # counting must never stop the app
