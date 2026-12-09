#!/usr/bin/env python3
"""Bootstrap the voice-conversations virtual environment.

Run this once after cloning or moving the skill to a new workspace.
It creates a .venv inside the skill directory and installs all dependencies.

Requires: uv (https://docs.astral.sh/uv/)

Examples:
    python bootstrap.py                    # auto-detect Python >= 3.10
    python bootstrap.py --python 3.13      # pin a specific Python version
    python bootstrap.py --check            # just verify the venv works
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent      # voice-conversations/
VENV_DIR = SKILL_DIR / ".venv"
SCRIPTS = SKILL_DIR / "scripts"

# Packages the skill needs.
DEPS = [
    "edge-tts",
    "faster-whisper",
    "av",
    "numpy",
    "sounddevice",
    "supertonic",
]

# The Python inside the venv, per platform.
if sys.platform == "win32":
    VENV_PYTHON = VENV_DIR / "Scripts" / "python.exe"
else:
    VENV_PYTHON = VENV_DIR / "bin" / "python"


def run(cmd: list[str], check: bool = True, **kwargs) -> subprocess.CompletedProcess:
    print(f"  $ {' '.join(cmd)}")
    return subprocess.run(cmd, check=check, **kwargs)


def check_uv() -> str:
    """Return the uv executable path, or fail with a clear message."""
    for name in ("uv", "uv.exe"):
        try:
            proc = subprocess.run([name, "--version"], capture_output=True, text=True)
            if proc.returncode == 0:
                return name
        except FileNotFoundError:
            continue
    print("ERROR: 'uv' is not installed. Install it from https://docs.astral.sh/uv/")
    raise SystemExit(1)


def create_venv(uv: str, python: str | None) -> None:
    cmd = [uv, "venv", str(VENV_DIR)]
    if python:
        cmd += ["--python", python]
    run(cmd)


def install_deps(uv: str) -> None:
    run([uv, "pip", "install", "--python", str(VENV_PYTHON)] + DEPS)


def verify() -> bool:
    """Quick smoke test: import the core deps inside the venv."""
    if not VENV_PYTHON.exists():
        print(f"ERROR: venv python not found at {VENV_PYTHON}")
        return False

    code = (
        "import edge_tts; import faster_whisper; import av; import numpy; "
        "import sounddevice; print('all imports ok')"
    )
    proc = subprocess.run(
        [str(VENV_PYTHON), "-c", code],
        capture_output=True, text=True,
    )
    if proc.returncode == 0:
        print(f"  {proc.stdout.strip()}")
        return True
    else:
        print(f"  import failed: {proc.stderr.strip()}")
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Bootstrap the voice-conversations venv.")
    parser.add_argument("--python", help="Python version for uv venv, e.g. 3.13")
    parser.add_argument("--check", action="store_true", help="Only verify the existing venv.")
    args = parser.parse_args()

    print(f"voice-conversations bootstrap")
    print(f"  skill dir: {SKILL_DIR}")
    print(f"  venv dir:  {VENV_DIR}")
    print()

    if args.check:
        ok = verify()
        print("PASS" if ok else "FAIL")
        return 0 if ok else 1

    uv = check_uv()

    if VENV_DIR.exists():
        print(f"  venv already exists at {VENV_DIR}")
        print(f"  re-installing dependencies...")
    else:
        print("Creating virtual environment...")
        create_venv(uv, args.python)

    print("Installing dependencies...")
    install_deps(uv)
    print()

    print("Verifying...")
    ok = verify()
    print()
    print("PASS — ready to use" if ok else "FAIL — check the errors above")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
