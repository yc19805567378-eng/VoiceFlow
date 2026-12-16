# VoiceFlow

Offline-first Chinese voice typing for Windows. VoiceFlow listens continuously, splits speech with WebRTC VAD, runs local ASR, and types results into the focused application.

**Personal project · Preview release · No custom support or service guarantee.** Reproducible bug reports are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

[Windows download guide](docs/windows.md) · [简体中文](README.zh-CN.md) · [Releases](https://github.com/yc19805567378-eng/VoiceFlow/releases)

## Windows downloads

The [v0.1.0-preview source archive](https://github.com/yc19805567378-eng/VoiceFlow/archive/refs/tags/v0.1.0-preview.zip) is currently public. It does not contain a ready-to-run Windows executable. R46 portable packages passed local CPU/CUDA tests, but third-party redistribution review is incomplete, so the EXE and model/runtime archives have not been published. See the [Windows guide](docs/windows.md) for package choices and first-run steps.

## What it does

- Windows 10/11 x64 tray app with a configurable global shortcut and a floating HUD.
- Continuous 16 kHz microphone capture, WebRTC VAD sentence boundaries, ordered local recognition.
- Local backends for SenseVoice, Whisper ONNX, Faster-Whisper, and supported Qwen3-ASR exports.
- Optional CPU/CUDA routing, GPU pressure fallback, personal corrections, searchable offline term packs, and opt-in microphone noise reduction.
- Native Unicode/clipboard text injection. Compatibility varies by target application.

VoiceFlow connects to the network only when a user requests an industry term-pack update or enables scheduled updates. Microphone audio and recognized text are not sent to VoiceFlow-operated services. Model licenses and behavior are separate from the VoiceFlow source license.

## Source-preview requirements

- Windows 10 or 11, x64.
- Python 3.11.x for running from source. Python 3.14 is not supported by the locked WebRTC VAD dependency.
- A supported local model placed by the user in `models/`. No model weights are included or fetched automatically.

Read the [Chinese setup guide](README.zh-CN.md) for model layouts, CUDA notes, tests, and packaging.

## Project boundaries

VoiceFlow is developed primarily for the maintainer's own use and shared as-is. There is no promise of response times, custom integrations, or individual setup support. Games and anti-cheat protected applications are best-effort only. Include exact reproduction steps when reporting a defect. Requests without a concrete, reproducible problem may be closed.

## License and third-party components

VoiceFlow source code is MIT-licensed. Dependencies, model weights, downloaded term packs, and operating-system components retain their own terms. Review [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) before redistributing a built application.
