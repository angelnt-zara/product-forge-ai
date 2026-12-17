#!/usr/bin/env python3
"""Lee y gestiona la memoria de hilos omitidos guardada en la issue compartida.

La supresión se ancla a la última publicación observada al ejecutar `add`. Si el
hilo recibe una publicación posterior, deja de estar suprimido automáticamente.
La fuente de verdad es la issue privada #51080; no se guarda una copia local.

Uso:
    python3 hilos_omitidos.py add <url_teams> --reason "Resuelto fuera del hilo"
    python3 hilos_omitidos.py list
    python3 hilos_omitidos.py remove <url_teams>

Ejecuta `add` desde el runtime products para disponer del cliente compartido de
Teams. `gh` debe estar autenticado y con acceso al repositorio de la issue.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse
from zoneinfo import ZoneInfo

VERSION = 1
UTC = timezone.utc
MADRID = ZoneInfo("Europe/Madrid")
ID_RE = re.compile(r"^[A-Za-z0-9_:@.-]+$")
SEPARATOR = "\x1f"
ISSUE_REPO = "inditex/mic-pacmanproducts"
ISSUE_NUMBER = 51080
ISSUE_URL = f"https://github.com/{ISSUE_REPO}/issues/{ISSUE_NUMBER}"
MARKER_START = "<!-- PF-HILOS-OMITIDOS:BEGIN -->"
MARKER_END = "<!-- PF-HILOS-OMITIDOS:END -->"
JSON_FENCE_RE = re.compile(r"\A\s*```json\s*(.*?)\s*```\s*\Z", re.S)


class EstadoOmisionesError(ValueError):
    """La issue o su bloque JSON no se pueden usar con seguridad."""


def ahora_utc() -> str:
    """Timestamp UTC con precisión de milisegundo y sufijo ISO `Z`."""
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parsear_fecha(valor: str) -> datetime:
    """Convierte un timestamp ISO 8601 a un instante UTC consciente de zona."""
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError("timestamp vacío")
    try:
        fecha = datetime.fromisoformat(valor.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"timestamp ISO 8601 inválido: {valor!r}") from exc
    if fecha.tzinfo is None:
        raise ValueError("el timestamp debe incluir zona horaria")
    return fecha.astimezone(UTC)


def formatear_madrid(valor: str) -> str:
    """Convierte un timestamp interno a la zona visible del informe."""
    return parsear_fecha(valor).astimezone(MADRID).strftime("%d/%m/%Y %H:%M:%S %Z")


def clave_hilo(team_id: str, channel_id: str, root_id: str) -> str:
    """Identidad estable: el ID raíz no se considera único entre canales."""
    return SEPARATOR.join((team_id, channel_id, root_id))


def parsear_url_teams(url: str, team_id: str | None = None) -> dict[str, str]:
    """Extrae equipo, canal e ID raíz de un enlace a un mensaje de canal."""
    clean_url = (url or "").strip().strip("<>")
    parsed = urlparse(clean_url)
    partes = [unquote(x) for x in parsed.path.split("/") if x]
    try:
        indice = partes.index("message")
        channel_id = partes[indice + 1]
        root_id = partes[indice + 2]
    except (ValueError, IndexError) as exc:
        raise ValueError("el enlace debe apuntar a un mensaje raíz de un canal de Teams") from exc

    team = team_id or parse_qs(parsed.query).get("groupId", [None])[0]
    if not team:
        raise ValueError("el enlace no incluye groupId; indica el equipo con --team")
    if not ("@thread.tacv2" in channel_id or "@thread.skype" in channel_id):
        raise ValueError("el enlace debe apuntar a un hilo de canal, no a un chat")
    if not all(ID_RE.fullmatch(x or "") for x in (team, channel_id, root_id)):
        raise ValueError("el enlace contiene un identificador de equipo, canal o raíz inválido")
    return {
        "team_id": team,
        "channel_id": channel_id,
        "root_id": root_id,
        "web_url": clean_url,
    }


def _gh(args: list[str], timeout: int = 30) -> str:
    """Ejecuta gh sin shell y devuelve stdout, con errores acotados."""
    if not shutil.which("gh"):
        raise EstadoOmisionesError("no se encuentra `gh`; instala y autentica GitHub CLI")
    try:
        result = subprocess.run(
            ["gh", *args], capture_output=True, text=True, timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired as exc:
        raise EstadoOmisionesError("GitHub CLI agotó el tiempo de espera") from exc
    if result.returncode:
        detalle = (result.stderr or result.stdout or "sin detalle").strip()
        raise EstadoOmisionesError(f"falló GitHub CLI: {detalle[:400]}")
    return result.stdout


def leer_issue() -> dict:
    """Lee la issue por número, tanto si está abierta como cerrada."""
    salida = _gh(
        [
            "issue",
            "view",
            str(ISSUE_NUMBER),
            "--repo",
            ISSUE_REPO,
            "--json",
            "number,title,body,state,url",
        ]
    )
    try:
        issue = json.loads(salida)
    except json.JSONDecodeError as exc:
        raise EstadoOmisionesError("`gh issue view` no devolvió JSON válido") from exc
    if issue.get("number") != ISSUE_NUMBER or not isinstance(issue.get("body"), str):
        raise EstadoOmisionesError(f"la issue {ISSUE_URL} no tiene el formato esperado")
    return issue


def validar_estado(data: dict) -> dict:
    """Valida la versión y todas las entradas antes de usar la memoria."""
    if not isinstance(data, dict) or data.get("version") != VERSION:
        raise EstadoOmisionesError("versión o raíz JSON no compatible en la issue")
    threads = data.get("threads")
    if not isinstance(threads, list):
        raise EstadoOmisionesError("`threads` debe ser una lista en la issue")

    vistos: set[str] = set()
    for i, item in enumerate(threads):
        if not isinstance(item, dict):
            raise EstadoOmisionesError(f"entrada {i} no es un objeto")
        campos = ("team_id", "channel_id", "root_id", "activity_at_ignore", "ignored_at")
        if any(not isinstance(item.get(c), str) or not item[c] for c in campos):
            raise EstadoOmisionesError(f"faltan campos obligatorios en la entrada {i}")
        try:
            parsear_fecha(item["activity_at_ignore"])
            parsear_fecha(item["ignored_at"])
        except ValueError as exc:
            raise EstadoOmisionesError(f"fecha inválida en la entrada {i}: {exc}") from exc
        key = clave_hilo(item["team_id"], item["channel_id"], item["root_id"])
        if key in vistos:
            raise EstadoOmisionesError(f"entrada duplicada para {item['root_id']}")
        vistos.add(key)
    return data


def parsear_cuerpo_issue(body: str) -> dict:
    """Extrae y valida el JSON entre los marcadores fijos del cuerpo."""
    if body.count(MARKER_START) != 1 or body.count(MARKER_END) != 1:
        raise EstadoOmisionesError("faltan o están duplicados los marcadores del bloque JSON")
    inicio = body.index(MARKER_START) + len(MARKER_START)
    fin = body.index(MARKER_END)
    if fin <= inicio:
        raise EstadoOmisionesError("los marcadores JSON están en orden incorrecto")
    bloque = body[inicio:fin].strip()
    match = JSON_FENCE_RE.fullmatch(bloque)
    if not match:
        raise EstadoOmisionesError("el bloque de estado debe ser un bloque ```json``` completo")
    try:
        data = json.loads(match.group(1))
    except json.JSONDecodeError as exc:
        raise EstadoOmisionesError(f"JSON inválido en la issue: {exc}") from exc
    return validar_estado(data)


def renderizar_cuerpo_issue(body: str, data: dict) -> str:
    """Reemplaza solo el bloque de datos; preserva el resto de la issue."""
    validar_estado(data)
    # Valida primero que el cuerpo existente tenga un único bloque íntegro.
    parsear_cuerpo_issue(body)
    inicio = body.index(MARKER_START)
    fin = body.index(MARKER_END) + len(MARKER_END)
    bloque = (
        f"{MARKER_START}\n```json\n"
        f"{json.dumps(data, ensure_ascii=False, indent=2)}\n"
        f"```\n{MARKER_END}"
    )
    return body[:inicio] + bloque + body[fin:]


def cargar_estado() -> dict:
    """Lee siempre la issue GitHub: no hay caché local de la fuente de verdad."""
    return parsear_cuerpo_issue(leer_issue()["body"])


def _guardar_estado(data: dict, body_esperado: str) -> None:
    """Actualiza el bloque con comprobación optimista para evitar pisar cambios."""
    body_nuevo = renderizar_cuerpo_issue(body_esperado, data)
    actual = leer_issue()
    if actual["body"] != body_esperado:
        raise EstadoOmisionesError(
            "la issue cambió mientras se preparaba la actualización; vuelve a ejecutar el comando"
        )
    estado_previo = actual.get("state")

    temporal = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", suffix=".md", delete=False
        ) as salida:
            temporal = Path(salida.name)
            salida.write(body_nuevo)
            salida.flush()
        # Editar el body no cambia el estado: se puede actualizar incluso cerrada.
        _gh(
            [
                "issue",
                "edit",
                str(ISSUE_NUMBER),
                "--repo",
                ISSUE_REPO,
                "--body-file",
                str(temporal),
            ]
        )
        verificada = leer_issue()
        if verificada["body"] != body_nuevo:
            raise EstadoOmisionesError("GitHub no conservó el bloque JSON actualizado")
        if verificada.get("state") != estado_previo:
            raise EstadoOmisionesError("la edición cambió inesperadamente el estado de la issue")
    finally:
        if temporal and temporal.exists():
            temporal.unlink()


def buscar_ultima_actividad(team_id: str, channel_id: str, root_id: str) -> str:
    """Lee raíz y respuestas paginadas para fijar el punto de corte actual.

    La issue solo se modifica si se pudieron consultar todas las páginas; un
    fallo de autenticación o lectura nunca produce una fecha de corte parcial.
    """
    try:
        import extract_channel as ec
        from teams.config import GRAPH_BETA
    except ImportError as exc:
        raise RuntimeError(
            "no se pudo cargar el cliente Teams; ejecuta el comando desde el runtime products"
        ) from exc

    client = ec.graph_client()
    root_url = f"{GRAPH_BETA}/teams/{team_id}/channels/{channel_id}/messages/{root_id}"
    root = ec._get(client, root_url)
    fechas = [root.get("createdDateTime")]
    siguiente = (
        f"{GRAPH_BETA}/teams/{team_id}/channels/{channel_id}/messages/{root_id}/replies"
        "?$top=50"
    )
    paginas = 0
    while siguiente:
        paginas += 1
        if paginas > 1000:
            raise RuntimeError("el hilo excede el límite seguro de paginación")
        pagina = ec._get(client, siguiente)
        for respuesta in pagina.get("value", []):
            fechas.append(respuesta.get("createdDateTime"))
        siguiente = pagina.get("@odata.nextLink")

    fechas_validas = [f for f in fechas if isinstance(f, str) and f]
    if not fechas_validas:
        raise RuntimeError("Teams no devolvió fechas de creación para el hilo")
    ultima = max(fechas_validas, key=parsear_fecha)
    return parsear_fecha(ultima).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def evaluar_hilo(
    hilo: dict,
    team_id: str,
    channel_id: str,
    index: dict[str, dict],
) -> dict | None:
    """Devuelve el estado de supresión; falta de datos implica mostrar el hilo."""
    item = index.get(clave_hilo(team_id, channel_id, str(hilo.get("id") or "")))
    if not item:
        return None
    actual = hilo.get("ultima_actividad_iso")
    if not actual:
        return {
            "aplicada": False,
            "reactivada": False,
            "no_verificable": True,
            "motivo": "el barrido no incluye timestamp preciso de última actividad",
        }
    try:
        hay_actividad_nueva = parsear_fecha(actual) > parsear_fecha(item["activity_at_ignore"])
    except ValueError:
        return {
            "aplicada": False,
            "reactivada": False,
            "no_verificable": True,
            "motivo": "no se pudo comparar la fecha de actividad",
        }
    return {
        "aplicada": not hay_actividad_nueva,
        "reactivada": hay_actividad_nueva,
        "reason": item.get("reason", ""),
        "activity_at_ignore": item["activity_at_ignore"],
        "ultima_actividad_iso": actual,
    }


def indexar_estado(data: dict) -> dict[str, dict]:
    """Construye un índice por identidad compuesta de hilo."""
    return {
        clave_hilo(x["team_id"], x["channel_id"], x["root_id"]): x
        for x in data.get("threads", [])
    }


def aplicar_omisiones(
    hilos: list[dict], team_id: str, channel_id: str, index: dict[str, dict]
) -> dict[str, int]:
    """Anota las omisiones en los JSON sin eliminar ni alterar el barrido bruto."""
    stats = {"omitidos": 0, "reactivados": 0, "no_verificables": 0}
    for hilo in hilos:
        estado = evaluar_hilo(hilo, team_id, channel_id, index)
        if estado is None:
            hilo.pop("omision_local", None)
            continue
        hilo["omision_local"] = estado
        if estado["aplicada"]:
            stats["omitidos"] += 1
        elif estado["reactivada"]:
            stats["reactivados"] += 1
        elif estado["no_verificable"]:
            stats["no_verificables"] += 1
    return stats


def es_omitido(hilo: dict) -> bool:
    """True solo para un hilo que el barrido ha suprimido con datos válidos."""
    return bool((hilo.get("omision_local") or {}).get("aplicada"))


def hilos_visibles(hilos: list[dict]) -> list[dict]:
    """Filtra los hilos que no deben llegar al índice del agente."""
    return [hilo for hilo in hilos if not es_omitido(hilo)]


def _registrar(url: str, reason: str, team_override: str | None) -> dict:
    hilo = parsear_url_teams(url, team_override)
    cutoff = buscar_ultima_actividad(
        hilo["team_id"], hilo["channel_id"], hilo["root_id"]
    )
    issue = leer_issue()
    data = parsear_cuerpo_issue(issue["body"])
    index = indexar_estado(data)
    key = clave_hilo(hilo["team_id"], hilo["channel_id"], hilo["root_id"])
    item = {
        **hilo,
        "activity_at_ignore": cutoff,
        "ignored_at": ahora_utc(),
        "reason": reason.strip(),
    }
    if key in index:
        data["threads"] = [
            item
            if clave_hilo(x["team_id"], x["channel_id"], x["root_id"]) == key
            else x
            for x in data["threads"]
        ]
    else:
        data["threads"].append(item)
    _guardar_estado(data, issue["body"])
    return item


def _eliminar(url: str, team_override: str | None) -> bool:
    hilo = parsear_url_teams(url, team_override)
    key = clave_hilo(hilo["team_id"], hilo["channel_id"], hilo["root_id"])
    issue = leer_issue()
    data = parsear_cuerpo_issue(issue["body"])
    anterior = len(data["threads"])
    data["threads"] = [
        x
        for x in data["threads"]
        if clave_hilo(x["team_id"], x["channel_id"], x["root_id"]) != key
    ]
    if len(data["threads"]) == anterior:
        return False
    _guardar_estado(data, issue["body"])
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="accion", required=True)

    add = sub.add_parser("add", help="omitir hasta que el hilo tenga actividad nueva")
    add.add_argument("url", help="enlace al mensaje raíz de Teams")
    add.add_argument("--reason", default="", help="nota breve, no se publica en Teams")
    add.add_argument("--team", help="team ID si el enlace no contiene groupId")

    listar = sub.add_parser("list", help="muestra las omisiones de la issue compartida")
    listar.add_argument("--json", action="store_true", help="salida JSON sin formato")

    remove = sub.add_parser("remove", help="elimina una omisión")
    remove.add_argument("url", help="enlace al mensaje raíz de Teams")
    remove.add_argument("--team", help="team ID si el enlace no contiene groupId")

    args = parser.parse_args()
    try:
        if args.accion == "add":
            item = _registrar(args.url, args.reason, args.team)
            print(f"Omisión guardada en {ISSUE_URL}")
            print(f"Hilo: {item['web_url']}")
            print(f"Actividad al omitir: {formatear_madrid(item['activity_at_ignore'])}")
            return 0
        if args.accion == "list":
            data = cargar_estado()
            if args.json:
                print(json.dumps(data, ensure_ascii=False, indent=2))
                return 0
            if not data["threads"]:
                print("No hay hilos omitidos.")
                return 0
            for item in data["threads"]:
                motivo = f" · {item['reason']}" if item.get("reason") else ""
                print(
                    f"{item['root_id']} · actividad al omitir: "
                    f"{formatear_madrid(item['activity_at_ignore'])}{motivo}\n"
                    f"  {item.get('web_url', '')}"
                )
            print(f"\nIssue compartida: {ISSUE_URL}")
            return 0
        if args.accion == "remove":
            if not _eliminar(args.url, args.team):
                print("No había una entrada para ese hilo.")
                return 1
            print(f"Omisión eliminada de {ISSUE_URL}")
            return 0
    except (EstadoOmisionesError, OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"error: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
