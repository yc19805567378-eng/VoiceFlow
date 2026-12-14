"""Read driver telemetry without creating a CUDA context or waking the GPU via inference."""
import ctypes as c
import os
from pathlib import Path

MIB = 1024 * 1024
RESERVE_MIB = 1536
WORKSPACE_MIB = 768


class Memory(c.Structure):
    _fields_ = [(key, c.c_ulonglong) for key in ('total', 'free', 'used')]


class Utilization(c.Structure):
    _fields_ = [('gpu', c.c_uint), ('memory', c.c_uint)]


class Nvidia:
    def __init__(self):
        self.lib = c.CDLL(str(Path(os.environ['SystemRoot']) / 'System32' / 'nvml.dll'))
        self.check(self.lib.nvmlInit_v2())

    @staticmethod
    def check(code):
        if code:
            raise OSError(f'NVML {code}')

    def sample(self, uuid=None):
        count = c.c_uint()
        self.check(self.lib.nvmlDeviceGetCount_v2(c.byref(count)))
        candidates = []
        for i in range(count.value):
            device, name = c.c_void_p(), c.create_string_buffer(96)
            mem, util = Memory(), Utilization()
            self.check(self.lib.nvmlDeviceGetHandleByIndex_v2(i, c.byref(device)))
            self.check(self.lib.nvmlDeviceGetUUID(device, name, len(name)))
            ident = name.value.decode('ascii')
            if uuid and uuid != ident:
                continue
            self.check(self.lib.nvmlDeviceGetMemoryInfo(device, c.byref(mem)))
            self.check(self.lib.nvmlDeviceGetUtilizationRates(device, c.byref(util)))
            candidates.append((mem.free // MIB, util.gpu, ident))
        if not candidates:
            raise OSError('未检测到可用的 NVIDIA 显卡')
        return max(candidates, key=lambda item: (item[1] < 80, item[0]))

    def close(self):
        self.lib.nvmlShutdown()

