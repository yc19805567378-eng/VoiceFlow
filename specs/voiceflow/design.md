# VoiceFlow 技术设计
## v2 架构覆盖
v2 取代 v1 的 Tkinter 主循环、ttk 设置窗口与 pystray 图标。单个 `QApplication` 负责 GUI 事件循环、`QSystemTrayIcon`、`QMenu`、PySide6 设置窗口和非激活式 HUD。保留 Python 3.11、sounddevice、真实 webrtcvad、离线 ASR、Win32 注入和 PyInstaller onedir。不得引入第二套 UI 渲染栈。

```text
keyboard hook ──> command queue ──> Controller worker
                                      ├─ Capture callback ─> PCM queue ─> VAD worker
                                      │                                  └─> ASR FIFO
                                      ├─ Feedback worker <─ sound queue
                                      ├─ ASR worker ─> result signal ─> Qt GUI/HUD/history
                                      └─ Injector worker <─ final result FIFO
Qt GUI thread: QApplication + tray/settings/HUD; widgets更新只在 GUI 线程执行。
```

`main.py` 创建并隐藏 QApplication 的普通主窗体，只显示 `QSystemTrayIcon`；托盘菜单动作发出 Qt signal 或投递命令，不直接访问设置控件。设置窗口关闭时调用 `hide()`。HUD 设置 `Qt.Tool | FramelessWindowHint | WindowStaysOnTopHint | WindowDoesNotAcceptFocus`、`WA_TranslucentBackground` 和 `WA_ShowWithoutActivating`；Win32 原生句柄建立后追加 `WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW`。通过 `SetWindowPos(..., SWP_NOACTIVATE)` 显示，不调用 activate/focus。Qt 多屏幕几何负责落位与夹紧。DWM Acrylic 与 Win10 composition blur 均为 best effort，失败回退到深色半透明实色背景。

单个 Controller 协调采集生命周期。采集回调仅复制 bytes 入有界队列；音频消费者按 960 字节帧调用 webrtcvad。识别结果携带会话号、段号、模型版本与时间戳，通过 Qt signal 发送到 HUD/history，同时放入单个 FIFO injector。默认句级 final-only，不运行 partial 识别。历史记录为内存 deque，容量 50，展开视图最多显示最近 5 条。

提示音由单一后台播放 worker 管理。新播放请求取消并停止当前音频，同一时间最多播放一个事件。start 音在启动 Capture 前完成，其他事件在 Capture 停止或相应结果状态后播放。sentence 开启时 VAD 接收线程在播放开始后丢弃 120ms 的帧，并在设置页展示反馈音可能进入麦克风的说明；句级反馈默认关闭。自定义 WAV 在加载时验证 PCM，播放长度按 duration_ms 截断并用 5–10ms 淡出。主音量与事件音量仅缩放 PCM，不调用系统音量 API。

## v2 配置 schema
磁盘 schema 使用 2 层版本字段和分组对象。读取 v1 平铺字段时映射到下方结构；未知字段忽略，非法字段给出中文提示并回退安全默认值。配置仍原子保存，优先发行目录，不可写时使用 `%APPDATA%/VoiceFlow`。

```json
{
  "schema_version": 2,
  "hotkey": {"toggle": "ctrl+shift+space"},
  "vad": {"silence_ms": 800, "pre_roll_ms": 300, "min_speech_ms": 250, "max_segment_ms": 15000, "mode": 2},
  "audio": {"sample_rate": 16000, "channels": 1, "frame_ms": 30, "microphone": null},
  "injection": {"mode": "paste", "restore_clipboard": true},
  "asr": {"model": null, "language": "auto", "threads": 2, "itn": true},
  "feedback": {"master_volume": 0.7, "mute_all": false, "events": {
    "start": {"enabled": true, "kind": "preset", "preset": "rise", "file": "", "duration_ms": 80, "volume": 0.35},
    "stop": {"enabled": true, "kind": "preset", "preset": "fall", "file": "", "duration_ms": 80, "volume": 0.3},
    "sentence": {"enabled": false, "kind": "preset", "preset": "tick", "file": "", "duration_ms": 30, "volume": 0.2},
    "error": {"enabled": true, "kind": "preset", "preset": "low", "file": "", "duration_ms": 180, "volume": 0.45}
  }},
  "hud": {"enabled": true, "x": null, "y": null, "opacity": 0.92, "blur": true, "theme": "dark", "auto_hide_ms": 2500, "hide_fullscreen": false, "mouse_passthrough": false, "exclude_capture": false, "history_visible": false},
  "ui": {"autostart": false, "notifications": true, "reduce_motion": false}
}
```

