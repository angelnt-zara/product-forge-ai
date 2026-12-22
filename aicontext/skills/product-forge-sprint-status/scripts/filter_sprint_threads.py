#!/usr/bin/env python3
"""Consulta una vez los mensajes del canal Product Forge y filtra hilos por Jira/PR."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime, time, timedelta
from html import unescape
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

TEAM_ID = "1301738f-827e-48ec-8770-3f0922c1c295"
CHANNEL_ID = "19:c2d93e0c05834c5f885f7ebbb2a82da8@thread.tacv2"
MADRID = ZoneInfo("Europe/Madrid")
PR_URL_RE = re.compile(
    r"https?://github\.com/([^/\s\"'<>]+)/([^/\s\"'<>]+)/pull/(\d+)", re.IGNORECASE
)
TAG_RE = re.compile(r"<[^>]+>")


def parse_date(value: str) -> date:
    """Parse an ISO local date."""
    return date.fromisoformat(value)


def parse_pr_argument(value: str) -> tuple[str, str]:
    """Parse KEY=URL and return the Jira key and canonical GitHub PR URL."""
    if "=" not in value:
        raise argparse.ArgumentTypeError("Formato esperado: PACMAN-NNN=URL-de-la-PR")
    issue_key, url = value.split("=", 1)
    issue_key = issue_key.strip().upper()
    match = PR_URL_RE.search(url.strip())
    if not issue_key or not match:
        raise argparse.ArgumentTypeError("La clave Jira o la URL de PR no es válida")
    owner, repo, number = match.groups()
    return issue_key, f"https://github.com/{owner.lower()}/{repo.lower()}/pull/{number}"


def messages_from_payload(payload: Any) -> tuple[list[dict[str, Any]], bool, bool]:
    """Return messages, truncation flag and whether pagination metadata is known."""
    metadata: dict[str, Any] = {}
    data = payload
    if isinstance(payload, dict):
        metadata = payload.get("metadata") or {}
        data = payload.get("data", payload.get("messages", []))
    if isinstance(data, dict):
        data = data.get("messages", data.get("value", []))
    if not isinstance(data, list):
        raise ValueError("La salida de Teams no contiene una lista de mensajes")
    pagination = metadata.get("pagination") or {}
    pagination_known = isinstance(pagination, dict) and any(
        key in pagination for key in ("truncated", "hasNextPage")
    )
    truncated = bool(pagination.get("truncated") or pagination.get("hasNextPage"))
    return data, truncated, pagination_known


def barrido_snapshot_payload(directory: Path) -> dict[str, Any]:
    """Adapt the shared incidencias Barrido snapshot for offline sprint matching."""
    channel_file = directory / "canal_01.json"
    if not channel_file.is_file():
        raise ValueError("El snapshot no contiene canal_01.json")

    try:
        channel = json.loads(channel_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError("No se puede leer el snapshot del canal Product Forge") from error

    if channel.get("canal") != 1 or channel.get("error"):
        raise ValueError("El barrido del canal Product Forge no terminó correctamente")
    if not isinstance(channel.get("coverage_complete"), bool):
        raise ValueError("El snapshot no incluye la cobertura del canal Product Forge")

    messages = []
    for thread in channel.get("hilos") or []:
        raw_date = thread.get("fecha") or ""
        try:
            created = datetime.strptime(raw_date, "%d/%m/%Y %H:%M").replace(tzinfo=MADRID)
        except ValueError as error:
            raise ValueError("El snapshot contiene una fecha de raíz no verificable") from error

        if "jira_keys_raiz" not in thread or "prs_raiz" not in thread:
            raise ValueError("El snapshot no conserva los enlaces de apertura del hilo")

        # Solo se proyectan claves Jira y PRs del raíz. Las URLs de respuestas
        # no deben convertir retrospectivamente un mensaje en otra tarea.
        pr_urls = [
            pr.get("url", "")
            for pr in thread.get("prs_raiz") or []
            if isinstance(pr, dict) and pr.get("url")
        ]
        issue_keys = thread.get("jira_keys_raiz") or []
        body = " ".join([thread.get("texto_raiz") or "", *issue_keys, *pr_urls])
        messages.append(
            {
                "id": thread.get("id"),
                "webUrl": thread.get("webUrl"),
                "messageType": "message",
                "createdDateTime": created.isoformat(),
                "subject": thread.get("titulo") or "",
                "body": {"content": body},
                "from": {"user": {"displayName": thread.get("autor") or ""}},
                "@microsoft.graph.hasReplies": bool(thread.get("n_respuestas")),
            }
        )

    messages.sort(
        key=lambda message: datetime.fromisoformat(message["createdDateTime"]),
        reverse=True,
    )
    coverage_complete = channel["coverage_complete"]
    return {
        "data": messages,
        "_barrido_coverage_complete": coverage_complete,
        "metadata": {
            "pagination": {
                "truncated": not coverage_complete,
                "hasNextPage": not coverage_complete,
            }
        },
    }


def plain_text(value: str) -> str:
    """Strip HTML tags for matching and concise previews."""
    return unescape(TAG_RE.sub(" ", value or "")).replace("\xa0", " ")


def canonical_pr_urls(value: str) -> set[str]:
    """Extract canonical GitHub pull-request URLs from HTML or plain text."""
    found = set()
    for owner, repo, number in PR_URL_RE.findall(value or ""):
        found.add(f"https://github.com/{owner.lower()}/{repo.lower()}/pull/{number}")
    return found


def message_time(message: dict[str, Any]) -> datetime | None:
    """Parse a Graph timestamp into Europe/Madrid."""
    raw = message.get("createdDateTime")
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(MADRID)
    except ValueError:
        return None


def teams_cli_environment(
    cwd: Path | None = None, environ: dict[str, str] | None = None
) -> dict[str, str]:
    """Make the workspace-provided Teams module visible to the child Python."""
    child_env = dict(os.environ if environ is None else environ)
    shared_scripts = (cwd or Path.cwd()) / ".opencode" / "skills" / "_shared" / "scripts"
    if not shared_scripts.is_dir():
        return child_env

    shared_path = str(shared_scripts.resolve())
    existing = [
        entry
        for entry in child_env.get("PYTHONPATH", "").split(os.pathsep)
        if entry and entry != shared_path
    ]
    child_env["PYTHONPATH"] = os.pathsep.join([shared_path, *existing])
    return child_env


def consecutive_roots_before_period(
    messages: list[dict[str, Any]], start_date: date
) -> int:
    """Count trailing root posts before the period in API order.

    Replies and service events do not break a root streak. An unparseable root
    does break it because its date cannot prove that the window is covered.
    """
    start = datetime.combine(start_date, time.min, tzinfo=MADRID)
    streak = 0
    for message in reversed(messages):
        if message.get("messageType") != "message" or message.get("replyToId"):
            continue
        if message.get("deletedDateTime"):
            continue
        created = message_time(message)
        if created is None:
            break
        if created < start:
            streak += 1
            continue
        break
    return streak


def comprobar_cobertura(
    messages: list[dict[str, Any]],
    start_date: date,
    source_truncated: bool,
    pagination_known: bool,
    input_fixture: bool = False,
) -> tuple[bool, int]:
    """Return whether the requested date window is covered and its old-root streak."""
    roots_before = consecutive_roots_before_period(messages, start_date)
    boundary_covered = roots_before >= 2
    source_exhausted = input_fixture or (pagination_known and not source_truncated)
    return boundary_covered or source_exhausted, roots_before


def filter_messages(
    messages: list[dict[str, Any]],
    issue_keys: list[str],
    prs_by_key: dict[str, set[str]],
    start_date: date,
    today: date,
) -> tuple[list[dict[str, Any]], int, int, datetime | None, datetime | None]:
    """Filter root posts by date and match each Jira task using the requested precedence."""
    start = datetime.combine(start_date, time.min, tzinfo=MADRID)
    end = datetime.combine(today + timedelta(days=1), time.min, tzinfo=MADRID)
    roots: list[tuple[datetime, dict[str, Any]]] = []
    older_roots: list[datetime] = []
    for message in messages:
        if message.get("messageType") != "message" or message.get("replyToId"):
            continue
        if message.get("deletedDateTime"):
            continue
        created = message_time(message)
        if not created:
            continue
        if created < start:
            older_roots.append(created)
        elif created < end:
            roots.append((created, message))

    matches: list[dict[str, Any]] = []
    for created, message in roots:
        subject = message.get("subject") or ""
        body = (message.get("body") or {}).get("content", "")
        text = plain_text(body)
        urls = canonical_pr_urls(subject + " " + body)
        task_matches = []
        for key in issue_keys:
            key_pattern = re.compile(rf"(?<![A-Z0-9-]){re.escape(key)}(?![A-Z0-9-])", re.IGNORECASE)
            if key_pattern.search(subject):
                basis = "jira_key_title"
            elif key_pattern.search(body) or key_pattern.search(text):
                basis = "jira_key_opening_body"
            elif urls.intersection(prs_by_key.get(key, set())):
                basis = "associated_pr_url"
            else:
                continue
            task_matches.append({"jira": key, "matched_by": basis})
        if not task_matches:
            continue
        user = ((message.get("from") or {}).get("user") or {})
        matches.append(
            {
                "jira_matches": task_matches,
                "created_local": created.isoformat(timespec="seconds"),
                "author": user.get("displayName"),
                "subject": subject,
                "thread_url": message.get("webUrl"),
                "thread_id": message.get("id"),
                "has_replies": bool(message.get("@microsoft.graph.hasReplies")),
                "opening_preview": text.strip()[:1200],
            }
        )
    matches.sort(key=lambda item: item["created_local"], reverse=True)
    nearest_before = max(older_roots, default=None)
    oldest_root = min((created for created, _ in roots), default=None)
    return matches, len(roots), len(messages), nearest_before, oldest_root


def fetch_messages(top: int, pages: int) -> Any:
    """Run one paginated Teams channel query; retain authentication from the caller environment."""
    command = [
        sys.executable,
        "-m",
        "teams",
        "channel",
        "messages",
        "--team",
        TEAM_ID,
        "--channel",
        CHANNEL_ID,
        "--top",
        str(top),
        "--pages",
        str(pages),
        "--json",
    ]
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
        env=teams_cli_environment(),
    )
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(f"La consulta de Teams falló (código {result.returncode}): {detail[-1200:]}")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise RuntimeError("Teams no devolvió JSON válido") from error


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--issue-key", action="append", required=True, help="Clave Jira; repetir para cada tarea padre"
    )
    parser.add_argument(
        "--pr",
        action="append",
        default=[],
        type=parse_pr_argument,
        metavar="JIRA=URL",
        help="PR previamente asociada a un Jira; repetir para cada PR confirmada",
    )
    parser.add_argument("--start-date", type=parse_date, help="Inicio local; por defecto, hoy menos 30 días")
    parser.add_argument("--pages", type=int, default=8, help="Páginas de una sola consulta; máximo 8")
    parser.add_argument("--top", type=int, default=50, help="Mensajes por página")
    parser.add_argument("--input-json", type=Path, help="Fixture local para probar sin consultar Teams")
    parser.add_argument(
        "--barrido-dir",
        type=Path,
        help="Snapshot local de barrido.py; evita una segunda lectura del canal en la daily combinada",
    )
    args = parser.parse_args()
    if args.pages < 1 or args.pages > 8:
        parser.error("--pages debe estar entre 1 y 8")
    if args.top < 1 or args.top > 50:
        parser.error("--top debe estar entre 1 y 50")

    today = datetime.now(MADRID).date()
    start_date = args.start_date or (today - timedelta(days=30))
    try:
        if args.input_json and args.barrido_dir:
            raise ValueError("Usa solo una fuente: --input-json o --barrido-dir")
        if args.barrido_dir:
            payload = barrido_snapshot_payload(args.barrido_dir)
            barrido_coverage = payload.pop("_barrido_coverage_complete")
        elif args.input_json:
            payload = json.loads(args.input_json.read_text(encoding="utf-8"))
            barrido_coverage = None
        else:
            payload = fetch_messages(args.top, args.pages)
            barrido_coverage = None
        messages, source_truncated, pagination_known = messages_from_payload(payload)
        prs_by_key: dict[str, set[str]] = {}
        for issue_key, pr_url in args.pr:
            prs_by_key.setdefault(issue_key, set()).add(pr_url)
        matches, roots_in_window, scanned, nearest_before, oldest_root = filter_messages(
            messages, [key.upper() for key in args.issue_key], prs_by_key, start_date, today
        )
        coverage_complete, roots_before = comprobar_cobertura(
            messages,
            start_date,
            source_truncated,
            pagination_known,
            input_fixture=args.input_json is not None,
        )
        if barrido_coverage is not None:
            coverage_complete = barrido_coverage
    except (OSError, ValueError, RuntimeError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1

    limitations = []
    if not coverage_complete:
        limitations.append("La cobertura puede estar incompleta; no interpretar la ausencia de coincidencias como ausencia de hilos.")
    output = {
        "period_start_local": start_date.isoformat(),
        "period_end_local": today.isoformat(),
        "roots_in_period": roots_in_window,
        "messages_scanned": scanned,
        "oldest_root_in_period_local": oldest_root.isoformat(timespec="seconds") if oldest_root else None,
        "nearest_root_before_period_local": nearest_before.isoformat(timespec="seconds") if nearest_before else None,
        "consecutive_roots_before_period": roots_before,
        "coverage_complete": coverage_complete,
        "limitations": limitations,
        "matches": matches,
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
