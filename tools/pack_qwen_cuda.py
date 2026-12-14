"""Assemble the optional Windows runtime from verified local build inputs."""
import argparse
import hashlib
import shutil
import zipfile
from pathlib import Path


def extract(wheel, output, select):
    with zipfile.ZipFile(wheel) as archive:
        for entry in archive.infolist():
            path = Path(entry.filename)
            target = select(path)
            if target is None or entry.is_dir():
                continue
            dest = (output / target).resolve()
            if not dest.is_relative_to(output.resolve()):
                raise ValueError('Invalid wheel path')
            dest.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(entry) as src, dest.open('wb') as out:
                shutil.copyfileobj(src, out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('release', 'llama', 'cudart', 'cublas', 'avx2'):
        parser.add_argument('--' + name, required=True, type=Path)
    args = parser.parse_args()
    with args.llama.open('rb') as source:
        if hashlib.file_digest(source, 'sha256').hexdigest() != '7081c0ad7b4a2b63c7e62e6f144d464401352d9adec69c4a63182c1dded8a2ba':
            raise ValueError('Expected llama-cpp-python 0.3.37 cu124 Windows x64 wheel')
    out = args.release / 'runtime' / 'cuda'
    lib = out / 'llama_cpp' / 'lib'
    extract(args.llama, out, lambda p: p if (p.parts[0]=='llama_cpp' and p.suffix in ('.py','.dll')) or '.dist-info' in p.parts[0] else None)
    for wheel in (args.cudart, args.cublas):
        def runtime_file(p):
            if p.name.lower() in ('cudart64_12.dll','cublas64_12.dll','cublaslt64_12.dll'):
                return Path('llama_cpp/lib') / p.name
            if 'license' in p.name.lower():
                return Path('licenses') / wheel.stem / p.name
        extract(wheel, out, runtime_file)
    for name in ('ggml-cpu.dll', 'ggml-base.dll'):
        shutil.copy2(args.avx2 / name, lib / name)


if __name__ == '__main__':
    main()
