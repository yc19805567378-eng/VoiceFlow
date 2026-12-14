import os
import stat
from dataclasses import dataclass
from pathlib import Path

SKIP = {".venv", "venv", "logs", "node_modules", "__pycache__", ".git", "test_wavs"}
ORDER = ("sensevoice", "whisper", "faster-whisper", "qwen3-asr")
QWEN_FILES = {
    "frontend": "qwen3_asr_encoder_frontend.onnx",
    "backend": "qwen3_asr_encoder_backend.onnx",
    "llm": "qwen3_asr_llm.gguf",
}


@dataclass(frozen=True)
class Model:
    kind: str
    folder: Path
    key: str
    files: dict

    @property
    def label(self):
        if self.kind == "qwen3-asr":
            return f"Qwen3-ASR · GGUF · {self.folder.name}"
        if self.kind == "sensevoice" and "ctc" in self.files:
            return f"SenseVoice FP16 · {self.folder.name}"
        return f"{self.folder.name} ({self.kind})"


def scan(root):
    result = []
    issues = []
    for directory, subs, names in os.walk(root, onerror=lambda exc: issues.append(str(exc))):
        path = Path(directory)
        subs[:] = [s for s in subs if s.lower() not in SKIP and not
                   ((path / s).lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)]
        files = {name.lower(): str(path / name) for name in names}
        def add(kind, parts):
            result.append(Model(kind, path, f"{kind}/{path.relative_to(root).as_posix()}", parts))

        weights = files.get("model.int8.onnx") or files.get("model.onnx")
        if weights and "tokens.txt" in files:
            add("sensevoice", dict(model=weights, tokens=files["tokens.txt"]))
        split_encoder = "sensevoice-encoder.fp16.onnx"
        split_ctc = "sensevoice-ctc.fp16.onnx"
        if split_encoder in files or split_ctc in files:
            required = (split_encoder, split_ctc, "tokenizer.bpe.model")
            missing = [name for name in required if name not in files]
            if missing:
                issues.append(f"{path.name} 的分体 SenseVoice 缺少 {', '.join(missing)}")
            elif not weights or "tokens.txt" not in files:
                add("sensevoice", dict(encoder=files[split_encoder], ctc=files[split_ctc],
                                       tokenizer=files["tokenizer.bpe.model"]))
        if any(name in files for name in QWEN_FILES.values()):
            missing = [name for name in QWEN_FILES.values() if name not in files]
            if missing:
                issues.append(f"{path.name} 的 Qwen3-ASR 缺少 {', '.join(missing)}")
            else:
                add("qwen3-asr", {key: files[name] for key, name in QWEN_FILES.items()})
        encoders = sorted((n for n in files if n != split_encoder and n not in QWEN_FILES.values()
                           and "encoder" in n and n.endswith(".onnx")), key=lambda n: ("int8" not in n, n))
        decoders = [n for n in files if "decoder" in n and n.endswith(".onnx")]
        pairs = []
        for encoder in encoders:
            decoder = encoder.replace("encoder", "decoder", 1)
            if decoder not in files and len(encoders) == len(decoders) == 1:
                decoder = decoders[0]
            prefix = encoder.split("encoder", 1)[0]
            token_names = [n for n in files if n.startswith(prefix + "tokens") and n.endswith(".txt")]
            if not token_names:
                token_names = [n for n in files if n.startswith("tokens") and n.endswith(".txt")]
            if decoder in files and len(token_names) == 1:
                pairs.append((encoder, decoder, token_names[0]))
        if pairs and len({e.replace(".int8", "") for e, _, _ in pairs}) == 1:
            e, d, t = pairs[0]
            add("whisper", dict(encoder=files[e], decoder=files[d], tokens=files[t]))
        elif encoders:
            issues.append(f"{path.name} 的 encoder、decoder 或 tokens 无法唯一配对")
        if {"model.bin", "config.json"} <= files.keys():
            add("faster-whisper", {})
    result.sort(key=lambda m: (ORDER.index(m.kind), m.key.casefold()))
    return result, issues


def choose(models, saved):
    return next((m for m in models if m.key == saved), models[0] if models else None)
