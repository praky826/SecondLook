"""Numbers from the metrics file: ``python -m secondlook.tools.report``.

Eye actions are the logged long blinks (clicks and scroll steps) and widens.
A blink that did nothing is not logged, so it is not counted. Clicks made after
a widen are "corrected"; the app cannot know which clicks were wrong.
"""
from __future__ import annotations

import argparse
import json
import statistics
import time
from dataclasses import dataclass, field
from pathlib import Path

from .. import metrics, paths

MIN_SESSIONS = 3            # on each side, before learning on and off are compared
SHOWN = 12                  # newest sessions listed in the table
NO_DATA = "No data yet: use SecondLook first, then run this again."
NOT_ENOUGH = "not enough data to compare"


@dataclass
class Session:
    id: str
    learning: bool
    started: float
    blinks: int = 0
    widens: int = 0
    clicks: int = 0
    corrected: int = 0
    one_dots: int = 0
    drafts: list[tuple[float, int]] = field(default_factory=list)  # seconds, actions
    miss_px: float | None = None        # the latest gaze check, eyes only
    miss_share: float | None = None
    real_clicks: int = 0                # not on our own screens
    replies: int = 0
    checked: bool = False               # a gaze check was run
    dev_check: bool = False

    @property
    def actions(self) -> int:
        return self.blinks + self.widens

    @property
    def used(self) -> bool:
        """Real use: not empty, and not only a run of the gaze check."""
        if self.dev_check:
            return False
        if self.checked:
            return bool(self.real_clicks or self.replies)
        return self.actions > 0 or self.replies > 0


def read_events(path: Path) -> list[dict]:
    """The usable lines of the metrics file; a missing file gives none."""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return []
    events = []
    for line in text.splitlines():
        try:
            event = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if (isinstance(event, dict) and isinstance(event.get("session"), str)
                and isinstance(event.get("event"), str)
                and isinstance(event.get("time"), (int, float))):
            numbers = event.get("numbers")
            event["numbers"] = ({k: v for k, v in numbers.items()
                                 if isinstance(v, (int, float))}
                                if isinstance(numbers, dict) else {})
            events.append(event)
    return events


def sessions(events: list[dict]) -> list[Session]:
    """One Session per run of the app, oldest first. Events are in file order."""
    found: dict[str, Session] = {}
    open_replies: dict[str, tuple[float, int]] = {}   # start time, actions before
    for event in events:
        key, name, numbers = event["session"], event["event"], event["numbers"]
        s = found.get(key)
        if s is None:
            s = found[key] = Session(key, bool(event.get("learning")), event["time"])
        if name == "click":
            s.blinks += 1
            if numbers.get("corrected"):
                s.corrected += 1
            if not numbers.get("confirm"):
                s.clicks += 1
                if not numbers.get("screen"):
                    s.real_clicks += 1
        elif name == "scroll":
            s.blinks += 1
        elif name == "widen":
            s.widens += 1
        elif name == "one_dot" and not numbers.get("setup"):
            s.one_dots += 1
        elif name == "reply_start":
            s.replies += 1
            # Starting again drops an unfinished reply.
            open_replies[key] = (event["time"], s.actions)
        elif name == "draft_saved" and key in open_replies:
            since, before = open_replies.pop(key)
            s.drafts.append((max(0.0, event["time"] - since), s.actions - before))
        elif name == "gaze_check":
            s.checked = True
            if numbers.get("dev"):
                s.dev_check = True
            elif "miss_px" in numbers:
                s.miss_px = numbers["miss_px"]
                s.miss_share = numbers.get("miss_share")
    return sorted(found.values(), key=lambda s: s.started)


def _number(value: float | None, digits: int = 0) -> str:
    return "-" if value is None else f"{value:.{digits}f}"


def _mean(values: list) -> float | None:
    return statistics.fmean(values) if values else None


