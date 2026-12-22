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

SCHEMA_VERSION = 4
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
    "incident_correlation",
    "sprint_correlation",
    "classification",
    "composition_validation",
    "teams_dry_run",
    "teams_publication",
    "metrics_preparation",
)
OUTCOMES = {"success", "partial", "failed", "skipped"}
DURATION_QUALITIES = {"measured", "estimated", "unavailable"}
PUBLICATION_OUTCOMES = {"not_requested", "preview", "published", "blocked"}
SPAN_KINDS = {"mcp_batch", "local_script", "dry_run", "agent_phase_wall"}
SPAN_FIELDS = {"kind", "started_at", "finished_at", "duration_ms"}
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
COMPACT_STEP_FIELDS = {"outcome", "spans", "counters"}
STEP_FIELDS = {
    "name",
    "outcome",
    "duration_ms",
    "duration_quality",
    "spans",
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


def _timestamp_ms(value: datetime) -> int:
    """Convert an aware timestamp to epoch milliseconds."""
    return round(value.astimezone(timezone.utc).timestamp() * 1000)


def _format_epoch_ms(value: int) -> str:
    """Format epoch milliseconds in the report's local timezone."""
    return datetime.fromtimestamp(value / 1000, tz=MADRID).isoformat(
        timespec="milliseconds"
    )


def _measurement_summary(
    intervals: list[tuple[int, int, str, str]], started_at: datetime, finished_at: datetime
) -> dict[str, Any]:
    """Compute measured wall-time union and gaps without attributing their cause.

    Parallel spans overlap by design. Their union, rather than their sum, is the
    observed wall time; uninstrumented intervals remain explicitly unattributed.
    """
    run_start = _timestamp_ms(started_at)
    run_end = _timestamp_ms(finished_at)
    clipped = sorted(
        (max(run_start, start), min(run_end, end), step_name, kind)
        for start, end, step_name, kind in intervals
        if end > run_start and start < run_end
    )

    def union_duration(selected: list[tuple[int, int, str, str]]) -> int:
        total = 0
        cursor = -1
        current_end = -1
        for start, end, _, _ in selected:
            if end <= start:
                continue
            if start > current_end:
                if current_end >= 0:
                    total += current_end - cursor
                cursor, current_end = start, end
            else:
                current_end = max(current_end, end)
        if current_end >= 0:
            total += current_end - cursor
        return total

    merged: list[dict[str, Any]] = []
    for start, end, step_name, _ in clipped:
        if end <= start:
            continue
        if not merged or start > merged[-1]["end"]:
            merged.append(
                {
                    "start": start,
                    "end": end,
                    "start_steps": {step_name},
                    "end_steps": {step_name},
                }
            )
        else:
            current = merged[-1]
            if start == current["start"]:
                current["start_steps"].add(step_name)
            if end > current["end"]:
                current["end"] = end
                current["end_steps"] = {step_name}
            elif end == current["end"]:
                current["end_steps"].add(step_name)

    gaps: list[dict[str, Any]] = []
    cursor = run_start
    instrumented_wall_ms = 0
    previous_steps: set[str] = set()
    for interval in merged:
        start = interval["start"]
        end = interval["end"]
        instrumented_wall_ms += end - start
        if start > cursor:
            gaps.append(
                {
                    "started_at": _format_epoch_ms(cursor),
                    "finished_at": _format_epoch_ms(start),
                    "duration_ms": start - cursor,
                    "previous_steps": sorted(previous_steps),
                    "next_steps": sorted(interval["start_steps"]),
                }
            )
        cursor = max(cursor, end)
        previous_steps = interval["end_steps"]
    if cursor < run_end:
        gaps.append(
            {
                "started_at": _format_epoch_ms(cursor),
                "finished_at": _format_epoch_ms(run_end),
                "duration_ms": run_end - cursor,
                "previous_steps": sorted(previous_steps),
                "next_steps": [],
            }
        )

    wall_duration_ms = max(0, run_end - run_start)
    unattributed_wall_ms = max(0, wall_duration_ms - instrumented_wall_ms)
    mcp_wall_ms = union_duration([item for item in clipped if item[3] == "mcp_batch"])
    local_script_wall_ms = union_duration(
        [item for item in clipped if item[3] == "local_script"]
    )
    dry_run_wall_ms = union_duration([item for item in clipped if item[3] == "dry_run"])
    agent_phase_wall_ms = union_duration(
        [item for item in clipped if item[3] == "agent_phase_wall"]
    )
    tool_wall_ms = union_duration(
        [item for item in clipped if item[3] in {"mcp_batch", "local_script", "dry_run"}]
    )
    instrumentation_overlap_ms = max(
        0, tool_wall_ms + agent_phase_wall_ms - instrumented_wall_ms
    )
    coverage_pct = (
        round(instrumented_wall_ms * 100 / wall_duration_ms, 1)
        if wall_duration_ms
        else 0.0
    )
    return {
        "total_duration_ms": wall_duration_ms,
        "wall_duration_ms": wall_duration_ms,
        "instrumented_wall_ms": instrumented_wall_ms,
        "tool_wall_ms": tool_wall_ms,
        "mcp_wall_ms": mcp_wall_ms,
        "local_script_wall_ms": local_script_wall_ms,
        "dry_run_wall_ms": dry_run_wall_ms,
        "agent_phase_wall_ms": agent_phase_wall_ms,
        "instrumentation_overlap_ms": instrumentation_overlap_ms,
        "unattributed_wall_ms": unattributed_wall_ms,
        "coverage_pct": coverage_pct,
        "unattributed_gaps": gaps,
    }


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
    measured_intervals: list[tuple[int, int, str, str]] = []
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

        spans = step["spans"]
        if not isinstance(spans, list):
            raise MetricsError("spans debe ser una lista")
        normalized_spans = []
        span_durations = 0
        for span in spans:
            if not isinstance(span, dict) or set(span) != SPAN_FIELDS:
                raise MetricsError("Cada span debe contener solo los campos permitidos")
            if not isinstance(span["kind"], str) or span["kind"] not in SPAN_KINDS:
                raise MetricsError("kind de span no tiene un valor permitido")
            span_start = _parse_timestamp(span["started_at"], "span.started_at")
            span_end = _parse_timestamp(span["finished_at"], "span.finished_at")
            if span_end < span_start:
                raise MetricsError("finished_at del span no puede preceder a started_at")
            if _timestamp_ms(span_start) < _timestamp_ms(started_at) or _timestamp_ms(
                span_end
            ) > _timestamp_ms(finished_at):
                raise MetricsError("El span debe quedar dentro de la ejecución")
            if not _is_non_negative_int(span["duration_ms"]):
                raise MetricsError("span.duration_ms debe ser un entero no negativo")
            wall_span_ms = _timestamp_ms(span_end) - _timestamp_ms(span_start)
            if abs(wall_span_ms - span["duration_ms"]) > 250:
                raise MetricsError("La duración del span no coincide con sus timestamps")
            span_durations += span["duration_ms"]
            measured_intervals.append(
                (_timestamp_ms(span_start), _timestamp_ms(span_end), name, span["kind"])
            )
            normalized_spans.append(dict(span))

        duration_ms = step["duration_ms"]
        if step["duration_quality"] == "unavailable":
            if duration_ms is not None:
                raise MetricsError("Una duración no disponible debe ser null")
        elif not _is_non_negative_int(duration_ms):
            raise MetricsError("La duración debe ser un entero no negativo")
        elif step["duration_quality"] == "measured":
            if not normalized_spans:
                raise MetricsError("Una duración medida necesita al menos un span")
            if duration_ms != span_durations:
                raise MetricsError("duration_ms debe coincidir con la suma de spans")

        if step["outcome"] == "skipped" and normalized_spans:
            raise MetricsError("Una etapa skipped no puede tener spans")

        for field in COUNTER_FIELDS:
            if not _is_non_negative_int(step[field]):
                raise MetricsError(f"{field} debe ser un entero no negativo")
        normalized_step = dict(step)
        normalized_step["spans"] = normalized_spans
        steps_by_name[name] = normalized_step

    if set(steps_by_name) != set(STEP_NAMES):
        raise MetricsError("Faltan etapas en el registro")

    normalized_steps = [steps_by_name[name] for name in STEP_NAMES]
    measurement = _measurement_summary(measured_intervals, started_at, finished_at)
    return {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "started_at": started_at.isoformat(),
        "finished_at": finished_at.isoformat(),
        **measurement,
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


def expand_compact_record(payload: Any) -> Any:
    """Expand a concise step map to the complete v4 record.

    Omitted stages inherit the template's ``skipped``/``unavailable`` values.
    Span durations are derived from timestamps when not supplied, so callers
    need only persist each span's kind and endpoints.
    """
    if not isinstance(payload, dict) or not isinstance(payload.get("steps"), dict):
        return payload
    unknown_fields = set(payload) - TOP_LEVEL_FIELDS
    if unknown_fields:
        raise MetricsError("El payload compacto contiene campos no permitidos")
    required_fields = TOP_LEVEL_FIELDS - {"run_id"}
    if required_fields - set(payload):
        raise MetricsError("Al payload compacto le faltan campos requeridos")

    record = template_record()
    for field in ("schema_version", "started_at", "finished_at", "publication", "run_id"):
        if field in payload:
            record[field] = payload[field]

    steps = {step["name"]: step for step in record["steps"]}
    for name, compact_step in payload["steps"].items():
        if name not in steps or not isinstance(compact_step, dict):
            raise MetricsError("El payload compacto contiene una etapa desconocida o inválida")
        unknown_step_fields = set(compact_step) - COMPACT_STEP_FIELDS
        if unknown_step_fields:
            raise MetricsError("La etapa compacta contiene campos no permitidos")

        step = steps[name]
        if "outcome" in compact_step:
            step["outcome"] = compact_step["outcome"]
        counters = compact_step.get("counters", {})
        if not isinstance(counters, dict) or set(counters) - set(COUNTER_FIELDS):
            raise MetricsError("La etapa compacta contiene contadores desconocidos")
        for field, value in counters.items():
            if not _is_non_negative_int(value):
                raise MetricsError(f"{field} debe ser un entero no negativo")
            step[field] = value

        spans = compact_step.get("spans", [])
        if not isinstance(spans, list):
            raise MetricsError("spans debe ser una lista")
        normalized_spans = []
        for span in spans:
            if not isinstance(span, dict) or set(span) - SPAN_FIELDS:
                raise MetricsError("Cada span compacto debe contener solo campos de span")
            if not {"kind", "started_at", "finished_at"}.issubset(span):
                raise MetricsError("Cada span compacto necesita tipo e inicio/fin")
            normalized = dict(span)
            if normalized.get("duration_ms") is None:
                started = _parse_timestamp(normalized["started_at"], "span.started_at")
                finished = _parse_timestamp(normalized["finished_at"], "span.finished_at")
                normalized["duration_ms"] = _timestamp_ms(finished) - _timestamp_ms(started)
            if not _is_non_negative_int(normalized["duration_ms"]):
                raise MetricsError("La duración de span compacta debe ser un entero no negativo")
            normalized_spans.append(normalized)

        if normalized_spans:
            step["spans"] = normalized_spans
            step["duration_quality"] = "measured"
            step["duration_ms"] = sum(span.get("duration_ms", 0) for span in normalized_spans)

    return record


def load_timing_span(timing_path: Path, timing_root: Path) -> tuple[dict[str, Any], int, bool]:
    """Project one local timing file without copying command or output metadata."""
    try:
        timing_path.resolve().relative_to(timing_root.resolve())
    except ValueError as error:
        raise MetricsError("timing.json debe permanecer dentro de --timing-root") from error
    try:
        metadata = json.loads(timing_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise MetricsError("No se pudo leer un timing.json local") from error
    if not isinstance(metadata, dict) or metadata.get("schema_version") != 1:
        raise MetricsError("timing.json no tiene el esquema local esperado")
    returncode = metadata.get("returncode")
    timed_out = metadata.get("timed_out")
    if type(returncode) is not int or not isinstance(timed_out, bool):
        raise MetricsError("timing.json no contiene el resultado del comando")
    kind = metadata.get("kind")
    if kind not in {"local_script", "dry_run"}:
        raise MetricsError("timing.json solo puede aportar spans de scripts o dry-run")
    span = {
        "kind": kind,
        "started_at": metadata.get("started_at"),
        "finished_at": metadata.get("finished_at"),
        "duration_ms": metadata.get("duration_ms"),
    }
    if (
        not isinstance(span["started_at"], str)
        or not isinstance(span["finished_at"], str)
        or not _is_non_negative_int(span["duration_ms"])
    ):
        raise MetricsError("timing.json no contiene timestamps y duración válidos")
    return span, returncode, timed_out


def _append_local_span(step: dict[str, Any], span: dict[str, Any]) -> None:
    spans = step.get("spans")
    if not isinstance(spans, list):
        raise MetricsError("La lista de spans de la etapa no es válida")
    spans.append(span)
    if any(
        not isinstance(item, dict) or not _is_non_negative_int(item.get("duration_ms"))
        for item in spans
    ):
        raise MetricsError("No se puede sumar una duración de span no válida")
    step["duration_quality"] = "measured"
    step["duration_ms"] = sum(item["duration_ms"] for item in spans)


def _add_local_error(step: dict[str, Any], returncode: int, timed_out: bool) -> None:
    if returncode == 0 and not timed_out:
        return
    errors = step.get("errors")
    if not _is_non_negative_int(errors):
        raise MetricsError("errors debe ser un contador entero antes de importar tiempos")
    step["errors"] = errors + 1


def merge_timing_files(
    payload: Any, timing_root: Path, shared_timing: list[str] | None = None
) -> dict[str, Any]:
    """Merge local-script timing metadata from per-step subdirectories.

    Expected layout: ``<timing_root>/<STEP_NAME>/<operation>/timing.json``.
    Only the timing span is projected from each file; command output and other
    metadata are never copied into the metrics record.
    """
    if not isinstance(payload, dict) or not isinstance(payload.get("steps"), list):
        raise MetricsError("El payload debe incluir la lista steps antes de importar tiempos")
    if not timing_root.is_dir():
        raise MetricsError("--timing-root debe ser un directorio existente")

    steps = {
        step.get("name"): step
        for step in payload["steps"]
        if isinstance(step, dict) and isinstance(step.get("name"), str)
    }
    for timing_path in sorted(timing_root.glob("*/**/timing.json")):
        relative = timing_path.relative_to(timing_root)
        step_name = relative.parts[0]
        if step_name not in STEP_NAMES or step_name not in steps:
            raise MetricsError("El directorio de tiempos debe empezar por un STEP_NAME v4")
        step = steps[step_name]
        if step.get("outcome") == "skipped":
            raise MetricsError("Una etapa skipped no puede importar tiempos locales")
        span, returncode, timed_out = load_timing_span(timing_path, timing_root)
        _append_local_span(step, span)
        _add_local_error(step, returncode, timed_out)

    for shared_spec in shared_timing or []:
        target_step, separator, relative_path = shared_spec.partition("=")
        if not separator or target_step not in STEP_NAMES or target_step not in steps:
            raise MetricsError("--share-timing debe tener el formato STEP_NAME=ruta/timing.json")
        target = steps[target_step]
        if target.get("outcome") == "skipped":
            raise MetricsError("Una etapa skipped no puede compartir un span local")
        source_path = timing_root / relative_path
        span, _, _ = load_timing_span(source_path, timing_root)
        _append_local_span(target, span)

    return payload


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
                "spans": [],
                **{field: 0 for field in COUNTER_FIELDS},
            }
            for name in STEP_NAMES
        ],
    }


