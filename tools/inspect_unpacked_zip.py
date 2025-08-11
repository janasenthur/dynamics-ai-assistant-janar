#!/usr/bin/env python3
"""
Inspect tools/requirements_unpacked.zip and print key parts of Other/Solution.xml
and presence of Entities to validate before packing.
"""
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

ZIP_PATH = Path(__file__).parent / 'requirements_unpacked.zip'

def main():
    if not ZIP_PATH.exists():
        print(f"Missing {ZIP_PATH}")
        sys.exit(2)
    with zipfile.ZipFile(ZIP_PATH, 'r') as z:
        # Find root folder inside zip
        names = z.namelist()
        root_prefix = None
        for n in names:
            parts = Path(n)
            if parts.parts and parts.parts[0] and parts.parts[0].endswith('_unpacked'):
                root_prefix = parts.parts[0]
                break
        if not root_prefix:
            root_prefix = Path(names[0]).parts[0]
        sol_path = f"{root_prefix}/Other/Solution.xml"
        data = z.read(sol_path)
        xml = ET.fromstring(data)
        # Extract fields
        manifest = xml.find('SolutionManifest')
        if manifest is None:
            print("No SolutionManifest found")
            sys.exit(1)
        uname = manifest.findtext('UniqueName')
        version = manifest.findtext('Version')
        managed = manifest.findtext('Managed')
        pub = manifest.find('Publisher')
        pub_unique = pub.findtext('UniqueName') if pub is not None else None
        prefix = None
        if pub is not None:
            cp = pub.find('CustomizationPrefixes')
            if cp is not None:
                prefix = cp.findtext('CustomizationPrefix')
        roots = manifest.find('RootComponents')
        root_count = len(list(roots)) if roots is not None else 0
        print("UniqueName:", uname)
        print("Version:", version)
        print("Managed:", managed)
        print("Publisher UniqueName:", pub_unique)
        print("Prefix:", prefix)
        print("RootComponents count:", root_count)

if __name__ == '__main__':
    main()
