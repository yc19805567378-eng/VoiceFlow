import argparse
import wave
from voiceflow.asr.worker import Worker
from voiceflow.config import Config, home
from voiceflow.models import ORDER, scan


def recognize(model, wav):
    with wave.open(str(wav), "rb") as f:
        if (f.getframerate(), f.getnchannels(), f.getsampwidth()) != (16000, 1, 2):
            raise ValueError("测试音频须为 PCM16、单声道、16 kHz")
        pcm = f.readframes(f.getnframes())
    worker = Worker(model, Config())
    try:
        return worker.decode(pcm)
    finally:
        worker.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=ORDER)
    parser.add_argument("wav")
    args = parser.parse_args()
    models, _ = scan(home() / "models")
    model = next((m for m in models if m.kind == args.kind), None)
    if not model:
        parser.error("缺少指定类型的本地模型")
    print(recognize(model, args.wav))
