"""用发行版启动真正的 ASR 子进程，仅验证损坏模型处理和依赖加载。"""
from pathlib import Path
import multiprocessing as mp
import os
import sys
import tempfile
from voiceflow.asr.worker import Worker
from voiceflow.config import Config, home
from voiceflow.models import scan


def main():
    project = home()
    exe = project/"dist"/"VoiceFlow"/"VoiceFlow.exe"
    mp.set_executable(str(exe))
    sys.frozen = True  # 让开发用驱动生成与 PyInstaller 父进程相同的启动参数。
    os.environ.pop("PYTHONPATH",None)
    os.environ["PATH"] = str(Path(os.environ["SYSTEMROOT"])/"System32")
    with tempfile.TemporaryDirectory(dir=project/".work") as temp:
        root = Path(temp)
        for folder, names in (("ct2",["config.json","tokenizer.json","model.bin"]),
                              ("sense",["model.onnx","tokens.txt"]),
                              ("whisper",["encoder.onnx","decoder.onnx","tokens.txt"])):
            sub = root/folder
            sub.mkdir()
            for name in names:
                (sub/name).write_bytes(b"{}" if name.endswith(".json") else b"invalid")
        models,_ = scan(root)
        for model in models:
            try:
                worker = Worker(model,Config())
            except Exception as exc:
                detail = str(exc)
                print(model.kind,detail,flush=True)
                if any(word in detail for word in ("No module named", "DLL load failed", "distribution metadata","No package metadata","not installed")):
                    raise
            else:
                worker.close()
                raise AssertionError("损坏模型被错误接受")


if __name__ == "__main__":
    main()
