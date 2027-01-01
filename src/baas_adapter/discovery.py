"""Find initialized BAAS installations without launching or reading account data."""

import os
import sys
from collections.abc import Iterable
from pathlib import Path

import psutil

_REQUIRED_FILES = (
    "main.py",
    "core/Baas_thread.py",
    ".venv/Scripts/python.exe",
    "config/static.json",
)


def collect_installations(targets: Iterable[str]) -> tuple[Path, ...]:
    found: dict[str, Path] = {}
    for value in targets:
        target = Path(value.strip().strip('"'))
        if (
            not target.is_absolute()
            or target.drive.startswith("\\\\")
            or target.name.casefold() != "baas-tauri.exe"
        ):
            continue
        try:
            target = target.resolve(strict=True)
            if (
                target.drive.startswith("\\\\")
                or target.name.casefold() != "baas-tauri.exe"
                or not target.is_file()
                or not all((target.parent / name).is_file() for name in _REQUIRED_FILES)
            ):
                continue
        except (OSError, ValueError):
            continue
        found.setdefault(os.path.normcase(str(target)), target)
    return tuple(found.values())


def _running_targets() -> list[str]:
    targets = []
    for process in psutil.process_iter(["name"], ad_value=None):
        if (process.info["name"] or "").casefold() != "baas-tauri.exe":
            continue
        try:
            targets.append(process.exe())
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return targets


def discover_installations() -> tuple[Path, ...]:
    if sys.platform != "win32":
        return ()
    return collect_installations(_running_targets())
