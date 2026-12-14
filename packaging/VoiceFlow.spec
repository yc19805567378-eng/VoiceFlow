from pathlib import Path
from PyInstaller.utils.hooks import collect_dynamic_libs, collect_data_files, copy_metadata, collect_submodules

root = Path(SPECPATH).parent
binaries = []
datas = []
datas.append((str(root/"src/voiceflow/asr/sensevoice-small-am.mvn"), "voiceflow/asr"))
datas.append((str(root/"src/voiceflow/asr/CapsWriter-LICENSE.txt"), "voiceflow/asr"))
for module in ("sherpa_onnx", "ctranslate2", "onnxruntime", "av", "llama_cpp"):
    binaries += collect_dynamic_libs(module)
for module in ("faster_whisper", "huggingface_hub"):
    datas += collect_data_files(module, excludes=["**/*.onnx", "**/*.bin"])
for dist in ("sherpa-onnx", "sherpa-onnx-core", "faster-whisper", "ctranslate2", "huggingface-hub", "tokenizers", "av"):
    datas += copy_metadata(dist)
hidden = ["keyboard._winkeyboard"] + collect_submodules("av")
a = Analysis([str(root/"launch.py")], pathex=[str(root/"src")], binaries=binaries,
             datas=datas, hiddenimports=hidden, excludes=["torch", "tensorflow", "IPython", "pytest", "tkinter", "pystray", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml", "PySide6.QtQuick"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="VoiceFlow", console=False, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="VoiceFlow", upx=False)
