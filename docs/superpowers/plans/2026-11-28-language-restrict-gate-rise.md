# Language restriction + noise-gate floor rise

**Goal:** limit per-window language detection to the configured codes (default
pt/en) so music-only stretches stop coming out as Korean/Russian, and let the
noise-gate floor catch up within a few seconds when louder background music
resumes mid-take.

## Root causes (2026-11-28)

- **Hallucinated ko/ru tails.** With `multilingual=True`, faster-whisper 1.2.1
  picks each 30 s window's language via argmax over all languages
  (`transcribe.py:1192`). The last window of a long take is often a speech tail
  plus music; VAD (threshold 0.3) lets the music through and the detector picks
  a random language. Reproduced: 12 s of real mic music → 1.3 s passes VAD →
  `" You"` (no_speech_prob 0.88, avg_logprob -0.77, escapes the default
  nsp>0.6 AND lp<-1.0 filter).
- **Bars full while music plays.** `NoiseGate` floor drops instantly but rises
  0.05 dB/chunk (~0.4 dB/s). Music paused mid-take → floor ~-56 dB; resumed at
  ~-39 dB → bars at 0.8-1.0 for ~30 s (simulated on a real capture).
- **Found while planning:** a pinned `language` was ignored when
  `multilingual = true` (per-window detection gated only on `multilingual`).

## Task 1: restrict language detection

- `DEFAULTS["languages"] = ["pt", "en"]`; `allowed_languages(cfg)` parses it
  (str = one code, `[]`/missing = no restriction).
- `LanguageRestrictedModel`: proxy over `WhisperModel.model` (ctranslate2)
  that delegates everything and filters `detect_language` results to the
  allowed set, keeping order; falls back to the unfiltered list if empty. No
  probability renormalization. Covers `transcribe.py` 215, 1193 and 1823.
- `restrict_languages(model, languages)` wraps once, updates `allowed` after.
  `get_model(..., languages=)` calls it on every call (cached `_MODEL`).
- `transcribe_options`: pinned language forces `multilingual=False`.
- `transcribe_file(..., languages=)`; wire `whisper_stream.py` and
  `_process_job` in `tabelhawhisper.py`.
- Tests (`tests/test_languages.py`, `tests/test_config.py`) with a fake
  ctranslate2 object, plus one test calling the real
  `WhisperModel.detect_language` unbound with a fake `self`.
- Docs: example config, README tables (EN/PT), CHANGELOG `## Unreleased`.

## Task 2: long-window fast floor rise

- `LONG_WINDOW = 48` (~6 s). Must be > 40 because
  `test_continuous_speech_does_not_become_background` feeds 40 unbroken
  speech chunks.
- Rise rule (non-warmup branch):
  `floor = min(target, max(floor + RISE_DB_PER_CHUNK, min(long_window)))`.
  Sustained louder background never dips; speech always has gaps reaching the
  background, so it does not lift the floor.
- Tests: music resume converges within the long window; speech with gaps over
  music keeps the floor; speech with brief dips does not jump the floor (guards
  against using a percentile/median instead of the minimum).

## Fix C (no code)

`save_audio = true` in the user config to collect takes for a later
no_speech_prob/avg_logprob hallucination filter. Fix A only changes which
language a music tail is decoded as (pt/en junk like "Bye" can remain).

## Risks

- Speech outside `languages` is forced into pt/en; `languages = []` disables.
- Proxy relies on attribute delegation; on a faster-whisper upgrade re-run
  `grep -n "self\.model[,)]\|isinstance(self.model" .venv/lib/python*/site-packages/faster_whisper/transcribe.py`.