## v2 模块边界
| 路径 | 职责 |
|---|---|
| `main.py` | QApplication、单实例互斥、启动和退出生命周期 |
| `controller.py` | 命令队列、会话状态、模型事务、最终句 FIFO 与 Qt signals |
| `tray.py` | QSystemTrayIcon、状态图标与 QMenu |
| `settings.py` | PySide6 设置页、配置验证、试听和保存应用 |
| `hud.py` | 无激活悬浮窗、状态呈现、历史列表、位置和屏幕适配 |
| `feedback.py` | 预设合成、自定义 WAV、播放队列、音量与 VAD 抑制通知 |
| `config.py` | v2 分组配置、v1 迁移、验证、原子保存及路径回退 |
| `audio.py`, `vad_segmenter.py`, `models.py`, `asr/`, `hotkey.py`, `injector.py` | 沿用核心接口并新增事件元数据/反馈挂钩 |

## v2 执行路径
入口获取 Local 命名互斥体 → 创建隐藏普通 Qt application → 显示 QSystemTrayIcon → 注册 keyboard 热键、扫描模型并后台加载。Qt signal/slot 将控制器事件投递到 GUI 线程；托盘和热键回调只发送命令，不直接操作设置窗口。

录音回调复制 bytes 到 PCM 队列。单个分段线程使用 webrtcvad 按帧记录讲话、连续静音与预缓冲。会话关闭流后在同一队列插入结束标记，分段器先消费所有旧帧再 flush。完成句交给一个 ASR 工作者。单个上屏线程按 FIFO 注入。切换模型或退出时先停采集并经队列屏障排空；候选模型在独立子进程加载，加载成功后更换引用，失败时继续使用旧进程。Windows frozen 启动走 freeze_support。
## 分段契约
输入为 960 字节一帧。300 ms 环形缓冲最多 10 帧。8 个有声帧丢弃，9 个可提交；26 个静音帧不切，第 27 个切。最长 500 帧包含预缓冲。持续讲话强切后的有效续音在停止时保留；纯静音续段丢弃。中断标记清除断点处的未完成句，显示中文提示。
## 文件与依赖
| 路径 | 实现 |
|---|---|
| config.py、models.py | 验证 JSON、原子替换、回退实际路径，按相对路径持久化模型 |
| audio.py、vad_segmenter.py | sounddevice.RawInputStream、webrtcvad-wheels，溢出可见 |
| asr/sherpa.py、asr/faster_whisper.py、asr/worker.py | numpy PCM 转 float，CPU 推理；本地 tokenizer 和 local_files_only；模型进程隔离 |
| hotkey.py、injector.py | keyboard 按放锁存、Win32 注册占用探测；ctypes 访问 Win32 剪贴板及 SendInput |
| tray.py、settings.py、controller.py、main.py | Qt 托盘图标和菜单、PySide6 设置、GUI signal bridge、配置应用及会话生命周期 |
| tests/、tools/、packaging/ | 单元和集成验证、诊断入口、样音生成、onedir 构建 |
## 故障与回滚
剪贴板只在仍属于当前写入时还原。富格式走 Unicode。焦点变化或部分发送后禁止盲目重发。WM_CHAR 目标取前台线程的焦点控件。UIPI、私有键盘钩子、目标程序异步粘贴、不同模型语言能力和慢机器积压分别验证。模型与热键设置应用失败时保留旧配置。无模型时允许设置和重新扫描。
## 分发与测试
dist/VoiceFlow-v2/VoiceFlow.exe、_internal/、models/、config.json。单测用假 VAD 精确检查帧，真实 WAV 另测 ASR。SAPI 中文音频为备用。采样、断句、识别和发送的时间分别观察。开发机与干净机证据分开记录。v2 构建不得覆盖用户仍在运行的 v1 发行目录。

## 配置契约
以下是首次启动默认值。以毫秒表示时长，model 使用模型根目录下的相对路径。设为 null 表示自动选择模型或使用默认输入设备。

```json
{
  "schema_version": 1,
  "hotkey": "ctrl+shift+space",
  "microphone": null,
  "silence_ms": 800,
  "pre_roll_ms": 300,
  "min_speech_ms": 250,
  "max_segment_ms": 15000,
  "vad_mode": 2,
  "model": null,
  "language": "auto",
  "threads": 2,
  "itn": true,
  "output_mode": "paste",
  "restore_clipboard": true,
  "autostart": false,
  "sound": false,
  "notifications": true
}
```

