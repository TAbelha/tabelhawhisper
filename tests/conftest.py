from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest

import whisper_media
import whisper_queue


@pytest.fixture
def qpaths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Point the queue at a temp dir and make sure no lock leaks between tests."""
    qdir = tmp_path / "queue"
    monkeypatch.setattr(whisper_queue, "QUEUE_DIR", qdir)
    monkeypatch.setattr(whisper_queue, "QUEUE_STATUS_PATH", tmp_path / "queue.json")
    yield qdir
    whisper_queue.release_worker_lock()


class FakeBus:
    """Session bus with MPRIS players, answering the way ``busctl --json=short`` does."""

    def __init__(self) -> None:
        self.owners: dict[str, str] = {}  # well-known name -> unique name
        self.status: dict[str, str] = {}  # unique name -> PlaybackStatus
        self.hung: set[str] = set()
        self.sent: list[tuple[str, str]] = []

    def add(self, name: str, owner: str, status: str) -> None:
        self.owners[name] = owner
        self.status[owner] = status

    def remove(self, owner: str) -> None:
        self.owners = {n: o for n, o in self.owners.items() if o != owner}
        self.status.pop(owner, None)

    def busctl(self, *args: str) -> str | None:
        if args[0] == "list":
            rows = [{"name": n, "connection": o} for n, o in self.owners.items()]
            return json.dumps([*rows, {"name": "org.freedesktop.DBus", "connection": None}])
        owner = args[1]
        if owner in self.hung or owner not in self.status:
            return None
        if args[0] == "get-property":
            return json.dumps({"type": "s", "data": self.status[owner]})
        method = args[-1]
        self.sent.append((owner, method))
        self.status[owner] = {"Pause": "Paused", "Play": "Playing"}[method]
        return ""


@pytest.fixture(autouse=True)
def bus(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeBus:
    """Autouse: no test may ever reach the real players or the real list file."""
    fake = FakeBus()
    monkeypatch.setattr(whisper_media, "_busctl", fake.busctl)
    monkeypatch.setattr(whisper_media, "MEDIA_PATH", tmp_path / "media.json")
    return fake
