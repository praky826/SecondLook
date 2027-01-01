"""The guides name only things that exist, and nothing private is in the files."""
import importlib.util
import re
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1]
GUIDES = ("README.md", "DEMO.md", "TROUBLESHOOTING.md")
SKIP = {".venv", "__pycache__", ".pytest_cache", "build", "dist"}
FILE_NAME = re.compile(r"[\w.-]+\.(?:bat|ps1|py|md|txt)\b")
MODULE = re.compile(r"python -m (secondlook[\w.]*)")
PRIVATE_NAMES = re.compile(
    r"(\.(mp4|avi|mov|mkv|jpg|jpeg|png|task|jsonl|eml|mbox)$"
    r"|^(calibration.*|settings|doctor-.*)\.json$|^error\.log$|^\.env$)",
    re.IGNORECASE)
KEY_LIKE = re.compile(
    r"sk-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{30,}|ghp_[A-Za-z0-9]{30,}"
    r"|github_pat_[A-Za-z0-9_]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----")


def _files() -> list[Path]:
    """What belongs to the project: app/, without what installing or running makes."""
    return [p for p in APP.rglob("*")
            if p.is_file() and not SKIP & set(p.relative_to(APP).parts)]


def _text(name: str) -> str:
    return (APP / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("guide", GUIDES)
def test_every_file_named_in_a_guide_exists(guide):
    names = {p.name for p in _files()}
    missing = {name for name in FILE_NAME.findall(_text(guide)) if name not in names}
    assert not missing


@pytest.mark.parametrize("guide", GUIDES)
def test_every_command_in_a_guide_exists(guide):
    for module in MODULE.findall(_text(guide)):
        assert importlib.util.find_spec(module.rstrip(".")) is not None, module


def test_guides_link_the_download_and_say_windows_is_untested():
    assert "https://github.com/praky826/SecondLook" in _text("README.md")
    assert "untested" in _text("TROUBLESHOOTING.md")
    for guide in ("README.md", "DEMO.md", "TROUBLESHOOTING.md"):
        assert re.search(r"tried\s+on\s+Windows", _text(guide)), guide


def test_no_video_calibration_or_mail_files():
    assert [str(p) for p in _files() if PRIVATE_NAMES.search(p.name)] == []


def test_no_key_like_text():
    found = [str(p) for p in _files()
             if KEY_LIKE.search(p.read_text(encoding="utf-8", errors="ignore"))]
    assert found == []
