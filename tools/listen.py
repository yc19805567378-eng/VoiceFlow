from voiceflow.audio import Capture
from voiceflow.config import Config

if __name__ == "__main__":
    mic = Capture(Config(), lambda pcm: print(f"切句 {len(pcm)/32000:.2f} 秒"), print)
    mic.start()
    try:
        input("正在监听；按回车停止。")
    finally:
        mic.stop()
