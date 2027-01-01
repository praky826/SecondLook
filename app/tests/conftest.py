"""Shared fixtures. Tests never touch the real data folder or a real screen."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from secondlook.fake.desktop import FakeDesktop
from secondlook.fake.source import ScriptedSource


class FakeClock:
    """Time that moves only when a test says so."""

    def __init__(self, start: float = 1000.0) -> None:
        self.time = start

    def __call__(self) -> float:
        return self.time

    def advance(self, seconds: float) -> float:
        self.time += seconds
        return self.time


@pytest.fixture(autouse=True)
def data_folder(tmp_path, monkeypatch):
    folder = tmp_path / "data"
    monkeypatch.setenv("SECONDLOOK_DATA", str(folder))
    return folder


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def desktop(clock):
    return FakeDesktop(clock=clock)


@pytest.fixture
def source():
    return ScriptedSource()
