# Third-party notices

VoiceFlow integrates independently licensed open-source packages. Their notices and license terms remain applicable. The lock file records the Python package versions used by this source snapshot.

| Component | License / notice |
|---|---|
| PySide6 / Qt for Python | LGPLv3, GPLv2/GPLv3, or commercial terms. Qt and PySide notices apply. |
| sherpa-onnx | Apache License 2.0. |
| Faster-Whisper and CTranslate2 | MIT. |
| ONNX Runtime | MIT. |
| llama-cpp-python | MIT. |
| WebRTC VAD wheels | MIT. |
| CapsWriter-derived Chinese ITN | MIT. The original notice is retained at `src/voiceflow/asr/CapsWriter-LICENSE.txt`. |
| `sensevoice-small-am.mvn` | SenseVoice-Small CMVN model data, under the FunASR Model Open Source License Agreement. Retain the SenseVoice-Small model name and FunAudioLLM / Alibaba attribution. Read the [official agreement](https://github.com/modelscope/FunASR/blob/main/MODEL_LICENSE) and [SenseVoice-Small model page](https://huggingface.co/FunAudioLLM/SenseVoiceSmall). |
| NumPy, PyAV, sounddevice, PyInstaller and transitive dependencies | Review each installed distribution's license and notices before binary redistribution. PyAV/FFmpeg build configuration can affect applicable notices. |

This list is a starting point, not a complete binary software bill of materials. The repository does not include large model weights, CUDA/cuDNN runtime DLLs, or downloaded Sogou SCEL files. Each model and data pack must be reviewed under its own terms. The project is released as source preview while a packaged-binary license review remains outstanding.
