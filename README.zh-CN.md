# VoiceFlow

面向 Windows 的离线中文语音输入工具。常驻托盘，连续监听，通过 WebRTC VAD 自动断句，调用本地语音模型识别，并将结果输入当前焦点应用。

**个人自用项目，随手开源，Preview 阶段。** 不提供私人定制、响应时限或免费客服。欢迎提供能复现的问题，维护者按时间和兴趣酌情修复。无具体问题和复现步骤的功能许愿可能关闭。

## Windows 下载

[下载 v0.1.0-preview 源码 ZIP](https://github.com/yc19805567378-eng/VoiceFlow/archive/refs/tags/v0.1.0-preview.zip) · [查看 Releases](https://github.com/yc19805567378-eng/VoiceFlow/releases) · [Windows 便携版指南](docs/windows.zh-CN.md) · [English](README.md)

**当前公开的是 Python 源码预览版，没有可直接运行的 EXE。** GitHub 自动生成的 `Source code (zip)` 和 `Code → Download ZIP` 均为源码。R46 便携包已通过本机 CPU/CUDA 测试，但第三方二进制再分发审核尚未完成，因此 EXE、模型和 GPU 运行库暂未上传。Windows 首次使用和未来分包方式见[便携版指南](docs/windows.zh-CN.md)。

## 功能

- Windows 10/11 x64 托盘程序，可配置全局快捷键及悬浮 HUD。
- 16 kHz 连续采音，WebRTC VAD 自动断句，后台队列按序识别。
- 本地 SenseVoice、Whisper ONNX、Faster-Whisper 和受支持的 Qwen3-ASR 导出模型。
- 可选 CPU/CUDA 路由、显存压力回退、个人纠错词库、离线行业词包与麦克风降噪。
- 通过 Windows 原生剪贴板或 Unicode 输入文本。游戏和反作弊环境仅尽力兼容。

程序不向 VoiceFlow 服务上传录音或转写文本。只有用户手动更新或启用定时更新行业词包时，程序才访问词库来源。模型和第三方资源各自适用其授权条款。

## 运行条件

- Windows 10 或 Windows 11 x64。
- 源码运行使用 Python 3.11.x。项目锁定的 WebRTC VAD 依赖不支持 Python 3.14。
- 用户自行准备并放入 `models/` 的受支持本地模型。仓库不含模型权重，程序不会自动下载模型。

## 从源码运行

在项目目录使用 PowerShell。

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.lock.txt
.\tools\test.ps1
.\.venv\Scripts\python launch.py
```

首次启动后，从托盘打开 `models` 文件夹，放入受支持的模型。

| 后端 | 基本文件布局 |
|---|---|
| SenseVoice | `model.onnx` 或 `model.int8.onnx`、`tokens.txt`，也支持项目适配的分体导出 |
| Whisper ONNX | 配套 `encoder*.onnx`、`decoder*.onnx`、`tokens*.txt` |
| Faster-Whisper | CTranslate2 `model.bin`、`config.json` 和 tokenizer 文件 |
| Qwen3-ASR | 项目适配的 ONNX 编码器及 GGUF 解码器文件 |

模型目录扫描按文件特征识别。不同导出版本的兼容性可能不同。请勿仅凭目录名称判断模型可用。

## CUDA 与打包

`qwen_device` 支持自动选择或仅 CPU。CUDA 运行依赖、GPU 后端 ABI 与模型导出格式有版本要求。首次使用建议先以 CPU 验证模型，再按 `tools/pack_qwen_cuda.py`、`tools/pack_ort_cuda.ps1` 和 `tools/pack_sherpa_cuda.ps1` 中记录的构建流程准备对应运行库。

运行 `tools/build.ps1` 可构建 PyInstaller onedir 包。CPU 环境、CUDA 依赖和模型权重需分别按目标设备准备。通用构建不会生成包含全部 GPU 运行库及模型的通用 EXE。

## 测试

```powershell
.\tools\test.ps1 tests\unit
.\tools\test.ps1 tests
```

缺少本地 Whisper、Faster-Whisper 或其他模型时，对应集成测试会跳过并说明原因。实际麦克风、前台应用和游戏兼容性仍需在目标 Windows 环境手动验证。

## 隐私与支持范围

默认日志不写完整识别文本。音频处理和 ASR 在本机进行。行业词库更新只下载用户选定的公开词包。

这是个人自用项目，随手开源、随缘维护。不接受私人定制，不承诺一对一安装协助、功能交付或修复时限。报告缺陷时，请附软件版本、Windows 版本、模型类型、设置状态、精确复现步骤及脱敏日志。没有可复现问题的功能请求可能关闭。

## 许可证

VoiceFlow 源码采用 MIT License。第三方依赖、模型、词库和系统组件使用各自许可证。重新分发 EXE 前请阅读 [第三方声明](THIRD_PARTY_NOTICES.md)。
