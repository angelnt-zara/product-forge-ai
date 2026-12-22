#!/usr/bin/env python3
"""Run one local command and save privacy-safe timing metadata separately."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Sequence
from zoneinfo import ZoneInfo

MADRID = ZoneInfo("Europe/Madrid")
SPAN_KINDS = {"local_script", "dry_run"}


def _now() -> str:
    """Return a wall-clock timestamp in the report timezone."""
    return datetime.now(MADRID).isoformat(timespec="milliseconds")


def _as_bytes(value: bytes | str | None) -> bytes:
    if isinstance(value, bytes):
        return value
    if isinstance(value, str):
        return value.encode("utf-8", errors="replace")
    return b""


def run_timed_command(
    command: Sequence[str],
    *,
    output_dir: Path,
    kind: str = "local_script",
    cwd: Path | None = None,
    timeout_seconds: float | None = None,
) -> dict[str, int | str | bool]:
    """Time a child command with wall and monotonic clocks.

    The command and its output are deliberately excluded from timing metadata.
    Stdout/stderr are saved in the temporary output directory for filtered
    inspection by the caller.
    """
    if kind not in SPAN_KINDS:
        raise ValueError(f"Tipo de span no permitido: {kind}")
    if not command:
        raise ValueError("Indica un comando después de --")
    if timeout_seconds is not None and timeout_seconds <= 0:
        raise ValueError("timeout_seconds debe ser positivo")

    output_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(output_dir, 0o700)
    started_at = _now()
    started_ns = time.perf_counter_ns()
    timed_out = False
    try:
        result = subprocess.run(
            list(command),
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout_seconds,
            check=False,
        )
        stdout = result.stdout
        stderr = result.stderr
        returncode = result.returncode
    except subprocess.TimeoutExpired as error:
        stdout = _as_bytes(error.stdout)
        stderr = _as_bytes(error.stderr)
        returncode = 124
        timed_out = True
    except OSError as error:
        stdout = b""
        stderr = str(error).encode("utf-8", errors="replace")
        returncode = 127

    finished_at = _now()
    duration_ms = round((time.perf_counter_ns() - started_ns) / 1_000_000)
    stdout_path = output_dir / "stdout.bin"
    stderr_path = output_dir / "stderr.bin"
    stdout_path.write_bytes(stdout)
    stderr_path.write_bytes(stderr)
    os.chmod(stdout_path, 0o600)
    os.chmod(stderr_path, 0o600)

    metadata: dict[str, int | str | bool] = {
        "schema_version": 1,
        "kind": kind,
        "started_at": started_at,
        "finished_at": finished_at,
        "duration_ms": duration_ms,
        "returncode": returncode,
        "timed_out": timed_out,
        "stdout_bytes": len(stdout),
        "stderr_bytes": len(stderr),
    }
    timing_path = output_dir / "timing.json"
    timing_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    os.chmod(timing_path, 0o600)
    return metadata


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--kind", choices=sorted(SPAN_KINDS), default="local_script")
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    parser.add_argument("--timeout-seconds", type=float)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    command = args.command[1:] if args.command[:1] == ["--"] else args.command

    try:
        metadata = run_timed_command(
            command,
            output_dir=args.out_dir,
            kind=args.kind,
            cwd=args.cwd,
            timeout_seconds=args.timeout_seconds,
        )
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(metadata, ensure_ascii=False))
    return int(metadata["returncode"])


if __name__ == "__main__":
    raise SystemExit(main())
