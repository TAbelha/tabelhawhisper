from __future__ import annotations

from types import SimpleNamespace

import pytest

import whisper_core

faster_whisper = pytest.importorskip("faster_whisper")
LocalEntryNotFoundError = pytest.importorskip("huggingface_hub.errors").LocalEntryNotFoundError


class FakeWhisperModel:
    """Records each load; raises ``LocalEntryNotFoundError`` offline when not cached."""

    def __init__(self, cached: bool) -> None:
        self.cached = cached
        self.calls: list[dict] = []

    def __call__(self, model_size: str, **kw: object) -> SimpleNamespace:
        self.calls.append(kw)
        if kw.get("local_files_only") and not self.cached:
            raise LocalEntryNotFoundError("not in the local cache")
        return SimpleNamespace(model=object())


@pytest.fixture
def fake_model(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(whisper_core, "_MODEL", None)

    def install(cached: bool) -> FakeWhisperModel:
        fake = FakeWhisperModel(cached)
        monkeypatch.setattr(faster_whisper, "WhisperModel", fake)
        return fake

    return install


CPU_INT8 = {"device": "cpu", "compute_type": "int8"}


def test_cached_model_loads_without_network(fake_model) -> None:
    fake = fake_model(cached=True)
    whisper_core.get_model("small")
    assert fake.calls == [{**CPU_INT8, "local_files_only": True}]


def test_uncached_model_is_downloaded(fake_model) -> None:
    fake = fake_model(cached=False)
    whisper_core.get_model("small")
    assert fake.calls == [{**CPU_INT8, "local_files_only": True}, CPU_INT8]


def test_configured_compute_type_reaches_the_model(fake_model) -> None:
    fake = fake_model(cached=True)
    whisper_core.get_model("small", compute_type="float32")
    assert fake.calls == [{"device": "cpu", "compute_type": "float32", "local_files_only": True}]


def test_cuda_keeps_the_model_precision_by_default(fake_model) -> None:
    fake = fake_model(cached=True)
    whisper_core.get_model("small", device="cuda")
    assert fake.calls == [{"device": "cuda", "compute_type": "default", "local_files_only": True}]


def test_cpu_fallback_does_not_reuse_a_gpu_only_compute_type(monkeypatch) -> None:
    calls: list[tuple[object, object]] = []

    def load(_size: str, *, device: str, compute_type: str, **_kw: object) -> SimpleNamespace:
        calls.append((device, compute_type))
        if device == "cuda":
            raise RuntimeError("CUDA is not available")
        return SimpleNamespace(model=object())

    monkeypatch.setattr(whisper_core, "_MODEL", None)
    monkeypatch.setattr(faster_whisper, "WhisperModel", load)
    whisper_core.get_model("small", device="cuda", compute_type="float16")
    assert calls == [("cuda", "float16"), ("cpu", "int8")]
