"""Pausing players during a take and resuming only those the take paused."""

from __future__ import annotations

import io
from pathlib import Path
from types import SimpleNamespace

import pytest

import tabelhawhisper as tw
import whisper_core
from test_queue_flow import _recording, env  # noqa: F401
from whisper_core import load_config, read_state, write_state
from whisper_media import pause_media, resume_media

SPOTIFY = "org.mpris.MediaPlayer2.spotify"
BRAVE = "org.mpris.MediaPlayer2.brave.instance1"
A, B = "/tmp/a.wav", "/tmp/b.wav"


@pytest.fixture(autouse=True)
def state_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(whisper_core, "STATE_PATH", tmp_path / "state.json")


def _take(wav: str, state: str = "recording") -> None:
    write_state({"state": state, "wav": wav})


def test_playing_player_is_paused_then_resumed(bus) -> None:
    bus.add(SPOTIFY, ":1.5", "Playing")
    _take(A)
    pause_media(A)
    assert bus.status[":1.5"] == "Paused"
    _take(A, "transcribing")
    resume_media(A)
    assert bus.status[":1.5"] == "Playing"


def test_already_paused_player_is_never_touched(bus) -> None:
    bus.add(SPOTIFY, ":1.5", "Paused")
    bus.add(BRAVE, ":1.6", "Playing")
    _take(A)
    pause_media(A)
    _take(A, "transcribing")
    resume_media(A)
    assert bus.status == {":1.5": "Paused", ":1.6": "Playing"}
    assert ":1.5" not in [owner for owner, _ in bus.sent]


def test_player_the_user_resumed_gets_no_play(bus) -> None:
    bus.add(SPOTIFY, ":1.5", "Playing")
    _take(A)
    pause_media(A)
    bus.status[":1.5"] = "Playing"
    resume_media(A)
    assert bus.sent == [(":1.5", "Pause")]


def test_restarted_player_is_not_resumed(bus) -> None:
    bus.add(SPOTIFY, ":1.5", "Playing")
    _take(A)
    pause_media(A)
    bus.remove(":1.5")
    bus.add(SPOTIFY, ":1.9", "Paused")
    resume_media(A)
    assert bus.status[":1.9"] == "Paused"


def test_resume_happens_only_once(bus) -> None:
    bus.add(SPOTIFY, ":1.5", "Playing")
    _take(A)
    pause_media(A)
    _take(A, "transcribing")
    resume_media(A)
    bus.status[":1.5"] = "Paused"  # the user pauses it after the take
    resume_media(A)
    assert bus.status[":1.5"] == "Paused"


def test_hung_player_does_not_stop_the_others(bus) -> None:
    bus.add(SPOTIFY, ":1.5", "Playing")
    bus.hung.add(":1.5")
    bus.add(BRAVE, ":1.6", "Playing")
    _take(A)
    pause_media(A)
    assert bus.status[":1.6"] == "Paused"


def test_player_with_two_names_is_paused_once(bus) -> None:
    bus.add("org.mpris.MediaPlayer2.vlc", ":1.5", "Playing")
    bus.add("org.mpris.MediaPlayer2.vlc.instance7", ":1.5", "Playing")
    _take(A)
    pause_media(A)
    assert bus.sent == [(":1.5", "Pause")]


def test_playerctld_proxy_is_ignored(bus) -> None:
    bus.add("org.mpris.MediaPlayer2.playerctld", ":1.5", "Playing")
    _take(A)
    pause_media(A)
    assert bus.sent == []


def test_stop_that_beats_the_pause_leaves_media_playing(bus) -> None:
    bus.add(SPOTIFY, ":1.5", "Playing")
    _take(A, "transcribing")  # stop already claimed the take and resumed nothing
    resume_media(A)
    pause_media(A)
    assert bus.status[":1.5"] == "Playing"


@pytest.mark.parametrize("new_take_pauses_first", [True, False])
def test_back_to_back_take_inherits_the_paused_players(bus, new_take_pauses_first: bool) -> None:
    bus.add(SPOTIFY, ":1.5", "Playing")
    _take(A)
    pause_media(A)
    _take(B)  # B starts while A is still being finalized
    steps = [lambda: pause_media(B), lambda: resume_media(A)]
    for step in steps if new_take_pauses_first else reversed(steps):
        step()
        assert bus.status[":1.5"] == "Paused"
    _take(B, "transcribing")
    resume_media(B)
    assert bus.status[":1.5"] == "Playing"


