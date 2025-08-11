#!/usr/bin/env python3
"""
Pack the previously generated tools/requirements_unpacked.zip into an importable solution ZIP
using Power Platform CLI (pac) or SolutionPackager.exe via tools/packer.py.
"""
import io
import os
import sys
import zipfile
import tempfile
from pathlib import Path

THIS_DIR = Path(__file__).parent
sys.path.insert(0, str(THIS_DIR))

from packer import pack_unpacked_to_zip  # type: ignore

def main():
    src_zip = THIS_DIR / "requirements_unpacked.zip"
    if not src_zip.exists():
        print(f"Missing {src_zip}")
        sys.exit(2)
    # Use a predictable temp dir name for easier retries in the same session
    tmp = Path(tempfile.gettempdir()) / "pack_tmp_static"
    if tmp.exists():
        # Clean any previous run
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(src_zip, 'r') as z:
        z.extractall(tmp)
    # Find the first directory inside tmp
    subdirs = [p for p in tmp.iterdir() if p.is_dir()]
    if not subdirs:
        print("Unpacked zip did not contain a folder")
        sys.exit(2)
    src_dir = subdirs[0]
    out_zip = THIS_DIR / "requirements_packed.zip"
    print(f"Packing {src_dir} -> {out_zip}")
    pack_unpacked_to_zip(str(src_dir), str(out_zip), managed=False)
    print(f"Wrote: {out_zip}")

if __name__ == "__main__":
    main()
