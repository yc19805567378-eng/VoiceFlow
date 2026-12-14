class Faster:
    def __init__(self, model, cfg, cuda=False):
        if not (model.folder / "tokenizer.json").is_file():
            raise ValueError("缺少本地 tokenizer.json，请补齐 CTranslate2 模型目录")
        from faster_whisper import WhisperModel
        compute = 'int8'
        if cuda:
            import ctranslate2
            types = ctranslate2.get_supported_compute_types('cuda', 0)
            compute = 'float16' if 'float16' in types else 'auto'
        self.engine = WhisperModel(str(model.folder), device='cuda' if cuda else 'cpu', compute_type=compute,
                                   cpu_threads=cfg.threads, local_files_only=True)
        self.status = 'CPU'
        if cuda:
            if self.engine.model.device != 'cuda':
                raise RuntimeError('CTranslate2 未使用 CUDA 设备')
            self.status = f'CUDA · Faster-Whisper · {self.engine.model.compute_type}'
        self.language = None if cfg.language == "auto" else cfg.language
        if self.language and self.language not in self.engine.supported_languages:
            raise ValueError("此模型不支持所选语言")
        if (self.language and self.engine.model.is_multilingual
                and self.engine.hf_tokenizer.token_to_id(f"<|{self.language}|>") is None):
            raise ValueError(f"本地词表没有语言标记 {self.language}，请使用 auto 或其他模型")

    def decode(self, samples):
        segments, _ = self.engine.transcribe(samples, language=self.language,
                                             vad_filter=False, condition_on_previous_text=False)
        return "".join(part.text for part in segments).strip()
