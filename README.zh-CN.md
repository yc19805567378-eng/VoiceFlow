# VoiceFlow · Windows 离线语音输入

[下载 v0.99 测试版（R46）](https://github.com/yc19805567378-eng/VoiceFlow/releases/tag/R46) · [安装与常见问题](docs/windows.zh-CN.md) · [English](README.md)

把光标放在聊天框、文档或 AI 助手的输入框里，按 **Ctrl + Shift + Space** 开口说。停顿一下，上一句就会开始识别。你可以接着说下一句，文字会按顺序填入。再按一次结束，最后一句也会处理。

## 第一次用，下载这两个包

**Windows 10 / 11 x64** · [① 核心程序](https://github.com/yc19805567378-eng/VoiceFlow/releases/download/R46/VoiceFlow-R46-core.zip) ＋ [② SenseVoice 模型](https://github.com/yc19805567378-eng/VoiceFlow/releases/download/R46/VoiceFlow-R46-SenseVoice.zip)，合计约 466 MiB。两个 ZIP 解压到**同一个文件夹**，双击 `VoiceFlow.exe`，从右下角托盘打开设置。CPU 即可运行，免装 Python。

习惯用 Qwen3-ASR？第二个包换成 [Qwen3-ASR](https://github.com/yc19805567378-eng/VoiceFlow/releases/download/R46/VoiceFlow-R46-Qwen3-ASR.zip)。两个模型可以共存，想用 NVIDIA 加速时再按[选包表](docs/windows.zh-CN.md)补对应的 GPU 包。

## 日常怎么用

- **给 AI 助手口述长需求**。想一段说一段，按自己的说话节奏调整停顿时间，保存为预设。
- **写文档、回消息**。同一个快捷键就能用，常写错的人名和术语可以加入个人纠错词典。桌面空间紧张时，按 **Ctrl + Alt + H** 收成悬浮球。
- **断网时继续输入**。模型装好后，录音和识别在本机完成。手动更新行业词库或开启定时更新时会访问词包来源。

| 停顿多久算一句 | 选模型、语言和推理设备 |
| --- | --- |
| ![自动断句的均衡预设与波形](docs/images/expanded.png) | ![离线识别设置](docs/images/asr.png) |

## Python 源码预览版

仓库里的 Python 源码与上方 R46 原生便携版分别提供。以下步骤供源码开发使用。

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
