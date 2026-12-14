# VoiceFlow implementation and verification

This file tracks the current public preview. Historical workstation notes and local build paths are intentionally omitted.

## Current preview

| Area | Status | Evidence / limitation |
|---|---|---|
| Configuration and model discovery | Verified | Unit tests cover migration, validation, file-feature scanning, and missing-model behavior. |
| Audio capture and sentence segmentation | Verified | Unit tests cover frame boundaries, pre-roll, silence splitting, short-noise filtering, stop flush, and max duration. |
| ASR adapters | Partially verified | SenseVoice and Qwen have been exercised with local Chinese WAV samples. Whisper ONNX and Faster-Whisper need representative local weights for full integration validation. |
| Windows injection and tray lifecycle | Partially verified | Automated tests cover behavior seams. Foreground application and privilege combinations vary by host. |
| CUDA routing | Partially verified | GPU pressure, CPU fallback, and supported local backends have automated or local-device coverage. Other GPU/driver combinations remain unverified. |
| Personal and industry term packs | Verified | Tests cover SCEL parsing, local search, staging, preferences, and update fallback. Public term-pack downloads are user initiated or opt-in scheduled. |
| Microphone noise reduction | Partially verified | 62 tests passed and 2 model-dependent tests skipped in the R32 regression run. Synthetic noisy Chinese WAV passed the available SenseVoice and Qwen paths. Real microphone performance varies and needs user testing. |
| Clean Windows 10/11 installation | Pending | Test on systems without Python, developer tools, or model files. |
| Games and anti-cheat protected applications | Best-effort | No universal compatibility claim. Report only a named, reproducible target. |

## Release policy

Model weights, user configuration, personal dictionaries, audio, logs, build output, and CUDA runtime binaries are excluded from the source preview. Release binaries require a separate platform and third-party license review.