保存前验证正整数时长、VAD 0–3、线程数至少 1、最长单句可容纳预缓冲及最短语音。按当前用户会话注册开机自启。麦克风用主机 API 与设备名称匹配，枚举编号变动后重新解析。录音参数在下一次开始时使用，界面提示生效时机。

## 模型发现与事务
从 models 向下枚举普通目录，跳过 .venv、node_modules、logs、缓存和目录联接。SenseVoice 识别 model.onnx 或 model.int8.onnx 加 tokens.txt。Whisper 同时接受 encoder/decoder 前缀和官方套件的模型名前缀，按模型名与精度配对；歧义显式诊断。Faster-Whisper 的 model.bin 和 config.json 用于发现，tokenizer 与必要权重用于本地加载验证。只有测试音频实际解码成功才证明链路可用。

每个完成的音频段携带会话号、段序号、模型版本与 PCM。自然切句、强切与停止统一使用同一个提交操作。结束标记之后关闭会话输入，切换时等待已提交的识别与输出终态。候选加载失败时回滚模型设置；新模型加载成功后才替换旧进程并提交配置。退出沿同一路径排空并释放设备、钩子和进程。

## 用户可见的故障恢复
打开麦克风失败时显示设备名及在设置中重新选择的入口。无法注册热键时显示冲突组合并保留旧键。剪贴板打开失败时有限重试，发送前后核对焦点，记录系统返回值；可安全写入时保留文本供手动 Ctrl+V。禁止重复发送已部分注入的句子。纯文本恢复检查剪贴板序列号，图片及混合格式始终优先保留。同权限与提升权限输入框分别验收。日志包含错误码、会话号、段号与延迟。

### SenseVoiceSmall FP16 分体导出
直接放在 models 或其子目录的 SenseVoice-Encoder.fp16.onnx、SenseVoice-CTC.fp16.onnx、tokenizer.bpe.model 共同标识一个模型。普通单图保持 sherpa 加载路径；该双图使用 ONNX Runtime CPU、80 维 fbank 和 7 帧堆叠、6 帧步长，CTC 贪心解码后交给 SentencePiece。优先读取模型旁的 am.mvn，否则使用发行版内置的 SenseVoiceSmall 归一化参数。
Qwen3-ASR 在现有 Worker 中按句推理，ORT CPU 执行前后端编码，llama.cpp 解码带多维位置的音频嵌入。模型常驻，句间清理上下文。按照已保存的线程、语言及中文 ITN 配置初始化。

### Qwen CUDA 设备路由
Qwen ONNX 编码在 CPU 执行。CUDA 子进程使用独立 0.3.37 cu124 Python 绑定和 DLL，通过 UUID 固定一张卡并检查 llama.cpp 的实际卸载层数。CPU 使用原 0.3.38 AVX2 构建。启动门槛为 GGUF 文件大小加 768 MiB 工作区及 1536 MiB 余量，利用率低于 80%。每句前与空闲时每 2 秒采样 NVML。余量低于 1536 MiB 或利用率达到 90% 即让出设备。进行中的正常句在句边界释放；失败时持原 PCM 重试。90 秒冷却后在下一次识别时重新评估。切换模型时先释放旧 GPU 实例。运行时打包工具为 tools/pack_qwen_cuda.py，配套 NVIDIA CUDA Runtime 12.4.127、cuBLAS 12.4.5.8，ggml-base 和 ggml-cpu 取自匹配 0.3.37 sdist 的本地 AVX2 构建。


### 语音分段预设

分段预设和设备策略各自独立。
Config.speech_profiles 持久化 SpeechProfile 列表，speech_profile 保存当前标识。v2 配置未包含这两个可选字段时，恢复三个内置默认配置。内置响应优先采用 500 ms 静音和 6 s 最长句，均衡沿用 800 ms 和 15 s，准确率优先采用 1000 ms 和 15 s。起始预缓冲 300 ms、最短语音 250 ms、VAD 模式 2。设置窗口选择预设会填充现有分段控件，仍由“保存并应用”提交。用户可将当前参数另存为自定义预设、更新或删除自定义项。自定义项名称与标识唯一，内置项不可删除，删除活动项后回到均衡。识别继续按序执行，降低最大句长用于减少等待上限，不代表提高 ASR 吞吐或实时输出。

