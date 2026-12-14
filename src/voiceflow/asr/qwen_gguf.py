"""离线 Qwen3-ASR 分体 ONNX 编码器与 GGUF 文本解码器。"""
import ctypes
import re

import gguf
import llama_cpp as llama
import numpy as np
import onnxruntime as ort
from faster_whisper.feature_extractor import FeatureExtractor


LANGUAGE = {'auto': '', 'zh': 'Chinese', 'en': 'English', 'ja': 'Japanese',
            'ko': 'Korean', 'yue': 'Cantonese'}


class QwenASR:
    def __init__(self, model, cfg, cuda=False):
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = cfg.threads
        opts.inter_op_num_threads = 1
        opts.log_severity_level = 3
        cpu = ['CPUExecutionProvider']
        self.front = ort.InferenceSession(model.files['frontend'], opts, providers=cpu)
        self.back = ort.InferenceSession(model.files['backend'], opts, providers=cpu)
        self.mel = FeatureExtractor(feature_size=128)
        self.dtype = np.float16 if self.front.get_inputs()[0].type == 'tensor(float16)' else np.float32
        self.status = 'CPU'
        offload = []
        if cuda:
            @llama.llama_log_callback
            def inspect_load(level, message, userdata):
                match = re.search(rb'offloaded (\d+)/(\d+) layers to GPU', message or b'')
                if match:
                    offload.append(int(match[1]))
            self._native_log = inspect_load
            llama.llama_log_set(inspect_load, None)
        self.decoder = llama.Llama(model_path=model.files['llm'], n_ctx=2048, n_batch=1536,
                                   n_threads=cfg.threads, n_threads_batch=cfg.threads,
                                   n_gpu_layers=-1 if cuda else 0, verbose=False)
        if cuda:
            if not any(offload):
                raise RuntimeError("CUDA 未报告已卸载的模型层")
            self.status = f"CUDA · {max(offload)} 层"
        reader = gguf.GGUFReader(model.files['llm'])
        self.table = next(t for t in reader.tensors if t.name == 'token_embd.weight')
        self.itn = cfg.itn and cfg.language in ('auto', 'zh', 'yue')
        language = LANGUAGE[cfg.language]
        prefix = '<|im_start|>system\nYou are a helpful assistant.<|im_end|><|im_start|>user\n<|audio_start|>'
        suffix = '<|audio_end|><|im_end|><|im_start|>assistant\n'
        if language:
            suffix += 'language ' + language
        self.before = self._embed(prefix)
        self.cached_hints = ()
        self.context_prefix = self.before
        self.after = self._embed(suffix + '<asr_text>')
        self.stop = {self.decoder.token_eos(), *self.decoder.tokenize(b'<|im_end|>', add_bos=False, special=True)}

    def _embed(self, text):
        ids = self.decoder.tokenize(text.encode(), add_bos=False, special=True)
        return gguf.quants.dequantize(self.table.data[ids], self.table.tensor_type)

    def _encode(self, samples):
        mel = self.mel(samples, padding=0).astype(self.dtype)
        frames = mel.shape[1]
        mel = np.pad(mel, ((0, 0), (0, (-frames) % 100)))
        chunks = [self.front.run(None, {'chunk_mel': mel[None, :, i:i+100]})[0]
                  for i in range(0, mel.shape[1], 100)]
        full, tail = divmod(frames, 100)
        length = full * 13 + (tail + 7) // 8
        hidden = np.concatenate(chunks, axis=1)[:, :length]
        mask = np.zeros((1, 1, length, length), dtype=self.dtype)
        return self.back.run(None, {'hidden_states': hidden, 'attention_mask': mask})[0][0]

    def _context(self, hints):
        if not hints:
            return self.before
        if hints != self.cached_hints:
            terms = []
            for term in hints:
                candidate = '、'.join([*terms, term])
                if len(self.decoder.tokenize(candidate.encode(), add_bos=False, special=False)) <= 96:
                    terms.append(term)
            prefix = '<|im_start|>system\n' + '、'.join(terms) + '<|im_end|><|im_start|>user\n<|audio_start|>'
            self.context_prefix = self._embed(prefix) if terms else self.before
            self.cached_hints = hints
        return self.context_prefix

    def decode(self, samples, *, hints=()):
        if len(samples) < 160:
            return ''
        audio = self._encode(samples)
        before = self._context(hints)
        if len(before) + len(audio) + len(self.after) > 1536:
            before = self.before
        embedded = np.ascontiguousarray(np.vstack((before, audio, self.after)), dtype=np.float32)
        count, dimension = embedded.shape
        if count > 1536 or dimension != self.decoder.n_embd():
            raise ValueError('音频过长或 Qwen3-ASR 编码器与 GGUF 维度不匹配')
        ctx = self.decoder.ctx
        llama.llama_memory_clear(llama.llama_get_memory(ctx), True)
        # Qwen3-VL 的多维位置编码需要连续的四组位置。显式分配全部位置槽。
        batch = llama.llama_batch_init(count * 4, dimension, 1)
        try:
            batch.n_tokens = count
            ctypes.memmove(batch.embd, embedded.ctypes.data, embedded.nbytes)
            pos = np.arange(count, dtype=np.int32)
            positions = np.concatenate((pos, pos, pos, np.zeros_like(pos)))
            ctypes.memmove(batch.pos, positions.ctypes.data, positions.nbytes)
            for i in range(count):
                batch.n_seq_id[i] = 1
                batch.seq_id[i][0] = 0
                batch.logits[i] = i == count - 1
            if llama.llama_decode(ctx, batch) != 0:
                raise RuntimeError('Qwen3-ASR 音频提示解码失败')
        finally:
            llama.llama_batch_free(batch)
        output = []
        for _ in range(512):
            logits = llama.llama_get_logits_ith(ctx, -1)
            token = int(np.argmax(np.ctypeslib.as_array(logits, shape=(self.decoder.n_vocab(),))))
            if token in self.stop:
                break
            output.append(token)
            value = llama.llama_token(token)
            if llama.llama_decode(ctx, llama.llama_batch_get_one(ctypes.pointer(value), 1)) != 0:
                raise RuntimeError('Qwen3-ASR 文字解码失败')
        else:
            raise RuntimeError('Qwen3-ASR 超出单句解码长度')
        text = self.decoder.detokenize(output).decode('utf-8').strip()
        if self.itn:
            from .qwen_itn import chinese_to_num
            text = chinese_to_num(text)
        return text
