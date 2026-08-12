from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lottery_tracker import __version__

PLUGIN_NAME = "china-lottery-tracker"
FIXED_TIMESTAMP = (2026, 1, 1, 0, 0, 0)

TOP_LEVEL_FILES = (
    ".gitignore",
    "SKILL.md",
    "README.md",
    "LICENSE.txt",
    "CHANGELOG.md",
    "SECURITY.md",
    "config.example.json",
    "pyproject.toml",
)
INCLUDED_DIRS = (
    ".agents",
    ".codex-plugin",
    "agents",
    "backups",
    "data",
    "docs",
    "examples",
    "lottery_tracker",
    "reports",
    "scripts",
    "skills",
    "tests",
    "uploads",
)
EXCLUDED_NAMES = {
    ".git",
    ".pytest_cache",
    "__pycache__",
    "build",
    "dist",
}
EXCLUDED_SUFFIXES = {
    ".pyc",
    ".pyo",
    ".sqlite3",
    ".sqlite3-shm",
    ".sqlite3-wal",
}


def iter_release_files() -> list[Path]:
    files: list[Path] = []

    for name in TOP_LEVEL_FILES:
        path = ROOT / name
        if not path.is_file():
            raise FileNotFoundError(f"required release file is missing: {path}")
        files.append(path)

    for dirname in INCLUDED_DIRS:
        directory = ROOT / dirname
        if not directory.is_dir():
            raise FileNotFoundError(f"required release directory is missing: {directory}")
        for path in directory.rglob("*"):
            relative_parts = path.relative_to(ROOT).parts
            if any(part in EXCLUDED_NAMES for part in relative_parts):
                continue
            if path.is_symlink():
                raise RuntimeError(f"release source must not contain symlinks: {path}")
            if not path.is_file():
                continue
            if path.name.endswith("~") or any(
                path.name.endswith(suffix) for suffix in EXCLUDED_SUFFIXES
            ):
                continue
            files.append(path)

    return sorted(set(files), key=lambda item: item.relative_to(ROOT).as_posix())


def build_release(output_dir: str | Path = ROOT / "dist") -> tuple[Path, Path]:
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    if destination.is_symlink():
        raise RuntimeError(f"release output must not be a symlink: {destination}")

    archive = destination / f"{PLUGIN_NAME}-plugin-v{__version__}.zip"
    checksum = destination / f"{PLUGIN_NAME}-plugin-v{__version__}.sha256"

    with ZipFile(archive, "w", compression=ZIP_DEFLATED, compresslevel=9) as bundle:
        for source in iter_release_files():
            relative = source.relative_to(ROOT).as_posix()
            info = ZipInfo(f"{PLUGIN_NAME}/{relative}", date_time=FIXED_TIMESTAMP)
            info.compress_type = ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, source.read_bytes())

    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    checksum.write_text(
        f"{digest}  {archive.name}\n",
        encoding="utf-8",
        newline="\n",
    )
    return archive, checksum


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build a reproducible Codex plugin release archive."
    )
    parser.add_argument("--output-dir", default=str(ROOT / "dist"))
    args = parser.parse_args()
    archive, checksum = build_release(args.output_dir)
    print(archive)
    print(checksum)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