### 录音栏与设备恢复
R29–R30 的 lexicon.json 位于配置文件旁。按 ASCII 大小写折叠的前缀树单次扫描，优先最长片段，同长度优先显式纠错，按边界保护英文和数字。独立术语用于规范写法，权重决定 Qwen 提示顺序。每次解码获取已保存快照，词库修改不重载模型。原文与候选仅在 HUD 内存中保留，用户保存的词条和上一份词库落盘。

R31 在配置旁的 industry 目录按来源保存 SCEL 和更新偏好。后台线程通过 HTTPS 获取固定 ID，限制响应大小，校验格式、词包名称和记录完整性，原子替换后发布新快照。Qt 定时检查到期状态，手动与自动更新共用单个任务。个人词库保存与词包更新相互独立。Qwen 优先使用个人提示，总数上限 16，行业词不自动改写原文。

### R32 麦克风前处理
audio.denoise 与断句预设独立。Capture 在消费线程中按需建立单线程 PyAV 音频滤镜，低频高通、跟踪底噪、轻度人声均衡、高频衰减。补偿 afftdn 在 16 kHz 下的 400 采样点延迟，将输出拼回每帧 960 字节，保留待输出的原帧供失败回退。停止时用静音推动内部缓存，仅输出与原始完整帧等长的数据。直接旁路时无需加载滤镜。

UTF-8 TXT 每行一个术语，末尾空格加 0–100 的整数表示权重。需要保留末尾数字时使用 CSV 或 TSV，表头可用错词、正词、分类、权重、启用，其中正词必填。JSON version 1 支持规则迁移。导入暂存，保存时先保留 lexicon.previous.json，再原子替换正式文件。每份最多 5000 项。自动提取最近 50 条记录中跨至少 3 句的重复片段，候选仅供人工审阅。Qwen 术语提示默认关闭，选用最多 16 个启用且权重大于零的正词，术语预算 96 token，保留完整音频优先。原文指模型输出、应用纠错前的文字。

R27 以用户点击为历史开关，移除悬停和移出计时器。失败状态就地更新，不销毁用户正在浏览的记录。托盘只读识别队列长度，录音回调不执行 UI 操作。

R28 设备路由按磁盘权重大小估算显存，统一管理冷却、独立子进程和同句重试。各模型由各自后端加载、校验和转写。CUDA DLL 只在指定设备的子进程中加载。模型格式之外的文件沿用扫描校验。

标准 SenseVoice 和 Whisper 的 CUDA 子进程单独加载 runtime/ort12 中的 sherpa-onnx 1.10.46 绑定。打包时先组装 Qwen 和 ORT，再将官方 sherpa_onnx-1.10.46-cp311-cp311-win_amd64.whl 交给 tools/pack_sherpa_cuda.ps1 的 -Wheel，并用 -Release 指定发行目录。脚本校验 SHA-256，仅取绑定与许可文件。原 CPU 绑定 2.0.3 请求 API 28，直接搭配 GPU ORT 1.23.2 会导致进程异常退出。CUDA 工作进程检查 provider DLL 和设备主上下文。Faster-Whisper 通过 CTranslate2 校验运行设备并使用本地 tokenizer。Qwen 和分体 SenseVoice 保持原专用推理路径。

分体模型 GPU 运行库从独立的 Python 3.11 x64 安装目录通过 tools/pack_ort_cuda.ps1 组装到 runtime/ort12。使用 onnxruntime-gpu 1.23.2、nvidia-cudnn-cu12 9.3.0.75、nvidia-cufft-cu12 11.2.1.3，共用 Qwen 运行库的 cuBLAS 和 CUDA Runtime。须在同一 NTFS 卷上组装。显存低于 1536 MiB 时在句边界或空闲检测时释放，利用率达到 90% 首次采样后持续至少两秒才让出。设备读取失败后 90 秒冷却，下一句重新连接 NVML。
锚点保存录音栏坐标，按工作区上下余量放置历史。缩小态保留状态颜色与原有录音快捷键。重启经命令队列停止采集、排空队列、释放工作进程和互斥锁后启动新进程。沿用 qwen_device 配置键兼容已有安装。共享 NVML 选卡和余量策略，由子进程隔离 llama.cpp 与 ONNX Runtime CUDA 依赖。实际会话决定托盘状态。

### R33 开源预览发布
公开 GitHub 仓库只提交源代码、规格、测试和说明。配置、个人记录、音频、词包缓存、构建输出、大型模型与 CUDA 运行库通过 Git 忽略规则排除。SenseVoice 归一化数据作为第三方模型许可资产单独署名。首发仅创建源码 Preview，不附未经完整许可证审核的二进制包。