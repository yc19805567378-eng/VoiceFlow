"""Share GPU admission and recovery across isolated ASR workers."""
import logging
import threading
import time
from pathlib import Path

from .gpu import MIB, Nvidia, RESERVE_MIB, WORKSPACE_MIB
from .worker import Worker


def cuda_weights(model):
    if model.kind == 'faster-whisper':
        return [model.folder / 'model.bin']
    if model.kind == 'sensevoice':
        keys = ('encoder', 'ctc') if 'ctc' in model.files else ('model',)
    elif model.kind == 'whisper':
        keys = ('encoder', 'decoder')
    elif model.kind == 'qwen3-asr':
        keys = ('llm',)
    else:
        return []
    if not all(key in model.files for key in keys):
        return []
    return [Path(model.files[key]) for key in keys]


def supports_cuda(model):
    return bool(cuda_weights(model))


class RoutedASR:
    def __init__(self, model, cfg, refresh=lambda: None):
        self.model, self.cfg, self.refresh = model, cfg, refresh
        weights = cuda_weights(model)
        if not weights:
            raise ValueError('该模型格式缺少可用的 CUDA 适配器')
        size = sum(weight.stat().st_size for weight in weights)
        if model.kind == 'faster-whisper':
            # INT8 权重可能在加载时展开为半精度。
            size *= 2
        self.required = (size + MIB - 1) // MIB + WORKSPACE_MIB + RESERVE_MIB
        self.backend = model.kind
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.cooldown = 0
        self.busy_since = None
        self.worker = self.uuid = self.driver = None
        self.status = ''
        try:
            self._prepare()
        except Exception:
            self.close()
            raise
        self.monitor = threading.Thread(target=self._watch, daemon=True)
        self.monitor.start()

    @property
    def alive(self):
        return not self.stop.is_set() and (self.worker is None or self.worker.alive or bool(self.uuid))

    def _status(self, value):
        if self.status != value:
            self.status = value
            logging.info('%s %s', self.backend, value)
            self.refresh()

    def _release(self, reason):
        self.busy_since = None
        if self.worker:
            self.worker.close()
        self.worker = self.uuid = None
        self.cooldown = time.monotonic() + 90
        self._status('CPU · ' + reason)

    def _check_resident(self):
        try:
            free, busy, _ = self.driver.sample(self.uuid)
        except (AttributeError, OSError) as exc:
            self._driver_error(exc)
            return
        if free < RESERVE_MIB:
            self._release('显存余量不足')
        elif busy < 90:
            self.busy_since = None
        elif self.busy_since is None:
            self.busy_since = time.monotonic()
        elif time.monotonic() - self.busy_since >= 2:
            self._release('显卡持续繁忙')

    def _watch(self):
        while not self.stop.wait(2):
            # A sentence in flight owns its worker. Release at the next safe boundary.
            if self.lock.acquire(blocking=False):
                try:
                    if self.uuid and not self.stop.is_set():
                        self._check_resident()
                finally:
                    self.lock.release()

    def _driver_error(self, exc):
        logging.warning('%s 显卡状态不可读：%s', self.backend, exc)
        if self.driver:
            self.driver.close()
            self.driver = None
        if self.uuid:
            self._release('显卡状态不可读')
        else:
            self._status('CPU · 显卡状态不可读')
            self.cooldown = time.monotonic() + 90

    def _prepare(self):
        if self.uuid:
            self._check_resident()
        if not self.uuid and time.monotonic() >= self.cooldown:
            try:
                if not self.driver:
                    self.driver = Nvidia()
                free, busy, uuid = self.driver.sample()
            except (OSError, AttributeError) as exc:
                self._driver_error(exc)
            else:
                if free >= self.required and busy < 80:
                    if self.worker:
                        self.worker.close()
                        self.worker = None
                    try:
                        self.worker = Worker(self.model, self.cfg, uuid)
                    except Exception as exc:
                        logging.warning('%s CUDA 初始化失败：%s', self.backend, exc)
                        self._release('CUDA 加载失败')
                    else:
                        self.uuid = uuid
                        self._status(self.worker.status)
                        self._check_resident()
                else:
                    self.cooldown = time.monotonic() + 90
                    self._status('CPU · 显存余量不足或显卡繁忙')
        if self.worker is None or not self.worker.alive:
            if self.worker:
                self._release('推理进程中断')
            self.worker = Worker(self.model, self.cfg)

    def decode(self, pcm, *, hints=()):
        options = {'hints': hints} if hints else {}
        with self.lock:
            self._prepare()
            try:
                return self.worker.decode(pcm, **options)
            except Exception:
                if not self.uuid:
                    raise
                self._release('GPU 推理中断，已切换 CPU')
                self._prepare()
                return self.worker.decode(pcm, **options)

    def yield_gpu(self):
        with self.lock:
            if self.uuid:
                self._release("模型切换")

    def close(self):
        self.stop.set()
        with self.lock:
            if self.worker:
                self.worker.close()
                self.worker = None
            if self.driver:
                self.driver.close()
                self.driver = None


# Used by existing Qwen diagnostic tools.
RoutedQwen = RoutedASR

