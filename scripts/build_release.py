"""Build a distributable executable for the current platform."""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT / "dist"
BUILD_DIR = ROOT / "build"
RELEASE_DIR = ROOT / "release"
SPEC_FILE = ROOT / "msgbus.spec"
PROJECT_NAME = "msgbus"


def read_version() -> str:
    """Read the package version from pyproject.toml."""
    version = "0.0.0"
    pyproject = ROOT / "pyproject.toml"
    for line in pyproject.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("version = "):
            version = stripped.split("=", 1)[1].strip().strip('"')
            break
    return version


def detect_platform_tag() -> str:
    """Return a normalized platform tag such as macos-arm64."""
    system = platform.system().lower()
    machine = platform.machine().lower()

    system_aliases = {
        "darwin": "macos",
        "windows": "windows",
        "linux": "linux",
    }
    machine_aliases = {
        "amd64": "x86_64",
        "x64": "x86_64",
        "arm64": "arm64",
        "aarch64": "arm64",
    }

    system = system_aliases.get(system, system)
    machine = machine_aliases.get(machine, machine)
    return f"{system}-{machine}"


def executable_path() -> Path:
    """Return the expected executable path."""
    suffix = ".exe" if os.name == "nt" else ""
    return DIST_DIR / f"{PROJECT_NAME}{suffix}"


def clean() -> None:
    """Remove previous build artifacts."""
    for path in (DIST_DIR, BUILD_DIR):
        if path.exists():
            shutil.rmtree(path)

    _clean_release_dir()


def _clean_release_dir() -> None:
    """Remove generated release archives."""
    if not RELEASE_DIR.exists():
        return
    for child in RELEASE_DIR.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()


def run_pyinstaller() -> None:
    """Build the executable via PyInstaller."""
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
    ]

    cmd.append(str(SPEC_FILE))
    subprocess.run(cmd, cwd=ROOT, check=True)


def package_release(version: str) -> Path:
    """Archive the built executable into release/."""
    executable = executable_path()
    if not executable.exists():
        raise FileNotFoundError(f"Expected executable not found: {executable}")

    platform_tag = detect_platform_tag()
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)

    if os.name == "nt":
        archive_path = RELEASE_DIR / f"{PROJECT_NAME}-{version}-{platform_tag}.zip"
        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.write(executable, executable.name)
    else:
        archive_path = RELEASE_DIR / f"{PROJECT_NAME}-{version}-{platform_tag}.tar.gz"
        with tarfile.open(archive_path, "w:gz") as archive:
            archive.add(executable, arcname=executable.name)

    return archive_path


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(description="Build msgbus executable for the current platform.")
    parser.add_argument(
        "--no-archive",
        action="store_true",
        help="Only build the executable into dist/ and skip creating a release archive.",
    )
    parser.add_argument(
        "--no-clean",
        action="store_true",
        help="Do not remove existing build/, dist/, and release/ directories before building.",
    )
    return parser.parse_args()


def main() -> int:
    """Build and optionally archive the current release."""
    args = parse_args()
    version = read_version()

    print(f"Building {PROJECT_NAME} {version} for {detect_platform_tag()} using {sys.executable}")

    if not args.no_clean:
        clean()

    run_pyinstaller()

    built_executable = executable_path()
    print(f"Executable created: {built_executable}")

    if args.no_archive:
        return 0

    archive = package_release(version)
    print(f"Release archive created: {archive}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
