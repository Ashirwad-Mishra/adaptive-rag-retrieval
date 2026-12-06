"""Create isolated experiment output directories and provenance records."""

import json
import os
import platform
import subprocess
import sys
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import file_digest, sha256
from importlib import metadata
from pathlib import Path
from typing import Iterator
from uuid import uuid4

from app.adaptive.features import FEATURE_SCHEMA_VERSION
from app.research_config import experiment_parameters

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RUNS_DIR = PROJECT_ROOT / "data" / "runs"
OUTPUT_NAMES = {
    "manifest": "manifest.json",
    "results": "adaptive_results.json",
    "features": "feature_dataset.json",
}


def file_hash(path: Path) -> str:
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def file_inventory(directory: Path, paths: list[Path]) -> dict[str, str]:
    return {
        path.relative_to(directory).as_posix(): file_hash(path)
        for path in sorted(paths)
    }


def git_state(project_root: Path) -> dict:
    def read_git(*args: str) -> str:
        result = subprocess.run(
            ["git", "--no-optional-locks", "-c", "core.fsmonitor=false",
             "-C", str(project_root), *args],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        return result.stdout.strip()

    return {
        "commit": read_git("rev-parse", "HEAD"),
        "dirty": bool(read_git("status", "--porcelain", "--untracked-files=normal")),
    }


def installed_versions() -> dict[str, str]:
    return dict(sorted(
        (item.metadata["Name"], item.version)
        for item in metadata.distributions()
        if item.metadata.get("Name")
    ))


def hardware_info() -> dict:
    memory = None
    if sys.platform == "win32":
        import ctypes

        kilobytes = ctypes.c_ulonglong()
        if ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(
            ctypes.byref(kilobytes)
        ):
            memory = kilobytes.value * 1024
    elif hasattr(os, "sysconf"):
        try:
            memory = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
        except (OSError, ValueError):
            memory = None

    return {
        "architecture": platform.machine(),
        "processor": platform.processor() or None,
        "logical_cpus": os.cpu_count(),
        "ram_bytes": memory,
    }


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def write_json(path: Path, value: dict) -> None:
    """Write a new JSON artifact without overwriting an existing file."""
    with path.open("x", encoding="utf-8") as output:
        json.dump(value, output, indent=2, ensure_ascii=False, allow_nan=False)
        output.write("\n")


@contextmanager
def experiment_run(
    *,
    dataset: Path,
    dataset_bytes: bytes,
    corpus: dict,
    runs_dir: Path = DEFAULT_RUNS_DIR,
    project_root: Path = PROJECT_ROOT,
    configuration_overrides: dict | None = None,
    output_names: dict | None = None,
) -> Iterator[Path]:
    """Reserve a unique run directory and record the final run status."""
    now = datetime.now(timezone.utc)
    run_id = f"{now:%Y%m%dT%H%M%S%fZ}-{uuid4().hex}"
    manifest = {
        "run_id": run_id,
        "started_at": now.isoformat(),
        "status": "running",
        "git": git_state(project_root),
        "python": platform.python_version(),
        "operating_system": platform.platform(),
        "dependencies": installed_versions(),
        "hardware": hardware_info(),
        "dataset": {
            "path": str(dataset.resolve()),
            "sha256": sha256(dataset_bytes).hexdigest(),
        },
        "corpus": corpus,
        "configuration": experiment_parameters() | (configuration_overrides or {}),
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "output_paths": output_names or OUTPUT_NAMES,
    }

    run_dir = runs_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    manifest_path = run_dir / OUTPUT_NAMES["manifest"]
    write_json(manifest_path, manifest)
    try:
        yield run_dir
    except BaseException as error:
        manifest["status"] = "interrupted" if isinstance(
            error, KeyboardInterrupt
        ) else "failed"
        # Exception messages can contain configuration or credentials.
        manifest["error_type"] = type(error).__name__
        raise
    else:
        manifest["status"] = "completed"
    finally:
        manifest["finished_at"] = utc_timestamp()
        update = run_dir / "manifest-update.tmp"
        write_json(update, manifest)
        update.replace(manifest_path)
