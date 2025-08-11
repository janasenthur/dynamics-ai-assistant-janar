#!/usr/bin/env python3
"""
Generate a minimal unpacked solution (no Entities) and pack it. Useful to validate the pack/import pipeline.
"""
from pathlib import Path
import tempfile

from solution_generator import SolutionSpec, generate_unpacked
from packer import pack_unpacked_to_zip

def main():
    spec = SolutionSpec(unique_name='auto_solution', friendly_name='Auto Solution', publisher_prefix='new', entities=[])
    tmp_root = Path(tempfile.gettempdir()) / 'min_sol_tmp'
    if tmp_root.exists():
        import shutil
        shutil.rmtree(tmp_root, ignore_errors=True)
    out_dir = tmp_root / f"{spec.unique_name}_unpacked"
    generate_unpacked(spec, out_dir, include_entities=False)
    out_zip = Path(__file__).parent / 'requirements_packed.zip'
    # Pack directly from folder
    try:
        pack_unpacked_to_zip(str(out_dir), str(out_zip), managed=False)
        print(f"Wrote: {out_zip}")
    except Exception as e:
        print("Pack failed:", e)

if __name__ == '__main__':
    main()
