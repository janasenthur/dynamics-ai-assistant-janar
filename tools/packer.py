from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
import platform


def _find_on_path(names: list[str]) -> str | None:
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    return None


def _candidate_pac_paths() -> list[str]:
    paths: list[str] = []
    if platform.system().lower() == "windows":
        user = os.environ.get("USERPROFILE") or os.path.expanduser("~")
        local = os.environ.get("LOCALAPPDATA")
        # Dotnet global tool default
        paths.append(os.path.join(user, ".dotnet", "tools", "pac.exe"))
        # WindowsApps location sometimes holds a shim
        paths.append(os.path.join(user, "AppData", "Local", "Microsoft", "WindowsApps", "pac.exe"))
    # VS Code Power Platform Tools embedded pac
    paths.append(os.path.join(user, "AppData", "Roaming", "Code", "User", "globalStorage", "microsoft-isvexptools.powerplatform-vscode", "pac", "tools", "pac.exe"))
    # Power Platform CLI install dir (if any)
    paths.append(os.path.join("C:\\Program Files\\Microsoft Power Platform\\cli", "pac.exe"))
    paths.append(os.path.join("C:\\Program Files (x86)\\Microsoft Power Platform\\cli", "pac.exe"))
    return paths


def pack_with_pac(src_dir: str, out_zip: str, managed: bool = False) -> bool:
    pac = _find_on_path(["pac.exe", "pac"]) or next((p for p in _candidate_pac_paths() if os.path.isfile(p)), None)
    # First try with explicit path if we found one
    if pac:
        args = [pac, "solution", "pack", "--zipfile", out_zip, "--folder", src_dir, "--packagetype", "Managed" if managed else "Unmanaged"]
        try:
            subprocess.run(args, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            return True
        except Exception:
            pass
    # Try via shell to leverage user PATH resolution even if pac wasn't directly found
    try:
        cmd = " ".join([
            "pac",
            "solution",
            "pack",
            "--zipfile", f'"{out_zip}"',
            "--folder", f'"{src_dir}"',
            "--packagetype", ("Managed" if managed else "Unmanaged"),
        ])
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, shell=True)
        return True
    except Exception:
        return False


def pack_with_solutionpackager(src_dir: str, out_zip: str, managed: bool = False) -> bool:
    # Common install locations
    candidates = [
        "SolutionPackager.exe",
        os.path.join("C:\\Program Files\\Microsoft Power Platform\\tools", "SolutionPackager.exe"),
        os.path.join("C:\\Program Files (x86)\\Microsoft SDKs\\DynamicsCRM\\Tools", "SolutionPackager.exe"),
    ]
    exe = None
    for c in candidates:
        if os.path.isfile(c) or shutil.which(c):
            exe = shutil.which(c) or c
            break
    if not exe:
        return False
    args = [exe, "/action:Pack", f"/zipfile:{out_zip}", f"/folder:{src_dir}", f"/packagetype:{'Managed' if managed else 'Unmanaged'}"]
    try:
        subprocess.run(args, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return True
    except Exception:
        return False


def pack_unpacked_to_zip(src_dir: str, out_zip: str, managed: bool = False) -> None:
    Path(out_zip).parent.mkdir(parents=True, exist_ok=True)
    if pack_with_pac(src_dir, out_zip, managed=managed):
        return
    if pack_with_solutionpackager(src_dir, out_zip, managed=managed):
        return
    raise RuntimeError("No packer available. Install Power Platform CLI (pac) or provide SolutionPackager.exe on PATH.")
