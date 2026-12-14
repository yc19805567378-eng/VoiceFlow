"""FP16 SenseVoiceSmall encoder + CTC + SentencePiece 本地推理。"""
import json
from pathlib import Path
import re

import kaldi_native_fbank as knf
import numpy as np
import onnxruntime as ort
import sentencepiece as spm


class SplitSenseVoice:
    def __init__(self, model, cfg, cuda=False):
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = cfg.threads
        opts.log_severity_level = 3
        providers = ['CPUExecutionProvider']
        if cuda:
            if 'CUDAExecutionProvider' not in ort.get_available_providers():
                raise RuntimeError('当前 ONNX Runtime 缺少 CUDA 支持')
            providers.insert(0, ('CUDAExecutionProvider', {'device_id': 0, 'cudnn_conv_algo_search': 'HEURISTIC',
                                                          'arena_extend_strategy': 'kSameAsRequested'}))
        self.encoder = ort.InferenceSession(model.files['encoder'], opts, providers=providers)
        self.ctc = ort.InferenceSession(model.files['ctc'], opts, providers=providers)
        self.status = 'CPU'
        if cuda:
            for session in (self.encoder, self.ctc):
                if session.get_providers()[0] != 'CUDAExecutionProvider':
                    raise RuntimeError('SenseVoice CUDA 会话创建失败，请检查 CUDA 12、cuDNN 9 和显存')
                session.disable_fallback()
            self.status = 'CUDA · SenseVoice FP16'
        self.tokens = spm.SentencePieceProcessor(model_file=model.files["tokenizer"])
        meta = self.encoder.get_modelmeta().custom_metadata_map
        language = json.loads(meta["lid_dict"])[cfg.language]
        norm = json.loads(meta["textnorm_dict"])["withitn" if cfg.itn else "woitn"]
        self.prompts = np.array([[language, 1, 2, norm]], dtype=np.int64)
        cmvn = model.folder / "am.mvn"
        if not cmvn.is_file():
            cmvn = Path(__file__).with_name("sensevoice-small-am.mvn")
        blocks = re.findall(r"<LearnRateCoef>\s+0\s*\[([^\]]+)\]", cmvn.read_text("ascii"))
        self.shift, self.scale = [np.fromstring(b, sep=" ", dtype=np.float32) for b in blocks]
        if self.shift.size != 560 or self.scale.size != 560:
            raise ValueError("am.mvn 的归一化参数应为 560 维")
        self.opts = knf.FbankOptions()
        self.opts.frame_opts.dither = 0
        self.opts.frame_opts.window_type = "hamming"
        self.opts.mel_opts.num_bins = 80

    def decode(self, samples):
        fbank = knf.OnlineFbank(self.opts)
        fbank.accept_waveform(16000, (samples * 32768).tolist())
        n = fbank.num_frames_ready
        if not n:
            return ""
        frames = np.stack([fbank.get_frame(i) for i in range(n)])
        # LFR：每 6 帧取一个中心，左右各取 3 帧，边界重复首末帧。
        indices = np.arange(0, n, 6)[:, None] + np.arange(-3, 4)
        stacked = frames[np.clip(indices, 0, n-1)].reshape(-1, 560)
        features = ((stacked + self.shift) * self.scale).astype(np.float16)[None, :, :]
        encoded, = self.encoder.run(["encoder_out"], {"speech_feat": features,
            "mask": np.ones(features.shape[:2], np.float16), "prompt_ids": self.prompts})
        ids, = self.ctc.run(["topk_indices"], {"enc_out": encoded})
        best = ids[0, 4:, 0]
        unique = best[np.r_[True, best[1:] != best[:-1]]]
        return self.tokens.decode([int(i) for i in unique if i != 0]).strip()
