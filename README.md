# VoiceFlow · Offline Chinese voice typing for Windows

**v0.99 Beta (R46)** · A Windows desktop app with **C++20 native audio and speech-recognition components** alongside a Python/PySide6 desktop layer.

[简体中文](README.zh-CN.md) · [Download v0.99 Beta (R46)](https://github.com/yc19805567378-eng/VoiceFlow/releases/tag/R46) · [Setup and troubleshooting](docs/windows.md)

Place the cursor in a chat, document or AI prompt. Press **Ctrl + Shift + Space** and speak. Pause to send a sentence for local recognition and keep talking while it processes. Text appears in order. Press the shortcut again to finish the last sentence and stop.

## Start with two downloads

**Windows 10 / 11 x64** · [1. Core](https://github.com/yc19805567378-eng/VoiceFlow/releases/download/R46/VoiceFlow-R46-core.zip) + [2. SenseVoice](https://github.com/yc19805567378-eng/VoiceFlow/releases/download/R46/VoiceFlow-R46-SenseVoice.zip) (about 466 MiB total). Extract both ZIPs into **one folder**, run `VoiceFlow.exe` and open settings from the system tray. A CPU is enough. The portable build runs without a separately installed Python environment.

Prefer Qwen? Choose [Qwen3-ASR](https://github.com/yc19805567378-eng/VoiceFlow/releases/download/R46/VoiceFlow-R46-Qwen3-ASR.zip) for the second download. Both models can share a folder. For optional NVIDIA acceleration, see the [package guide](docs/windows.md).

## What is native C++

R46 is a hybrid application, not a full C++ rewrite. C++20 native components handle selected audio and SenseVoice recognition paths. The desktop UI and control layer use Python/PySide6, and Qwen3-ASR plus some other model backends continue to use their existing runtimes. The portable download bundles what it needs, so end users do not need to install Python.

The tracked source preview in this repository is the earlier Python application. It is **not the complete, build-matched source tree for the R46 release**. The Python-heavy language chart describes those tracked files and should not be read as the implementation-language breakdown of the R46 binary. A sanitized, reproducible R46 source/build package is not currently published in this repository.

## Everyday use

- **Dictate longer prompts.** Pause between thoughts and save a preset that matches your speaking pace.
- **Switch between apps.** Use the same shortcut across editors and chats. Keep recurring name and terminology fixes in a personal dictionary. Press **Ctrl + Alt + H** to shrink the recorder to a floating ball.
- **Work offline.** Audio and speech recognition stay on your PC. Manual or scheduled terminology updates contact the selected dictionary source.

| Adjust pauses between sentences | Choose a local model and device |
| --- | --- |
| ![Sentence timing preset](docs/images/expanded.png) | ![Offline recognition settings](docs/images/asr.png) |

## Project boundaries

VoiceFlow is developed primarily for the maintainer's own use and shared as-is. There is no promise of response times, custom integrations, or individual setup support. Games and anti-cheat protected applications are best-effort only. Include exact reproduction steps when reporting a defect. Requests without a concrete, reproducible problem may be closed.

## License and third-party components

VoiceFlow source code is MIT-licensed. Dependencies, model weights, downloaded term packs, and operating-system components retain their own terms. Review [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) before redistributing a built application.
