<div align="center">

# tabelhawhisper

**Local voice dictation for Linux: press a key, speak, text lands in your clipboard.**

**English** · [Português](README.pt-BR.md)

[![Python](https://img.shields.io/badge/python-3.12+-3776AB?style=flat-square&logo=python&logoColor=white)](pyproject.toml)
[![uv](https://img.shields.io/badge/uv-astro-DEA584?style=flat-square&logo=astral&logoColor=white)](https://github.com/astral-sh/uv)
[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue?style=flat-square)](LICENSE)

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/ianptkcs)

</div>

---

## What it is

Voice dictation plugin for
[DankMaterialShell](https://github.com/AvengeMedia/DankMaterialShell):
record audio, transcribe locally with
[faster-whisper](https://github.com/SYSTRAN/faster-whisper), copy to
clipboard — with a floating pill overlay and a transcription history widget.
No cloud, no API keys, everything runs on your machine.

## How it works

1. Press **Mod+E** to start/stop recording (wav mode records to file with
   pause support; streaming mode pipes audio with no pause).
2. A floating pill shows recording/paused/transcribing status with real-time
   wave bars (real PCM levels from the mic), timer, and controls.
3. Press stop to finish: faster-whisper transcribes locally and the text is
   auto-copied to the clipboard (plus DMS clipboard service and `wl-copy`).
   In wav mode the take goes to a queue, so you can start the next one right
   away; the pill shows how many takes are still transcribing.
4. Past transcriptions live in a history widget in the DMS bar (persistent
   ring buffer, click to expand and copy).

The wave bars follow your voice, not steady background sound: a noise gate
learns the room's floor (music from the speakers, fans) and only shows what
rises above it. The gate affects the bars only, not the transcription.

## Configuration

`~/.config/tabelha/tabelhawhisper/config.toml` (see
[`config/tabelhawhisper.toml.example`](config/tabelhawhisper.toml.example)).
Besides model/language/mode:

| Key | Default | What it does |
| --- | --- | --- |
| `languages` | `["pt", "en"]` | Languages auto-detection may pick (per segment with `multilingual`); `[]` allows any. |
| `compute_type` | `""` | Weight precision. Empty = `int8` on the CPU (about twice as fast as `float32`) and the model's own (`float16`) on CUDA. |
| `pause_media` | `true` | Pause playing media (Spotify, browser video, any MPRIS player) during a take and resume only what it paused. |
| `save_audio` | `false` | Keep a copy of each take (wav mode). Off means never saved. |
| `save_audio_dir` | `""` | Where to save; empty = `~/.local/share/tabelha/tabelhawhisper/recordings`. |
| `send_to_agent` | `false` | Submit the transcript to the focused herdr agent pane. |

### Send to a herdr agent

Stop with `tabelhawhisper.sh --send` (for example a `Mod+Shift+E` bind) and
the transcript is typed into the herdr agent pane that was focused at that
moment and submitted with Enter, even if you switch windows meanwhile. The
target must be a single terminal window running one herdr session whose
focused pane is an agent (Claude, opencode…). Otherwise, or if the agent is
waiting for an approval, the text stays on the clipboard and the notification
says why it was not sent. `--no-send` overrides `send_to_agent = true` for a
single take.

Careful: stock niri binds `Mod+Shift+E` to quit the session.

## Running locally

Requirements: Python 3.12+, PipeWire (`pw-record`), DankMaterialShell (for
the pill and history widget), `notify-send` and `wl-clipboard`.

```bash
git clone https://github.com/TAbelha/tabelhawhisper.git
cd tabelhawhisper
./install.sh
```

The installer syncs the uv environment (faster-whisper, numpy, etc.), sets up
the niri keybind wrapper (`Mod+E`), symlinks the DMS plugin, and creates the
config file at `~/.config/tabelha/tabelhawhisper/config.toml`.

## Development

The plugin is a **composite** DMS plugin with two components:

- **DictatePill.qml** (daemon): floating overlay with recording controls,
  wave bars, and transcription status.
- **HistoryWidget.qml** (bar widget): history icon in the bar, popout with
  expandable entries and copy.

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for the version history.

## Support the project

- **Global**: [ko-fi.com/ianptkcs](https://ko-fi.com/ianptkcs)
- **Brazil (Pix)**: scan the QR below or copy the code

  <img src="pix-qr.png" alt="Pix QR" width="200" />

  <details><summary>Pix code (copy)</summary>

  ```
  00020126580014BR.GOV.BCB.PIX01365ad933b0-dcdc-4525-a736-0759902aeec65204000053039865802BR5925Ian Patrick da Costa Soar6009SAO PAULO62140510tQA85x6Dov63041FB6
  ```

  </details>

## License

[AGPL-3.0](LICENSE) — strong copyleft: you may use, modify and even host
tabelhawhisper commercially, but any modified version, including one running
as a network service (SaaS), has to stay open source under the same license.
