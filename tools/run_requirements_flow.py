#!/usr/bin/env python3
"""
Call the backend requirements endpoints:
- POST /requirements/analyze -> saves tools/req_analysis.json and tools/req_summary.html
- POST /requirements/generate_zip -> saves tools/requirements_unpacked.zip

Usage:
  python tools/run_requirements_flow.py "C:\\path\\to\\requirementsFolder"

This script uses only the Python standard library.
"""
import json
import os
import sys
import urllib.request
import urllib.error

# Allow importing sibling modules when executed directly
THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if THIS_DIR not in sys.path:
    sys.path.insert(0, THIS_DIR)
try:
    from workbook_parser import parse_workbook_to_spec  # type: ignore
    from solution_generator import generate_unpacked  # type: ignore
    from packer import pack_unpacked_to_zip  # type: ignore
except Exception:
    parse_workbook_to_spec = None  # type: ignore
    generate_unpacked = None  # type: ignore
    pack_unpacked_to_zip = None  # type: ignore

def post_json(url: str, payload: dict) -> bytes:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=300) as resp:
        return resp.read()

def main():
    if len(sys.argv) < 2:
        print("ERROR: Provide the requirements folder path as the first argument.")
        print("Example: python tools/run_requirements_flow.py C:\\Users\\janar\\Downloads\\DentalSystem")
        sys.exit(2)
    folder = sys.argv[1]
    if not os.path.isdir(folder):
        print(f"ERROR: Folder not found: {folder}")
        sys.exit(2)

    base = os.environ.get("BACKEND_BASE", "http://127.0.0.1:8000")
    analyze_url = f"{base}/requirements/analyze"
    zip_url = f"{base}/requirements/generate_zip"
    packed_url = f"{base}/requirements/generate_packed_zip"

    tools_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)))
    analysis_json_path = os.path.join(tools_dir, "req_analysis.json")
    summary_html_path = os.path.join(tools_dir, "req_summary.html")
    zip_out_path = os.path.join(tools_dir, "requirements_unpacked.zip")
    packed_out_path = os.path.join(tools_dir, "requirements_packed.zip")

    payload = {"folder": folder}

    print(f"Analyzing folder: {folder}")
    try:
        raw = post_json(analyze_url, payload)
        obj = json.loads(raw.decode("utf-8"))
        with open(analysis_json_path, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
        with open(summary_html_path, "w", encoding="utf-8") as f:
            f.write(obj.get("summary_html", ""))
        print(f"Wrote: {analysis_json_path} and {summary_html_path}")
    except urllib.error.HTTPError as e:
        print("HTTP error on analyze:", e.read().decode("utf-8", errors="ignore"))
        raise

    print("Generating unpacked ZIP from requirements…")
    try:
        raw_zip = post_json(zip_url, payload)
        with open(zip_out_path, "wb") as f:
            f.write(raw_zip)
        print(f"Wrote: {zip_out_path}")
    except urllib.error.HTTPError as e:
        print("HTTP error on generate_zip:", e.read().decode("utf-8", errors="ignore"))
        raise

    print("Generating PACKED solution ZIP from requirements…")
    try:
        raw_packed = post_json(packed_url, payload)
        with open(packed_out_path, "wb") as f:
            f.write(raw_packed)
        print(f"Wrote: {packed_out_path}")
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", errors="ignore")
        print("HTTP error on generate_packed_zip:", msg)
        print("Hint: Ensure Power Platform CLI (pac) or SolutionPackager.exe is installed and on PATH on this machine.")

    # Local fallback: parse workbook and pack directly, if tools available
    if parse_workbook_to_spec and generate_unpacked and pack_unpacked_to_zip:
        try:
            # find an .xlsx under the folder
            xlsx_path = None
            for root, _, files in os.walk(folder):
                for fn in files:
                    if fn.lower().endswith('.xlsx'):
                        xlsx_path = os.path.join(root, fn)
                        break
                if xlsx_path:
                    break
            if not xlsx_path:
                print("No .xlsx found for local packing fallback; skipping.")
                return
            spec = parse_workbook_to_spec(
                xlsx_path,
                unique_name="auto_solution",
                friendly_name="Auto Solution",
                publisher_prefix="new",
            )
            from pathlib import Path
            import tempfile
            tmp_root = Path(tempfile.mkdtemp(prefix="unpacked_"))
            out_dir = tmp_root / f"{spec.unique_name}_unpacked"
            generate_unpacked(spec, out_dir)
            pack_unpacked_to_zip(str(out_dir), packed_out_path, managed=False)
            print(f"Locally packed to: {packed_out_path}")
        except Exception as ex:
            print("Local pack fallback failed:", ex)

if __name__ == "__main__":
    main()
