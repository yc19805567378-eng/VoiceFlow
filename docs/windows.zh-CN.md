# Windows 下载与首次使用

[English](windows.md) · [项目首页](../README.zh-CN.md) · [GitHub Releases](https://github.com/yc19805567378-eng/VoiceFlow/releases)

**v0.99 测试版（构建 R46）** · [打开下载页](https://github.com/yc19805567378-eng/VoiceFlow/releases/tag/R46)。按下面的文件名直接下载即可。

## 先看运行条件

- Windows 10 或 11，64 位 x64。有可用的麦克风，并在 Windows 隐私设置里允许桌面应用访问麦克风。
- 便携版自带 CPU 运行库，至少需要一个配套模型。无需安装 Python、开发工具或 CUDA 工具包。
- NVIDIA 加速可选，需要兼容的显卡、驱动和对应模型的 GPU 包。没有 NVIDIA 显卡时选 CPU 即可。
- 使用有写入权限的文件夹，程序会在其中保存设置和个人词库。解压时请同时预留压缩包和解压文件所需空间。

## 应该下载哪几个文件

**第一次用**，下载核心包和 SenseVoice，合计约 466 MiB。**常用千问**，下载核心包和 Qwen3-ASR，合计约 1.88 GiB。**想用 NVIDIA 加速**，再加一份与模型同名的 GPU 包。

| 文件 | 压缩大小 | 什么时候需要 |
| --- | ---: | --- |
| [`VoiceFlow-R46-core.zip`](https://github.com/yc19805567378-eng/VoiceFlow/releases/download/R46/VoiceFlow-R46-core.zip) | 51.6 MiB | 必选，包含 VoiceFlow.exe、界面、识别程序和 CPU 运行库。 |
| [`VoiceFlow-R46-SenseVoice.zip`](https://github.com/yc19805567378-eng/VoiceFlow/releases/download/R46/VoiceFlow-R46-SenseVoice.zip) | 414.8 MiB | 轻量起步，使用 SenseVoice。 |
| [`VoiceFlow-R46-Qwen3-ASR.zip`](https://github.com/yc19805567378-eng/VoiceFlow/releases/download/R46/VoiceFlow-R46-Qwen3-ASR.zip) | 1,868.5 MiB | 使用 Qwen3-ASR，可单独选它，也可和 SenseVoice 共存。 |
| [`VoiceFlow-R46-GPU-SenseVoice.zip`](https://github.com/yc19805567378-eng/VoiceFlow/releases/download/R46/VoiceFlow-R46-GPU-SenseVoice.zip) | 1,390.0 MiB | 仅在使用 SenseVoice 的 NVIDIA 加速时需要。 |
| [`VoiceFlow-R46-GPU-Qwen3-ASR.zip`](https://github.com/yc19805567378-eng/VoiceFlow/releases/download/R46/VoiceFlow-R46-GPU-Qwen3-ASR.zip) | 717.4 MiB | 仅在使用 Qwen3-ASR 的 NVIDIA 加速时需要。 |

GPU 包只提供运行库，仍需对应的模型包。两个模型都用 CPU 时，只需核心包和两个模型包。

## 解压与启动

1. 新建一个空文件夹，例如 `D:\VoiceFlow`。ZIP 可以右键选择“全部解压”。GitHub 的 **Source code (zip)** 和 **Code → Download ZIP** 提供 Python 源码。便携版请用上表的核心包和模型包。
2. 依次把核心包、模型包和可选 GPU 包解压到**同一个文件夹**。避免解压工具为每个包再套一层同名目录。同版 GPU 包有共用文件，合并目录即可。不同版本请分开安装。
3. 核对下方目录结构。双击 `VoiceFlow.exe`，保留它旁边的 DLL 和子目录。单独复制 EXE 会导致依赖缺失。
4. 在任务栏右下角的通知区域找到 VoiceFlow，双击托盘图标打开设置。启动时模型在后台加载，等状态变为“待机”。

```text
VoiceFlow/
├── VoiceFlow.exe
├── defaults.json
├── asr/
├── models/
│   ├── SenseVoice-Encoder.fp16.onnx
│   ├── SenseVoice-CTC.fp16.onnx
│   └── tokenizer.bpe.model
└── runtime/                 仅 GPU 包需要
```

上图仅列关键项目。若只用 Qwen3-ASR，模型目录中应有 `qwen3_asr_encoder_frontend.onnx`、`qwen3_asr_encoder_backend.onnx` 和 `qwen3_asr_llm.gguf`，无需 SenseVoice 文件。

## 试说第一句

1. 在“语音输入”里选麦克风，在“识别与上屏”里选模型，点击“保存并应用”。
2. 打开记事本，把光标放入编辑区。按一次 **Ctrl + Shift + Space** 开始监听，说“今天天气不错”，停顿一下，检查文字是否出现。再按一次停止。改过快捷键时以设置页为准。
3. **Ctrl + Alt + H** 可切换录音栏和悬浮球。如需退出，请从托盘菜单选择“退出”。

## 按自己的习惯调整

![录音快捷键、麦克风和降噪开关](images/record.png)

- 键盘声或风扇声干扰时，打开“麦克风降噪”，用同一句话对比开关前后的结果。
- 说到一半经常被切开时，在“自动断句”里延长“断句停顿”。想让短句更快出现时，试着缩短一点。图里的 800 ms 是等待静音的时间，之后还要计算识别耗时。
- 想听到开始或停止录音的提示时，选中对应事件，启用提示音后点击“试听”。

![深色模式下的事件提示音](images/night.png)

## 常见问题

| 现象 | 处理方法 |
| --- | --- |
| 只有 launch.py，找不到 EXE | 下载的是源码。从上表下载核心程序和一个模型包。 |
| 没有模型可选 | 核对三份配套文件，确认 models 位于 EXE 旁。在托盘菜单选择“重新扫描模型”。 |
| 能监听，历史里没有文字 | 在 Windows 输入设置里确认麦克风有电平，回到软件选中实际设备，避开误选的远程或虚拟麦克风。 |
| 历史有文字，记事本中没有 | 确认输入焦点，检查“上屏方式”。默认粘贴模式会使用剪贴板。 |
| 安装 GPU 包后仍显示 CPU | 核对所选模型和 GPU 包是否匹配，确认推理设备为自动。显存不足或显卡繁忙时可回退 CPU。 |
| 升级或更换版本 | 先保存需要的临时历史，再从托盘退出。备份个人设置和词库，将新版本解压到另一目录。 |

打开[五个公开 ZIP 的 SHA-256 清单](R46-SHA256SUMS.txt)，在下载目录中用 PowerShell 计算文件哈希，与清单中同名文件核对。

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\VoiceFlow-R46-core.zip
```

识别在本机完成。行业词库更新会访问词包来源。反馈问题时请附版本、模型、CPU 或 GPU 模式及复现步骤，移除个人语音、识别内容和私人词库。


以上为本机测试版本。全新 Windows 10/11 环境的完整验证仍待补充。游戏聊天框兼容性取决于目标应用，可先用记事本确认识别和上屏是否正常。
