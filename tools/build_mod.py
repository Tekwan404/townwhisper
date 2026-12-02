import importlib.util
import os
from pathlib import Path
import py_compile
import sys
import tempfile
import zipfile


def main():
    if sys.version_info[:2] != (3, 7) or importlib.util.MAGIC_NUMBER.hex() != "420d0d0a":
        raise SystemExit("Expected CPython 3.7 with game bytecode magic 420d0d0a")
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python build_mod.py OUTPUT.ts4script")
    source_dir = Path(__file__).resolve().parents[1] / "mod"
    target = Path(sys.argv[1])
    with tempfile.TemporaryDirectory() as tmp:
        compiled_files = []
        for source in sorted(source_dir.glob("*.py")):
            if source.stem == "townwhisper_gfx_probe" and os.environ.get("TOWNWHISPER_DEV") != "1":
                continue
            compiled = Path(tmp) / (source.stem + ".pyc")
            py_compile.compile(str(source), str(compiled), dfile=source.name, doraise=True)
            compiled_files.append(compiled)
        with zipfile.ZipFile(str(target), "w", zipfile.ZIP_DEFLATED) as archive:
            for compiled in compiled_files:
                archive.write(str(compiled), compiled.name)
    print(target.resolve())


if __name__ == "__main__":
    main()