def compact_template_record() -> dict[str, Any]:
    """Return a small editable input; omitted v4 steps become skipped on assembly."""
    template = template_record()
    return {
        "schema_version": template["schema_version"],
        "started_at": template["started_at"],
        "finished_at": template["finished_at"],
        "publication": template["publication"],
        "steps": {},
    }


def _summary(record: dict[str, Any]) -> str:
    durations = [
        (step["duration_ms"], step["name"])
        for step in record["steps"]
        if step["duration_ms"] is not None
    ]
    slowest = max(durations, default=(None, None))
    slowest_text = f"; etapa más larga: {slowest[1]} ({slowest[0]} ms)" if slowest[1] else ""
    largest_gap = max(
        record["unattributed_gaps"],
        key=lambda gap: gap["duration_ms"],
        default=None,
    )
    gap_text = (
        f"; mayor hueco no atribuido: {largest_gap['duration_ms']} ms "
        f"({','.join(largest_gap['previous_steps']) or 'inicio'} → "
        f"{','.join(largest_gap['next_steps']) or 'fin'})"
        if largest_gap
        else ""
    )
    agent_phases = [
        (
            step["name"],
            sum(
                span["duration_ms"]
                for span in step["spans"]
                if span["kind"] == "agent_phase_wall"
            ),
        )
        for step in record["steps"]
    ]
    measured_agent_phases = [
        f"{name} {duration} ms" for name, duration in agent_phases if duration
    ]
    agent_phase_text = (
        "; wall de fase agente (no cómputo puro): " + ", ".join(measured_agent_phases)
        if measured_agent_phases
        else ""
    )
    return (
        f"Métricas guardadas: run {record['run_id']}, "
        f"pared {record['wall_duration_ms']} ms, "
        f"instrumentado {record['instrumented_wall_ms']} ms ({record['coverage_pct']}%), "
        f"herramientas {record['tool_wall_ms']} ms: MCP {record['mcp_wall_ms']} ms, "
        f"scripts {record['local_script_wall_ms']} ms, dry-run {record['dry_run_wall_ms']} ms; "
        f"fases agente {record['agent_phase_wall_ms']} ms, "
        f"solape {record['instrumentation_overlap_ms']} ms, "
        f"no atribuido {record['unattributed_wall_ms']} ms, "
        f"publicación {record['publication']}"
        f"{slowest_text}{gap_text}{agent_phase_text}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Fichero JSONL fuera del repo de skills")
    parser.add_argument(
        "--template", action="store_true", help="Imprime o guarda un registro inicial editable"
    )
    parser.add_argument(
        "--compact-template",
        action="store_true",
        help="Imprime o guarda una plantilla mínima que el escritor expande a todos los STEP_NAMES v4",
    )
    parser.add_argument(
        "--template-output",
        type=Path,
        help="Guarda la plantilla solicitada en un fichero en vez de imprimirla",
    )
    parser.add_argument(
        "--timing-root",
        type=Path,
        help="Importa timing.json de <directorio>/<STEP_NAME>/<operación>/",
    )
    parser.add_argument(
        "--share-timing",
        action="append",
        default=[],
        metavar="STEP_NAME=RUTA",
        help="Reutiliza un timing.json local en otra etapa sin duplicar su pared total",
    )
    args = parser.parse_args(argv)

    if args.template and args.compact_template:
        parser.error("Usa solo una opción de plantilla")
    if args.template:
        template = template_record()
        _write_or_print_template(template, args.template_output, parser)
        return 0
    if args.compact_template:
        template = compact_template_record()
        _write_or_print_template(template, args.template_output, parser)
        return 0
    if args.template_output is not None:
        parser.error("--template-output requiere --template o --compact-template")
    if args.output is None:
        parser.error("--output es obligatorio salvo cuando se solicita una plantilla")

    try:
        payload = json.load(sys.stdin)
        payload = expand_compact_record(payload)
        if args.timing_root is not None:
            payload = merge_timing_files(payload, args.timing_root, args.share_timing)
        elif args.share_timing:
            raise MetricsError("--share-timing requiere --timing-root")
        record = validate_record(payload)
        append_record(args.output, record)
    except (json.JSONDecodeError, OSError, MetricsError) as error:
        print(f"No se pudieron guardar las métricas: {error}", file=sys.stderr)
        return 1

    print(_summary(record))
    return 0


def _write_or_print_template(
    template: dict[str, Any], output_path: Path | None, parser: argparse.ArgumentParser
) -> None:
    content = json.dumps(template, ensure_ascii=False, indent=2)
    if output_path is None:
        print(content)
        return
    try:
        output_path.write_text(content + "\n", encoding="utf-8")
    except OSError as error:
        parser.error(f"No se pudo guardar la plantilla: {error}")


if __name__ == "__main__":
    raise SystemExit(main())
