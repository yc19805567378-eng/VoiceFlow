# VoiceFlow · Windows 离线中文语音输入

**v0.99 Beta（R46）** · Windows 桌面应用，采用 **C++20 原生音频与部分语音识别组件**，并保留 Python/PySide6 桌面控制层。

[下载 v0.99 Beta（R46）](https://github.com/yc19805567378-eng/VoiceFlow/releases/tag/R46) · [安装与常见问题](docs/windows.zh-CN.md) · [English](README.md)

把光标放在聊天框、文档或 AI 助手的输入框里，按 **Ctrl + Shift + Space** 开口说。停顿一下，上一句就会开始本地识别。你可以接着说下一句，文字会按顺序填入。再按一次结束，最后一句也会处理。

## 第一次用，下载这两个包

**Windows 10 / 11 x64** · [① 核心程序](https://github.com/yc19805567378-eng/VoiceFlow/releases/download/R46/VoiceFlow-R46-core.zip) ＋ [② SenseVoice 模型](https://github.com/yc19805567378-eng/VoiceFlow/releases/download/R46/VoiceFlow-R46-SenseVoice.zip)，合计约 466 MiB。两个 ZIP 解压到**同一个文件夹**，双击 `VoiceFlow.exe`，从右下角托盘打开设置。CPU 即可运行，免装独立的 Python 环境。

习惯用 Qwen3-ASR？第二个包换成 [Qwen3-ASR](https://github.com/yc19805567378-eng/VoiceFlow/releases/download/R46/VoiceFlow-R46-Qwen3-ASR.zip)。两个模型可以共存，NVIDIA 加速选包请看[安装说明](docs/windows.zh-CN.md)。

## R46 的 C++ 与 Python 架构

R46 是混合架构，并非整个桌面应用都已用 C++ 重写。C++20 原生组件用于部分音频处理和 SenseVoice 识别路径；桌面 UI、控制层以及 Qwen3-ASR 和部分模型后端仍使用 Python/PySide6 与各自运行库。便携包已包含运行所需组件，用户无需另装 Python。

GitHub 当前展示的 Python 源码是较早的预览实现，并非 R46 完整且构建匹配的源码树。仓库的 Python 语言占比反映当前被跟踪的预览代码，不代表 R46 二进制内部各语言的比例。经过清理、可复现的 R46 源码与构建包目前尚未发布到本仓库。

## 日常怎么用

- **给 AI 助手口述长需求**。想一段说一段，按自己的说话节奏调整停顿时间，保存为预设。
- **写文档、回消息**。同一个快捷键就能用，常写错的人名和术语可以加入个人纠错词典。按 **Ctrl + Alt + H** 可收成悬浮球。
- **断网时继续输入**。模型装好后，录音和识别在本机完成。手动或定时更新行业词库时会访问所选词包来源。

| 停顿多久算一句 | 选模型、语言和推理设备 |
| --- | --- |
| ![自动断句的均衡预设与波形](docs/images/expanded.png) | ![离线识别设置](docs/images/asr.png) |

## Python 源码预览

仓库中的 Python 项目可独立用于源码预览和开发。它不是 R46 便携版的完整源码。源码运行需要 Windows 10/11 x64、Python 3.11.x 和用户自行准备的受支持模型。Python 3.14 不受当前锁定的 WebRTC VAD 依赖支持。详细步骤、模型布局、CUDA 说明和测试方法见[安装与常见问题](docs/windows.zh-CN.md)。

## 项目范围与许可

这是维护者个人使用的项目，按现状分享，不承诺私人定制、响应时限或一对一安装支持。报告问题时请附准确复现步骤。

VoiceFlow 源码采用 MIT License。第三方依赖、模型、词库和系统组件各自适用其许可证。重新分发程序前请阅读[第三方声明](THIRD_PARTY_NOTICES.md)。
