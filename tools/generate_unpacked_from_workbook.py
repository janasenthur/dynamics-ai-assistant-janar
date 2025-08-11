#!/usr/bin/env python3
"""
Generate tools/requirements_unpacked.zip by parsing the configuration workbook (xlsx)
into a SolutionSpec and emitting an unpacked folder.

Usage:
  python tools/generate_unpacked_from_workbook.py "C:\\path\\to\\requirementsFolder"
"""
import os
import sys
import tempfile
from pathlib import Path

THIS_DIR = Path(__file__).parent
sys.path.insert(0, str(THIS_DIR))

from workbook_parser import parse_workbook_to_spec  # type: ignore
from solution_generator import generate_unpacked, zip_dir  # type: ignore

def find_xlsx(folder: str) -> str | None:
    for root, _, files in os.walk(folder):
        for fn in files:
            if fn.lower().endswith('.xlsx'):
                return os.path.join(root, fn)
    return None


def main():
    if len(sys.argv) < 2:
        print("Provide folder path containing the workbook (.xlsx)")
        sys.exit(2)
    folder = sys.argv[1]
    xlsx = find_xlsx(folder)
    if not xlsx:
        print("No .xlsx found under folder")
        sys.exit(2)
    spec = parse_workbook_to_spec(xlsx, unique_name='auto_solution', friendly_name='Auto Solution', publisher_prefix='new')
    # Ensure required non-empty strings
    spec.unique_name = spec.unique_name or 'auto_solution'
    spec.friendly_name = spec.friendly_name or 'Auto Solution'
    spec.publisher_prefix = spec.publisher_prefix or 'new'
    # Guarantee at least one entity to avoid empty RootComponents in Solution.xml
    if not spec.entities:
        from solution_generator import EntitySpec  # type: ignore
        spec.entities = [EntitySpec(logical_name='placeholder', display_name='Placeholder')]
    tmp_root = Path(tempfile.mkdtemp(prefix='unpacked_'))
    out_dir = tmp_root / f"{spec.unique_name}_unpacked"
    generate_unpacked(spec, out_dir)
    zbytes = zip_dir(out_dir)
    out_zip = THIS_DIR / 'requirements_unpacked.zip'
    out_zip.write_bytes(zbytes)
    print(f"Wrote: {out_zip}")

if __name__ == '__main__':
    main()
