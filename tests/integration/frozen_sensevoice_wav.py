"""用指定的真实发行版、模型目录和已知 16 kHz 中文 WAV 验证推理。"""
import argparse
import multiprocessing
from pathlib import Path
import sys
import wave

from voiceflow.asr.worker import Worker
from voiceflow.config import Config
from voiceflow.models import scan


def main():
    parser = argparse.ArgumentParser()
    for arg in ("exe", "models", "wav"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--expect", required=True)
    args = parser.parse_args()
    catalog, issues = scan(args.models.resolve())
    model = next((m for m in catalog if "ctc" in m.files), None)
    if not model:
        raise ValueError(f"未发现分体 SenseVoice：{issues}")
    multiprocessing.set_executable(str(args.exe.resolve()))
    sys.frozen = True
    with wave.open(str(args.wav), "rb") as wav:
        assert (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) == (16000, 1, 2)
        pcm = wav.readframes(wav.getnframes())
    worker = Worker(model, Config())
    try:
        text = worker.decode(pcm)
        print(text)
        assert text == args.expect, "实际转写与参考文本不一致"
    finally:
        worker.close()


if __name__ == "__main__":
    main()