def test_list_left_by_a_crashed_take_is_not_resumed_by_a_later_one(bus) -> None:
    bus.add(SPOTIFY, ":1.5", "Playing")
    _take(A)
    pause_media(A)  # A dies here: no stop, no cancel
    _take(B)  # meanwhile the user played and paused it again by hand
    pause_media(B)
    _take(B, "transcribing")
    resume_media(B)
    assert bus.status[":1.5"] == "Paused"


def test_player_is_paused_before_a_later_one_is_queried(bus, monkeypatch) -> None:
    bus.add(SPOTIFY, ":1.5", "Playing")
    bus.add(BRAVE, ":1.6", "Playing")
    seen: list[str] = []

    def busctl(*args: str) -> str | None:
        if args[:2] == ("get-property", ":1.6"):
            seen.append(bus.status[":1.5"])
        return bus.busctl(*args)

    monkeypatch.setattr("whisper_media._busctl", busctl)
    _take(A)
    pause_media(A)
    assert seen == ["Paused"]


def test_no_busctl_is_harmless(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("whisper_media._busctl", lambda *_a: None)
    _take(A)
    pause_media(A)
    resume_media(A)


# --- orchestrator ---------------------------------------------------------


def _fake_recorder(monkeypatch: pytest.MonkeyPatch, *, alive: bool) -> None:
    proc = SimpleNamespace(pid=4242, stdout=io.BytesIO(b""))
    monkeypatch.setattr(tw.subprocess, "Popen", lambda *_a, **_k: proc)
    monkeypatch.setattr(tw, "_wav_writer", lambda *_a: None)
    monkeypatch.setattr(tw.time, "sleep", lambda _s: None)
    monkeypatch.setattr(tw, "find_pwrec", lambda: [4242] if alive else [])


def test_pause_media_is_on_by_default() -> None:
    assert load_config(Path("/nonexistent/tabelhawhisper-test.toml"))["pause_media"] is True


def test_start_pauses_and_stop_resumes(env, bus, monkeypatch) -> None:  # noqa: F811
    bus.add(SPOTIFY, ":1.5", "Playing")
    _fake_recorder(monkeypatch, alive=True)
    tw.start({"pause_media": True})
    assert bus.status[":1.5"] == "Paused"
    monkeypatch.setattr(tw, "_finalize_wav", lambda *_a, **_k: True)
    tw.stop({"pause_media": True})
    assert bus.status[":1.5"] == "Playing"


def test_start_leaves_media_alone_when_disabled(env, bus, monkeypatch) -> None:  # noqa: F811
    bus.add(SPOTIFY, ":1.5", "Playing")
    _fake_recorder(monkeypatch, alive=True)
    tw.start({"pause_media": False})
    assert bus.status[":1.5"] == "Playing"


def test_failed_start_resumes(env, bus, monkeypatch) -> None:  # noqa: F811
    bus.add(SPOTIFY, ":1.5", "Playing")
    _fake_recorder(monkeypatch, alive=False)
    tw.start({"pause_media": True})
    assert read_state()["state"] == "error"
    assert bus.sent == [(":1.5", "Pause"), (":1.5", "Play")]


def test_pausing_the_take_keeps_media_paused_and_cancel_resumes(env, bus, monkeypatch) -> None:  # noqa: F811
    bus.add(SPOTIFY, ":1.5", "Playing")
    wav = _recording(env["tmp"])
    pause_media(wav)
    monkeypatch.setattr(tw, "_read_pids", list)
    tw.pause({})
    tw.resume({})
    assert bus.status[":1.5"] == "Paused"
    tw.cancel_recording({})
    assert bus.status[":1.5"] == "Playing"


def test_streaming_stop_resumes(env, bus) -> None:  # noqa: F811
    bus.add(SPOTIFY, ":1.5", "Playing")
    wav = _recording(env["tmp"])
    write_state({"mode": "streaming", "text": ""})
    pause_media(wav)
    tw.stop({})
    assert bus.status[":1.5"] == "Playing"


def test_stop_resumes_after_the_mic_is_closed(env, bus, monkeypatch) -> None:  # noqa: F811
    bus.add(SPOTIFY, ":1.5", "Playing")
    wav = _recording(env["tmp"])
    pause_media(wav)
    seen: list[str] = []
    monkeypatch.setattr(tw, "_kill", lambda _p: seen.append(bus.status[":1.5"]))
    tw.stop({})
    assert seen == ["Paused"]


def test_stop_of_orphan_recorder_resumes(env, bus, monkeypatch) -> None:  # noqa: F811
    bus.add(SPOTIFY, ":1.5", "Playing")
    wav = _recording(env["tmp"])
    pause_media(wav)
    write_state({"state": "idle"})
    monkeypatch.setattr(tw, "find_pwrec", lambda: [4242])
    tw.stop({})
    assert bus.status[":1.5"] == "Playing"
