"""Which clicks need a second long blink (plan section 5). English words only.

There is deliberately no setting that switches this off.
"""
from __future__ import annotations

import re

from ..contracts import Target

RISKY_ROLES = ("button", "link", "menuitem")
_WORDS = re.compile(
    r"\b(send|delete|trash|discard|remove|empty|uninstall|pay|buy|purchase|checkout|"
    r"subscribe|place\s+order)\b", re.IGNORECASE)


def is_risky(target: Target) -> bool:
    return target.role in RISKY_ROLES and bool(_WORDS.search(target.name))


def risky_at_click(target: Target, others: tuple[Target, ...]) -> Target | None:
    """The risky thing a click at target's centre would press, or None.

    That is the target itself, or a risky button lying inside it under the
    click point."""
    if is_risky(target):
        return target
    point, box = target.rect.centre, target.rect
    for other in others:
        r = other.rect
        if (is_risky(other) and r.contains(point) and r.x >= box.x and r.y >= box.y
                and r.right <= box.right and r.bottom <= box.bottom):
            return other
    return None
