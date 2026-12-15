"""Pause media players while a take is being recorded (MPRIS over the session bus).

The players a take paused are listed in ``/tmp/tabelhawhisper-media.json`` so that
``stop``, which runs in another process, resumes those and nothing else. Players are
kept by unique bus name (``:1.42``): a player that was restarted gets a new one.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import subprocess
from collections.abc import Iterator
from pathlib import Path

from whisper_core import _atomic_write_json, read_state

MEDIA_PATH = Path("/tmp/tabelhawhisper-media.json")
MPRIS_PREFIX = "org.mpris.MediaPlayer2."
PLAYER_IFACE = "org.mpris.MediaPlayer2.Player"
PLAYER_PATH = "/org/mpris/MediaPlayer2"
PROXY_NAME = f"{MPRIS_PREFIX}playerctld"  # mirrors another player, never one of its own
CALL_TIMEOUT_S = 0.5  # a hung player must not hold the recorder


def _busctl(*args: str) -> str | None:
    """Output of a ``busctl --user`` call, or None when it fails or times out."""
    cmd = ["busctl", "--user", "--json=short", *args]
    try:
        done = subprocess.run(
            cmd, capture_output=True, text=True, timeout=CALL_TIMEOUT_S, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def _players() -> list[str]:
    """Unique bus names of the running MPRIS players."""
    try:
        rows = json.loads(_busctl("list", "--acquired") or "[]")
    except json.JSONDecodeError:
        return []
    owners = [
        row.get("connection")
        for row in rows
        if row.get("name", "").startswith(MPRIS_PREFIX) and row["name"] != PROXY_NAME
    ]
    return list(dict.fromkeys(o for o in owners if o))


def _status(player: str) -> str | None:
    out = _busctl("get-property", player, PLAYER_PATH, PLAYER_IFACE, "PlaybackStatus")
    try:
        return json.loads(out)["data"] if out else None
    except (json.JSONDecodeError, KeyError):
        return None


def _send(player: str, method: str) -> None:
    _busctl("call", player, PLAYER_PATH, PLAYER_IFACE, method)


@contextlib.contextmanager
def _locked() -> Iterator[None]:
    with MEDIA_PATH.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def _read_paused() -> dict[str, list[str]]:
    """Players paused by each take that has not resumed them yet, keyed by its wav."""
    try:
        paused = json.loads(MEDIA_PATH.read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    return paused if isinstance(paused, dict) else {}


def _recording_wav() -> str | None:
    """The wav of the take being recorded right now, if any."""
    state = read_state()
    return state.get("wav") if state.get("state") in ("recording", "paused") else None


def pause_media(wav: str | None) -> None:
    """Pause every playing player for the take ``wav``.

    Does nothing when that take already ended: its ``stop`` may have run first, and
    nobody would resume the players.
    """
    with _locked():
        if wav is None or _recording_wav() != wav:
            return
        paused = _read_paused()
        for player in _players():
            if _status(player) != "Playing":
                continue
            # Written before pausing: a crash in between must not lose track of it.
            paused.setdefault(wav, []).append(player)
            _atomic_write_json(MEDIA_PATH, paused)
            _send(player, "Pause")


def resume_media(wav: str | None) -> None:
    """Resume the players paused for the take ``wav``, if they are still paused.

    When a newer take is already recording they are handed over to it instead, so
    the media does not come back in the middle of that take.
    """
    with _locked():
        paused = _read_paused()
        players = paused.pop(wav, []) if wav else []
        if not players:
            return
        newer = _recording_wav()
        if newer not in (None, wav):
            paused.setdefault(newer, []).extend(players)
            players = []
        _atomic_write_json(MEDIA_PATH, paused)
        for player in dict.fromkeys(players):
            if _status(player) == "Paused":
                _send(player, "Play")
