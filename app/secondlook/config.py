"""The user's settings and the tuning numbers."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import paths


@dataclass(frozen=True)
class Tuning:
    """Every number from plan section 5. Use the shared instance T."""

    # Eye actions
    blink_seconds_short: float = 0.35
    blink_seconds_medium: float = 0.45
    blink_seconds_long: float = 0.7
    widen_factor_easy: float = 0.5
    widen_factor_normal: float = 0.65
    widen_factor_firm: float = 0.8
    widen_seconds: float = 0.45
    # Gaze and glow
    max_candidates: int = 5
    candidate_radius: float = 260.0     # px, from the gaze to a target's edge
    centre_weight: float = 0.05         # rank = edge distance + this x centre distance
    glow_switch_seconds: float = 0.12
    release_distance: float = 320.0     # px from where the widen happened
    release_seconds: float = 0.4
    blink_lookback_seconds: float = 0.1
    # Clicking
    scan_max_age_seconds: float = 2.5   # since the scan finished; older: no click
    small_target_px: float = 400.0      # smaller targets teach the model
    correction_weight: int = 3
    max_examples: int = 200
    # Correction
    zoom_factor: float = 1.7
    zoom_misses: int = 2
    zoom_seconds: float = 8.0
    one_dot_misses: int = 5             # misses in a row
    setup_offer_seconds: float = 60.0   # as many again this soon: offer setup
    menu_close_misses: int = 2
    # Setup
    setup_dots: int = 13
    settle_seconds: float = 0.7
    measure_seconds: float = 0.9
    widen_retries: int = 1
    # Side bar, confirm and messages
    scroll_notches: int = 3
    scroll_idle_seconds: float = 10.0
    confirm_seconds: float = 5.0
    message_seconds: float = 4.0
    flash_seconds: float = 0.3
    ticks_per_second: int = 30


T = Tuning()

BLINK_SECONDS = {"short": T.blink_seconds_short, "medium": T.blink_seconds_medium,
                 "long": T.blink_seconds_long}
WIDEN_FACTORS = {"easy": T.widen_factor_easy, "normal": T.widen_factor_normal,
                 "firm": T.widen_factor_firm}
COLOURS = ("yellow", "blue", "green")
SIZES = ("normal", "large")


@dataclass
class Settings:
    blink: str = "medium"       # a key of BLINK_SECONDS
    widen: str = "normal"       # a key of WIDEN_FACTORS
    colour: str = "yellow"      # glow colour, one of COLOURS
    size: str = "normal"        # glow size, one of SIZES
    ai: bool = True             # AI replies on
    consent: dict[str, bool] = field(default_factory=dict)  # per provider name
    first_run_done: bool = False

    @property
    def blink_seconds(self) -> float:
        return BLINK_SECONDS[self.blink]

    @property
    def widen_factor(self) -> float:
        return WIDEN_FACTORS[self.widen]

    @staticmethod
    def file() -> Path:
        return paths.data_dir() / "settings.json"

    @classmethod
    def load(cls, path: Path | None = None) -> Settings:
        """Read the settings. A missing or broken file, or a bad value, gives
        the default."""
        settings = cls()
        try:
            data = json.loads(Path(path or cls.file()).read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            return settings
        if not isinstance(data, dict):
            return settings
        choices = {"blink": BLINK_SECONDS, "widen": WIDEN_FACTORS,
                   "colour": COLOURS, "size": SIZES}
        for name, allowed in choices.items():
            value = data.get(name)
            if isinstance(value, str) and value in allowed:
                setattr(settings, name, value)
        for name in ("ai", "first_run_done"):
            if isinstance(data.get(name), bool):
                setattr(settings, name, data[name])
        consent = data.get("consent")
        if isinstance(consent, dict):
            settings.consent = {k: v for k, v in consent.items() if isinstance(v, bool)}
        return settings

    def save(self, path: Path | None = None) -> None:
        target = Path(path or self.file())
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_name(target.name + ".part")
        part.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        os.replace(part, target)
