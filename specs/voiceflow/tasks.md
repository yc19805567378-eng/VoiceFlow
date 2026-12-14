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

## R33 开源 Preview 验收

- [x] 建立 Git 忽略规则，检查公开暂存清单及本机路径、日志、令牌模式。
- [x] 添加中英文 README、示例配置、MIT 许可证、第三方声明、贡献边界、问题模板和源码测试说明。
- [x] 完整回归 62 passed、2 skipped，分别缺 Whisper ONNX 与 Faster-Whisper 本地权重。
- [x] 提交并推送公开仓库 main，创建 v0.1.0-preview 源码预览。
- [x] 验证 Release 标注 prerelease，未附模型、用户数据或预构建 EXE。

2026-12-15 账号 yc19805567378-eng。公开源提交 b0428ae，62 项通过、2 项缺模型跳过。清理个人路径和机器规格，剔除用户配置、项目记忆、模型权重、录音、词包与构建目录。保留并单独注明 SenseVoice-Small 归一化数据授权。Preview 仅源码，Linux/Win11 clean-host 和完整二进制运行库授权尚未验收。