def _table(shown: list[Session]) -> list[str]:
    head = ("started", "learn", "actions", "widens", "corrected", "one-dot",
            "drafts", "s/draft", "miss px")
    rows = [head]
    for s in shown:
        try:
            when = time.strftime("%d %b %H:%M", time.localtime(s.started))
        except (OverflowError, OSError, ValueError):
            when = "?"
        rows.append((when, "on" if s.learning else "off", str(s.actions), str(s.widens),
                     str(s.corrected), str(s.one_dots), str(len(s.drafts)),
                     _number(_mean([seconds for seconds, _ in s.drafts])),
                     _number(s.miss_px)))
    widths = [max(len(row[i]) for row in rows) for i in range(len(head))]
    return ["  ".join(cell.rjust(width) for cell, width in zip(row, widths))
            for row in rows]


# name, decimals, value for one session (None: the session has none)
MEASURES = (
    ("widens per click", 2, lambda s: s.widens / s.clicks if s.clicks else None),
    ("clicks corrected, %", 0, lambda s: 100 * s.corrected / s.clicks if s.clicks else None),
    ("eye actions per draft", 1, lambda s: _mean([actions for _, actions in s.drafts])),
    ("seconds per draft", 0, lambda s: _mean([seconds for seconds, _ in s.drafts])),
    ("gaze miss, px", 0, lambda s: s.miss_px),
)


def _compare(used: list[Session]) -> list[str]:
    sides = [[s for s in used if s.learning], [s for s in used if not s.learning]]
    on, off = (len(side) for side in sides)
    title = f"Learning on ({on} sessions) and off ({off} sessions):"
    if min(on, off) < MIN_SESSIONS:
        return [title, f"  {NOT_ENOUGH} (at least {MIN_SESSIONS} sessions on each side)"]
    lines = [title + " average of the sessions"]
    for name, digits, value in MEASURES:
        cells = []
        for side in sides:
            values = [v for v in (value(s) for s in side) if v is not None]
            cells.append((_mean(values), len(values)))
        if min(count for _, count in cells) < MIN_SESSIONS:
            lines.append(f"  {name}: {NOT_ENOUGH}")
            continue
        (a, an), (b, bn) = cells
        lines.append(f"  {name}: on {_number(a, digits)} (from {an}), "
                     f"off {_number(b, digits)} (from {bn})")
    lines.append("  With learning off, what was learned earlier is still used.")
    return lines


def build_report(path: Path, people: int | None = None) -> str:
    found = sessions(read_events(path))
    if not found:
        return NO_DATA
    used = [s for s in found if s.used]
    who = str(people) if people else "not recorded (add --people N)"
    lines = _table(found[-SHOWN:])
    if len(found) > SHOWN:
        lines.insert(0, f"The newest {SHOWN} of {len(found)} runs:")
    latest = next((s for s in reversed(found) if s.miss_px is not None), None)
    if latest is None:
        lines += ["", "Latest gaze miss: no gaze check yet (run gaze_check.bat)."]
    else:
        share = ("" if latest.miss_share is None
                 else f", {latest.miss_share * 100:.1f}% of the screen width")
        lines += ["", f"Latest gaze miss: {latest.miss_px:.0f} px{share}."]
    lines += [""] + _compare(used)
    lines += ["",
              f"These numbers rest on {len(used)} sessions with real use "
              f"({len(found)} runs in the file). People: {who}.",
              "Developer-mode and made-up-desktop runs are counted like real ones, "
              "except developer-mode gaze checks."]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="secondlook.tools.report",
                                     description="Accuracy and progress numbers.")
    parser.add_argument("--file", type=Path, help="a metrics file (default: your own)")
    parser.add_argument("--people", type=int,
                        help="how many people used it; the app does not record this")
    args = parser.parse_args(argv)
    try:
        print(build_report(args.file or paths.data_dir() / metrics.FILE_NAME, args.people))
    except OSError as error:
        print(f"The numbers could not be read: {type(error).__name__}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
