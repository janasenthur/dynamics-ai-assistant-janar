#!/usr/bin/env python3
"""
Prints sheet names and header rows detected for the workbook.
Usage:
  python tools/peek_workbook.py "C:\\path\\to\\CDP_Dental_Config_Workbook.xlsx"
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from workbook_parser import introspect_workbook  # type: ignore

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print('usage: python tools/peek_workbook.py <path-to-xlsx>')
        raise SystemExit(2)
    info = introspect_workbook(sys.argv[1])
    for s in info['sheets']:
        print(f"- {s['name']}: {', '.join(s['headers'])}")
