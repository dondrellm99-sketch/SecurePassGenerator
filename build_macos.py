"""Build dist/PasswordGenerator.app: run `python3 build_macos.py` on a Mac.

PyInstaller's launcher can declare an older macOS SDK than the Python and Tk it
loads (26.2 against 27.2 with PyInstaller 6.22.3 and Homebrew Python 3.15), and
the packaged window then opens blank. PyInstaller only corrects the opposite
case, so after the build this raises the launcher's SDK version to Python's and
signs the app again.

Replaces any earlier build in dist/. PyInstaller is needed only to build.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAME = "PasswordGenerator"
APP = ROOT / "dist" / f"{NAME}.app"


def dotted(version: tuple[int, ...]) -> str:
    return ".".join(str(part) for part in version[:2])


def main() -> None:
    if sys.platform != "darwin":
        sys.exit("build_macos.py builds on macOS only. See the README for other systems.")
    try:
        from PyInstaller.depend import bindepend
        from PyInstaller.utils import osx
    except ImportError:
        sys.exit("PyInstaller is needed to build: python3 -m pip install pyinstaller")

    subprocess.run(
        [
            sys.executable, "-m", "PyInstaller", "--noconfirm", "--windowed",
            "--name", NAME,
            "--add-data", "wordlists/eff_large_wordlist.txt:wordlists",
            "app.py",
        ],
        cwd=ROOT,
        check=True,
    )

    launcher = str(APP / "Contents" / "MacOS" / NAME)
    wanted = osx.get_macos_sdk_version(bindepend.get_python_library_path())
    found = osx.get_macos_sdk_version(launcher)
    if found < wanted:
        osx.set_macos_sdk_version(launcher, *wanted)
        # Changing the header breaks the signature, so sign again (ad hoc).
        subprocess.run(["codesign", "--force", "--sign", "-", str(APP)], check=True)
        print(f"Raised the macOS SDK version from {dotted(found)} to {dotted(wanted)}.")
    subprocess.run(["codesign", "--verify", "--deep", "--strict", str(APP)], check=True)
    print(f"Built {APP}")


if __name__ == "__main__":
    main()
