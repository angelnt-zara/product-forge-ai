#!/usr/bin/env python3
"""Validate and append privacy-safe metrics for one manual Product Forge daily run."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

SCHEMA_VERSION = 1
MADRID = ZoneInfo("Europe/Madrid")
STEP_NAMES = (
    "incidents_teams",
    "incidents_jira",
    "incident_prs_github",
    "incident_closure_chat",
    "sprint_jira",
    "sprint_prs_github",
    "sprint_teams_roots",
    "sprint_teams_replies",
    "classification",
    "composition_validation",
    "teams_dry_run",
    "teams_publication",
)
OUTCOMES = {"success", "partial", "failed", "skipped"}
DURATION_QUALITIES = {"measured", "estimated", "unavailable"}
PUBLICATION_OUTCOMES = {"not_requested", "preview", "published", "blocked"}
COUNTER_FIELDS = (
    "calls",
    "pages",
    "candidates",
    "selected",
    "retries",
    "errors",
    "uncertainties",
    "manual_corrections",
)
TOP_LEVEL_FIELDS = {
    "schema_version",
    "started_at",
    "finished_at",
    "steps",
    "publication",
    "run_id",
}
STEP_FIELDS = {
    "name",
    "outcome",
    "duration_ms",
    "duration_quality",
    *COUNTER_FIELDS,
}
RUN_ID_PATTERN = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)


class MetricsError(ValueError):
    """Raised when a metrics record does not match the privacy-safe schema."""


def _is_non_negative_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _parse_timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str):
        raise MetricsError(f"{field} debe ser un timestamp ISO-8601 con zona horaria")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise MetricsError(
            f"{field} debe ser un timestamp ISO-8601 con zona horaria"
        ) from error
    if parsed.utcoffset() is None:
        raise MetricsError(f"{field} debe incluir zona horaria")
    return parsed


def validate_record(payload: Any) -> dict[str, Any]:
    """Validate allowed fields and return a normalized record with a run ID."""
    if not isinstance(payload, dict):
        raise MetricsError("El registro debe ser un objeto JSON")
    unknown_fields = set(payload) - TOP_LEVEL_FIELDS
    if unknown_fields:
        raise MetricsError("El registro contiene campos no permitidos")

    required_fields = TOP_LEVEL_FIELDS - {"run_id"}
    missing_fields = required_fields - set(payload)
    if missing_fields:
        raise MetricsError("Faltan campos requeridos en el registro")
    if (
        type(payload["schema_version"]) is not int
        or payload["schema_version"] != SCHEMA_VERSION
    ):
        raise MetricsError("Versión de esquema no soportada")

    started_at = _parse_timestamp(payload["started_at"], "started_at")
    finished_at = _parse_timestamp(payload["finished_at"], "finished_at")
    total_duration_ms = int(
        (
            finished_at.astimezone(timezone.utc)
            - started_at.astimezone(timezone.utc)
        ).total_seconds()
        * 1000
    )
    if total_duration_ms < 0:
        raise MetricsError("finished_at no puede ser anterior a started_at")

    run_id = payload.get("run_id") or str(uuid.uuid4())
    if not isinstance(run_id, str) or not RUN_ID_PATTERN.fullmatch(run_id):
        raise MetricsError("run_id debe ser un UUID para evitar guardar texto libre")

    if (
        not isinstance(payload["publication"], str)
        or payload["publication"] not in PUBLICATION_OUTCOMES
    ):
        raise MetricsError("publication no tiene un valor permitido")

    steps = payload["steps"]
    if not isinstance(steps, list) or len(steps) != len(STEP_NAMES):
        raise MetricsError("steps debe contener exactamente las etapas definidas")

    steps_by_name: dict[str, dict[str, Any]] = {}
    for step in steps:
        if not isinstance(step, dict):
            raise MetricsError("Cada etapa debe ser un objeto JSON")
        if set(step) != STEP_FIELDS:
            raise MetricsError("Una etapa contiene campos no permitidos o incompletos")
        name = step["name"]
        if name not in STEP_NAMES or name in steps_by_name:
            raise MetricsError("Nombre de etapa desconocido o duplicado")
        if not isinstance(step["outcome"], str) or step["outcome"] not in OUTCOMES:
            raise MetricsError("outcome de etapa no tiene un valor permitido")
        if (
            not isinstance(step["duration_quality"], str)
            or step["duration_quality"] not in DURATION_QUALITIES
        ):
            raise MetricsError("duration_quality no tiene un valor permitido")

        duration_ms = step["duration_ms"]
        if step["duration_quality"] == "unavailable":
            if duration_ms is not None:
                raise MetricsError("Una duración no disponible debe ser null")
        elif not _is_non_negative_int(duration_ms):
            raise MetricsError("La duración debe ser un entero no negativo")

        for field in COUNTER_FIELDS:
            if not _is_non_negative_int(step[field]):
                raise MetricsError(f"{field} debe ser un entero no negativo")
        steps_by_name[name] = dict(step)

    if set(steps_by_name) != set(STEP_NAMES):
        raise MetricsError("Faltan etapas en el registro")

    normalized_steps = [steps_by_name[name] for name in STEP_NAMES]
    return {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "started_at": started_at.isoformat(),
        "finished_at": finished_at.isoformat(),
        "total_duration_ms": total_duration_ms,
        "publication": payload["publication"],
        "steps": normalized_steps,
    }


def append_record(path: Path, record: dict[str, Any]) -> None:
    """Append one validated JSON line without overwriting prior runs."""
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
    with path.open("a+", encoding="utf-8") as output:
        fcntl.flock(output.fileno(), fcntl.LOCK_EX)
        os.fchmod(output.fileno(), 0o600)
        output.seek(0)
        for existing_line in output:
            if not existing_line.strip():
                continue
            try:
                existing = json.loads(existing_line)
            except json.JSONDecodeError as error:
                raise MetricsError(
                    "El JSONL existente está dañado; no se añadieron datos"
                ) from error
            if not isinstance(existing, dict):
                raise MetricsError("El JSONL existente está dañado; no se añadieron datos")
            if existing.get("run_id") == record["run_id"]:
                raise MetricsError("Ya existe una ejecución con ese run_id")

        output.seek(0, os.SEEK_END)
        output.write(line)
        output.flush()
        os.fsync(output.fileno())
        fcntl.flock(output.fileno(), fcntl.LOCK_UN)


def template_record() -> dict[str, Any]:
    """Return an editable starter record with every stage present."""
    now = datetime.now(MADRID).isoformat(timespec="seconds")
    return {
        "schema_version": SCHEMA_VERSION,
        "started_at": now,
        "finished_at": now,
        "publication": "not_requested",
        "steps": [
            {
                "name": name,
                "outcome": "skipped",
                "duration_ms": None,
                "duration_quality": "unavailable",
                **{field: 0 for field in COUNTER_FIELDS},
            }
            for name in STEP_NAMES
        ],
    }


def _summary(record: dict[str, Any]) -> str:
    durations = [
        (step["duration_ms"], step["name"])
        for step in record["steps"]
        if step["duration_ms"] is not None
    ]
    slowest = max(durations, default=(None, None))
    slowest_text = f"; etapa más larga: {slowest[1]} ({slowest[0]} ms)" if slowest[1] else ""
    return (
        f"Métricas guardadas: run {record['run_id']}, "
        f"total {record['total_duration_ms']} ms, publicación {record['publication']}"
        f"{slowest_text}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Fichero JSONL fuera del repo de skills")
    parser.add_argument(
        "--template", action="store_true", help="Imprime un registro inicial editable"
    )
    args = parser.parse_args(argv)

    if args.template:
        print(json.dumps(template_record(), ensure_ascii=False, indent=2))
        return 0
    if args.output is None:
        parser.error("--output es obligatorio salvo cuando se usa --template")

    try:
        payload = json.load(sys.stdin)
        record = validate_record(payload)
        append_record(args.output, record)
    except (json.JSONDecodeError, OSError, MetricsError) as error:
        print(f"No se pudieron guardar las métricas: {error}", file=sys.stderr)
        return 1

    print(_summary(record))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
