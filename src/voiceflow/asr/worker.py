import multiprocessing as mp
import logging
import os
import sys
from pathlib import Path


def serve(conn, model, cfg, gpu_uuid=None):
    os.environ["HF_HUB_OFFLINE"] = "1"
    try:
        import numpy as np
        if gpu_uuid:
            os.environ['CUDA_VISIBLE_DEVICES'] = gpu_uuid
        if gpu_uuid and model.kind != 'qwen3-asr':
            from ..config import home
            runtime = home() / 'runtime'
            ort_dir = runtime / 'ort12'
            capi = ort_dir / 'onnxruntime/capi'
            folders = [runtime / 'cuda/llama_cpp/lib', ort_dir / 'nvidia/cudnn/bin']
            if model.kind != 'faster-whisper':
                if not (capi / 'onnxruntime_providers_cuda.dll').is_file():
                    raise RuntimeError('缺少 ONNX Runtime CUDA 运行库')
                folders.extend([ort_dir / 'nvidia/cufft/bin', capi])
                sys.path.insert(0, str(ort_dir))
            # 保留目录句柄至进程退出，运行库可能在首次推理时才装载。
            dll_dirs = [os.add_dll_directory(str(folder)) for folder in folders]
            os.environ['PATH'] = os.pathsep.join([*map(str, folders), os.environ.get('PATH', '')])
        if model.kind == "qwen3-asr":
            # pythonw / PyInstaller GUI workers may have no standard streams.
            # llama.cpp temporarily redirects the C runtime descriptors on load.
            for name, fd in (("stdout", 1), ("stderr", 2)):
                if getattr(sys, name) is None:
                    stream = open(os.devnull, "w", encoding="utf-8")
                    if stream.fileno() != fd:
                        os.dup2(stream.fileno(), fd)
                    setattr(sys, name, stream)
            if gpu_uuid:
                from ..config import home
                runtime = home() / 'runtime' / 'cuda'
                lib = runtime / 'llama_cpp' / 'lib'
                if not lib.is_dir():
                    raise RuntimeError('缺少 Qwen CUDA 运行库')
                os.environ['LLAMA_CPP_LIB_PATH'] = str(lib)
                dll_search = os.add_dll_directory(str(lib))
                sys.path.insert(0, str(runtime))
            from .qwen_gguf import QwenASR
            engine = QwenASR(model, cfg, cuda=bool(gpu_uuid))
        elif model.kind == "faster-whisper":
            from .faster_whisper import Faster
            engine = Faster(model, cfg, cuda=bool(gpu_uuid))
        elif model.kind == "sensevoice" and "ctc" in model.files:
            from .split_sensevoice import SplitSenseVoice
            engine = SplitSenseVoice(model, cfg, cuda=bool(gpu_uuid))
        else:
            if gpu_uuid:
                # 在导入 sherpa 原生库前绑定带 CUDA 的 ONNX Runtime。
                import ctypes
                ort_library = ctypes.WinDLL(str(capi / 'onnxruntime.dll'))
            from .sherpa import Sherpa
            engine = Sherpa(model, cfg, cuda=bool(gpu_uuid))
        if gpu_uuid and not getattr(engine, 'status', '').startswith('CUDA'):
            raise RuntimeError('未能确认推理设备为 CUDA')
        conn.send((True, getattr(engine, "status", "CPU")))
        while True:
            request = conn.recv()
            if request is None:
                break
            try:
                pcm, hints = request if isinstance(request, tuple) else (request, ())
                samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
                text = engine.decode(samples, hints=hints) if hints else engine.decode(samples)
                conn.send((True, text))
            except Exception as exc:
                conn.send((False, f"识别失败：{type(exc).__name__}"))
    except Exception as exc:
        conn.send((False, f"无法加载 {model.label}：{exc}"))
    finally:
        conn.close()


class Worker:
    @property
    def alive(self):
        return self.proc.is_alive() and not self.conn.closed

    def __init__(self, model, cfg, gpu_uuid=None):
        ctx = mp.get_context("spawn")
        self.conn, child = ctx.Pipe()
        self.proc = ctx.Process(target=serve, args=(child, model, cfg, gpu_uuid), daemon=True)
        self.proc.start()
        child.close()
        try:
            self.status = self.receive(60 if gpu_uuid else 180)
        except Exception:
            self.close()
            raise

    def receive(self, timeout):
        if not self.conn.poll(timeout):
            self.close()
            raise TimeoutError("推理进程超时，请重新加载模型或减少线程数")
        try:
            ok, value = self.conn.recv()
        except EOFError as exc:
            self.proc.join(0.3)
            code = self.proc.exitcode
            detail = f'0x{code & 0xffffffff:08X}' if code is not None else '未知'
            logging.error('推理进程提前退出，退出码 %s', detail)
            raise RuntimeError(f'推理进程意外退出（{detail}），请检查内存并从托盘重新加载当前模型') from exc
        if not ok:
            raise RuntimeError(value)
        return value

    def decode(self, pcm, *, hints=()):
        self.conn.send((pcm, hints) if hints else pcm)
        return self.receive(180)

    def close(self):
        if self.conn.closed:
            return
        try:
            if self.proc.is_alive():
                self.conn.send(None)
        except (OSError, EOFError):
            pass
        self.conn.close()
        self.proc.join(2)
        if self.proc.is_alive():
            self.proc.terminate()
            self.proc.join()
