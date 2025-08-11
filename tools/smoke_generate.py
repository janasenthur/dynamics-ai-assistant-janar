#!/usr/bin/env python3
"""
End-to-end smoke: parse workbook folder -> generate unpacked zip -> pack -> print outputs.
Usage:
  python tools/smoke_generate.py "C:\\path\\to\\requirementsFolder"
"""
import sys
import subprocess
from pathlib import Path

THIS_DIR = Path(__file__).parent

def main():
    if len(sys.argv) < 2:
        print("Provide folder path containing the workbook (.xlsx)")
        sys.exit(2)
    folder = sys.argv[1]
    # 1) Generate unpacked
    subprocess.run([sys.executable, str(THIS_DIR / 'generate_unpacked_from_workbook.py'), folder], check=True)
    # 2) Pack
    subprocess.run([sys.executable, str(THIS_DIR / 'pack_from_unpacked_zip.py')], check=True)
    out_zip = THIS_DIR / 'requirements_packed.zip'
    if out_zip.exists():
        print(f"OK: {out_zip}")
    else:
        print("Pack did not produce output")

if __name__ == '__main__':
    main()
