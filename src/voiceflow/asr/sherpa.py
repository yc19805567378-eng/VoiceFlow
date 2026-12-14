import ctypes

import sherpa_onnx


def cuda_session_active():
    # 每个工作进程只运行一个模型。仅查询 CUDA 上下文，避免探测本身创建上下文。
    kernel = ctypes.WinDLL('kernel32')
    module = kernel.GetModuleHandleW
    module.argtypes = [ctypes.c_wchar_p]
    module.restype = ctypes.c_void_p
    if not module('onnxruntime_providers_cuda.dll'):
        return False
    driver = ctypes.WinDLL('nvcuda.dll')
    flags = ctypes.c_uint()
    active = ctypes.c_int()
    result = driver.cuDevicePrimaryCtxGetState(0, ctypes.byref(flags), ctypes.byref(active))
    return result == 0 and bool(active.value)


class Sherpa:
    def __init__(self, model, cfg, cuda=False):
        opts = dict(**model.files, num_threads=cfg.threads, provider='cuda' if cuda else 'cpu')
        if model.kind == "sensevoice":
            self.engine = sherpa_onnx.OfflineRecognizer.from_sense_voice(
                **opts, language=cfg.language, use_itn=cfg.itn)
        else:
            from pathlib import Path
            english_only = ".en-" in Path(model.files["encoder"]).name.lower()
            if english_only and cfg.language not in ("auto", "en"):
                raise ValueError("此 Whisper 模型仅支持英语，请选择 auto 或 en")
            self.engine = sherpa_onnx.OfflineRecognizer.from_whisper(
                **opts, language="en" if english_only else ("" if cfg.language == "auto" else cfg.language),
                task="transcribe")
        self.status = 'CPU'
        if cuda:
            if not cuda_session_active():
                raise RuntimeError('sherpa-onnx 没有建立 CUDA 会话')
            self.status = 'CUDA · ' + ('SenseVoice' if model.kind == 'sensevoice' else 'Whisper ONNX')

    def decode(self, samples):
        stream = self.engine.create_stream()
        stream.accept_waveform(16000, samples)
        self.engine.decode_stream(stream)
        return stream.result.text.strip()
