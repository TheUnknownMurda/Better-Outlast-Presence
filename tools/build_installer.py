"""Builds dist/Better-Outlast-Presence-Setup.exe: the program and Python's official embeddable package, packed by
Inno Setup, so that anyone can install it without installing Python.

    python tools/build_installer.py          the installer for a release (dist/)
    python tools/build_installer.py --test   one that keeps to the folder it is given (dist/test/)

1. Python's embeddable package (python.org), checked against the SHA-256 python.org publishes for it. It is kept in
   build/python-embed/, so it is downloaded once.
2. build/stage/: that Python, the program, its icon and its notices, started once to see that it works.
3. ISCC (Inno Setup 6) on installer/setup.iss.
"""

import hashlib
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config       # noqa: E402

PY_VERSION = "3.13.14"
PY_ZIP = "python-%s-embed-amd64.zip" % PY_VERSION
PY_URL = "https://www.python.org/ftp/python/%s/%s" % (PY_VERSION, PY_ZIP)
# "Windows embeddable package (64-bit)" on https://www.python.org/downloads/release/python-31314/
PY_SHA256 = "90b4e5b9898b72d744650524bff92377c367f44bd5fbd09e3148656c080ad907"
PTH = "python313._pth"
LIBRARY = "python313.zip"

BUILD = ROOT / "build"
STAGE = BUILD / "stage"
SETUP = "Better-Outlast-Presence-Setup.exe"
NOTICES = ("README.md", "LICENSE", "THIRD_PARTY.md")


def iscc():
    """Inno Setup's compiler."""
    folders = [Path(os.environ.get("LOCALAPPDATA", "")) / "Programs",
               Path(os.environ.get("ProgramFiles(x86)", "")), Path(os.environ.get("ProgramFiles", ""))]
    for folder in folders:
        if (folder / "Inno Setup 6" / "ISCC.exe").exists():
            return str(folder / "Inno Setup 6" / "ISCC.exe")
    return shutil.which("ISCC") or sys.exit("ISCC.exe not found: install Inno Setup 6 from "
                                            "https://jrsoftware.org/isdl.php")


def python_package():
    """The embeddable package, downloaded if need be and checked every time."""
    folder = BUILD / "python-embed"
    folder.mkdir(parents=True, exist_ok=True)
    archive = folder / PY_ZIP
    if not archive.exists():
        print("Downloading", PY_URL)
        with urllib.request.urlopen(PY_URL, timeout=120) as response:
            archive.write_bytes(response.read())
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    if digest != PY_SHA256:
        archive.unlink()
        sys.exit("%s has an unexpected SHA-256 and was deleted: %s" % (PY_ZIP, digest))
    print("%s: SHA-256 checked" % PY_ZIP)
    return archive


def program_files():
    """What runs on the user's computer: everything here but the tests."""
    return sorted(path for path in ROOT.glob("*.py") if not path.name.startswith(("test_", "fake_")))


def stage(archive):
    if STAGE.exists():
        shutil.rmtree(STAGE)
    python = STAGE / "python"
    with zipfile.ZipFile(archive) as package:
        package.extractall(python)
    # Ransomware shields watch over .zip and .txt files, and could question the
    # update or the uninstaller that deletes these two.
    library = (python / LIBRARY).rename(python / LIBRARY.replace(".zip", ".pyz"))
    (python / "LICENSE.txt").rename(python / "LICENSE")
    # This Python only looks where that file says: the library under its new
    # name, and the folder of the program.
    pth = python / PTH
    lines = pth.read_text(encoding="utf-8").splitlines()
    lines[lines.index(LIBRARY)] = library.name
    lines.insert(lines.index(".") + 1, "..")
    pth.write_text("\n".join(lines) + "\n", encoding="utf-8")
    installer = ROOT / "installer"
    for path in [*program_files(), *(ROOT / name for name in NOTICES), installer / "icon.ico",
                 installer / "uninstall.bat", installer / "uninstall.py"]:
        shutil.copy2(path, STAGE)
    # -B: it must leave no __pycache__ behind to be packed.
    started = subprocess.run([str(python / "python.exe"), "-B", str(STAGE / "main.py"), "--check"],
                             stdin=subprocess.DEVNULL, capture_output=True)
    if started.returncode:
        sys.exit("The staged program does not start:\n" + started.stdout.decode("utf-8", "replace")
                 + started.stderr.decode("utf-8", "replace"))
    guarded = [path.name for path in STAGE.rglob("*") if path.suffix in (".zip", ".txt")]
    if guarded:
        sys.exit("Files ransomware shields watch over: " + ", ".join(guarded))
    print("%d program files in %s, it starts" % (len(program_files()), STAGE.relative_to(ROOT)))


def main():
    sys.stdout.reconfigure(line_buffering=True)     # in order with what ISCC says
    test = "--test" in sys.argv
    stage(python_package())
    output = ROOT / "dist" / "test" if test else ROOT / "dist"
    size = sum(path.stat().st_size for path in STAGE.rglob("*") if path.is_file())
    command = [iscc(), "/Qp", "/DAppVersion=" + config.VERSION, "/DStage=%s" % STAGE,
               "/DSizeKB=%d" % (size // 1024), "/DOutputFolder=%s" % output]
    if test:
        command.append("/DTestBuild=1")
    done = subprocess.run([*command, str(ROOT / "installer" / "setup.iss")])
    if done.returncode:
        return done.returncode
    setup = output / SETUP
    print("%s: %.1f MB, SHA-256 %s" % (setup.relative_to(ROOT), setup.stat().st_size / 1e6,
                                       hashlib.sha256(setup.read_bytes()).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
