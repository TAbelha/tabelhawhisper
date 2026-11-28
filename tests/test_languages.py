from __future__ import annotations

from types import SimpleNamespace

import pytest

from whisper_core import LanguageRestrictedModel, allowed_languages, restrict_languages

PT_EN = frozenset({"pt", "en"})


class FakeCT2:
    """Stands in for ``ctranslate2.models.Whisper`` (never loads a model)."""

    is_multilingual = True
    n_mels = 80

    def __init__(self, result: list[list[tuple[str, float]]] | None = None) -> None:
        self.result = result or [[("<|ko|>", 0.5), ("<|pt|>", 0.3), ("<|en|>", 0.2)]]
        self.calls: list[object] = []

    def encode(self, x: object, **kw: object) -> tuple:
        return ("encoded", x, kw)

    def detect_language(self, encoder_output: object) -> list[list[tuple[str, float]]]:
        self.calls.append(encoder_output)
        return self.result


def test_filter_keeps_only_allowed_in_order() -> None:
    inner = FakeCT2([[("<|ko|>", 0.5), ("<|pt|>", 0.3), ("<|en|>", 0.1), ("<|ru|>", 0.05)]])
    proxy = LanguageRestrictedModel(inner, PT_EN)
    assert proxy.detect_language("x") == [[("<|pt|>", 0.3), ("<|en|>", 0.1)]]
    assert inner.calls == ["x"]


def test_filter_applies_per_batch_item() -> None:
    inner = FakeCT2(
        [
            [("<|ru|>", 0.6), ("<|pt|>", 0.3), ("<|en|>", 0.1)],
            [("<|ja|>", 0.5), ("<|en|>", 0.4), ("<|pt|>", 0.1)],
        ]
    )
    proxy = LanguageRestrictedModel(inner, PT_EN)
    assert proxy.detect_language("x") == [
        [("<|pt|>", 0.3), ("<|en|>", 0.1)],
        [("<|en|>", 0.4), ("<|pt|>", 0.1)],
    ]


def test_filter_falls_back_when_nothing_allowed() -> None:
    result = [[("<|ko|>", 0.6), ("<|ru|>", 0.4)]]
    proxy = LanguageRestrictedModel(FakeCT2(result), PT_EN)
    assert proxy.detect_language("x") == result


def test_allowed_none_passes_through() -> None:
    inner = FakeCT2()
    proxy = LanguageRestrictedModel(inner, None)
    assert proxy.detect_language("x") == inner.result


def test_proxy_delegates_attributes() -> None:
    proxy = LanguageRestrictedModel(FakeCT2(), PT_EN)
    assert proxy.is_multilingual is True
    assert proxy.n_mels == 80
    assert proxy.encode(1, to_cpu=True) == ("encoded", 1, {"to_cpu": True})


def test_restrict_languages_wraps_once_and_updates() -> None:
    inner = FakeCT2()
    model = SimpleNamespace(model=inner)
    restrict_languages(model, ["pt", "en"])
    assert isinstance(model.model, LanguageRestrictedModel)
    assert model.model.allowed == PT_EN
    restrict_languages(model, ["es"])
    assert model.model._inner is inner
    assert model.model.allowed == frozenset({"es"})


def test_restrict_languages_empty_list_disables_filter() -> None:
    inner = FakeCT2()
    model = SimpleNamespace(model=inner)
    restrict_languages(model, [])
    assert model.model.detect_language("x") == inner.result


def test_allowed_languages_parsing() -> None:
    assert allowed_languages({"languages": ["pt", "en"]}) == PT_EN
    assert allowed_languages({"languages": " PT "}) == frozenset({"pt"})
    assert allowed_languages({"languages": []}) is None
    assert allowed_languages({}) is None
    assert allowed_languages({"languages": ["", "  "]}) is None


def test_faster_whisper_detect_language_honours_filter() -> None:
    faster_whisper = pytest.importorskip("faster_whisper")
    np = pytest.importorskip("numpy")
    inner = FakeCT2([[("<|ko|>", 0.7), ("<|pt|>", 0.2), ("<|ru|>", 0.05), ("<|en|>", 0.05)]])
    fake_self = SimpleNamespace(
        model=LanguageRestrictedModel(inner, PT_EN),
        encode=lambda features: features,
        feature_extractor=SimpleNamespace(nb_max_frames=3000),
    )
    language, _prob, all_probs = faster_whisper.WhisperModel.detect_language(
        fake_self, features=np.zeros((80, 3000), dtype="float32")
    )
    assert language == "pt"
    assert {code for code, _ in all_probs} <= PT_EN
