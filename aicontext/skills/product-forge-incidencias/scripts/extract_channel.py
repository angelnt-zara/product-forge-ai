#!/usr/bin/env python3
"""Extrae un canal de Teams: raíces en rango + respuestas COMPLETAS paginadas.

No modifica `_shared/scripts`: reutiliza su cliente ya autenticado. El CLI
`teams channel replies` corta en 50 respuestas y no sigue `@odata.nextLink`;
aquí sí se pagina, que es lo que evita que el agente se escriba su propio
extractor en cada ejecución.

Uso:
    python3 extract_channel.py <team_id> <channel_id> <desde_iso> [opciones]

Opciones:
    --sin-filtro          no aplica filtro de relevancia (solo hechos)
    --solo-storefront     filtro reforzado: menciona Storefront Y URL de Producto
    --regex <patron>      filtro propio sobre el texto del hilo completo
    --menciona <a,b>      exige mención al squad (mentions[] o texto) o a una de
                          las palabras separadas por comas
    --desde-ultima-actividad
                          incluye también hilos con raíz anterior a la fecha
                          pero con respuestas dentro del rango
    --workers N           hilos en paralelo (por defecto 8; ver nota de 429)
    --json                salida JSON en lugar de resumen legible
    --resumen             salida de ÍNDICE compacto (una línea por hilo) en lugar
                          del volcado íntegro; es lo que debe leer el agente
    --resumen-chars N     truncado del último mensaje en el índice (por defecto 300)
    --verbose             trazas de progreso a stderr

Nota sobre paralelismo: medido sobre 60 hilos antiguos, 8 workers tardan 4,6 s,
16 tardan 2,3 s y 24 tardan 1,8 s. Se usa 8 por defecto porque varias instancias
del script suelen ejecutarse a la vez (una por canal) y con 8 ya aparecen 429 de
Graph en ejecuciones concurrentes. Los 429 se reintentan con espera exponencial.

Nota sobre hilos antiguos con actividad: se resuelven con `$expand=replies` en la
propia página de raíces, sin una llamada por hilo, y se corta la paginación de un
hilo en cuanto sus respuestas salen del rango (Graph las da de más reciente a más
antigua). Antes, dos hilos de 2025 con 3.000 y 2.601 respuestas costaban 113
llamadas para no aportar nada al informe.

Salida: JSON con una entrada por hilo relevante (id, webUrl, fecha, título,
autor, nº de respuestas, menciones y el texto de cada una).
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Lock

# ── Localización del paquete compartido ──────────────────────────────────────
# Se resuelve subiendo por los padres: funciona tanto en el repo fuente
# (aicontext/skills/...) como materializado en el workspace (.opencode/skills/...).
_HERE = Path(__file__).resolve()


def _buscar_shared() -> Path | None:
    """Localiza el paquete compartido de Teams.

    Orden: (1) subiendo desde este fichero, que cubre el caso materializado en
    el workspace; (2) desde el directorio de trabajo, que cubre la ejecución
    directa desde el repo fuente, donde `_shared` no existe.
    """
    candidatos = []
    for base in (_HERE.parents[0], Path.cwd()):
        candidatos += [
            base / ".opencode" / "skills" / "_shared" / "scripts",
            base / "skills" / "_shared" / "scripts",
        ]
        candidatos += [
            p / ".opencode" / "skills" / "_shared" / "scripts" for p in base.parents
        ]
    for c in candidatos:
        if (c / "teams").is_dir():
            return c
    return None


_SHARED = _buscar_shared()
if _SHARED is None:  # pragma: no cover
    sys.exit(
        "No encuentro skills/_shared/scripts/teams. Ejecuta el script desde la raíz "
        "del workspace (donde está .opencode/skills/_shared/scripts)."
    )
sys.path.insert(0, str(_SHARED))

from teams.app import create_app                      # noqa: E402
from teams.config import GRAPH_BETA                   # noqa: E402
from teams.models import ChannelMessage               # noqa: E402

# ── Zona horaria: Europe/Madrid real, con CET/CEST automático ────────────────
try:
    from zoneinfo import ZoneInfo
    MADRID = ZoneInfo("Europe/Madrid")
except Exception:  # sin tzdata: degradar a CET y avisar
    MADRID = timezone(timedelta(hours=1))
    print("aviso: zoneinfo no disponible, uso CET fijo (+1)", file=sys.stderr)

HREF_RE = re.compile(r'href="([^"]+)"', re.I)
TAG_RE = re.compile(r"<[^>]+>")

# Filtro reforzado de los canales 8-15
URL_PRODUCTO = re.compile(r"/(?:products?(?:Array)?)(?:/|$|[?#])", re.I)
MENCIÓN_SF = re.compile(r"storefront", re.I)

# ── Destinatario ajeno en los canales 8-15 (Q - Soporte API Storefront e Imp. XXX)
#
# Motivo (medido el 09/11/2026 sobre el informe del 18/10–09/11): el filtro
# reforzado aceptaba «Storefront» a secas como mención al squad, y esa palabra
# es el nombre genérico de la familia de APIs que también consumen Grids y
# Navigation, además de formar parte del nombre de OTRO equipo («Storefront
# Parrillas»). Resultado: hilos de Grids y de Menú entraban como pendientes
# nuestros. Cuatro falsos positivos reales en esa ventana:
#   · «[ST] API SF getGridFiltersByGridId»        → Grids
#   · «[ST] Recibimos menos media[] en getGrid»   → Grids
#   · «Migrar tiendas a Pacman Menú en Stage»     → Menú
#   · «Implantación Zarahome Mónaco STG»          → Menú
#
# La decisión es de TRES estados, y solo se aplica cuando el hilo NO menciona al
# squad ni tiene participación de un miembro de ProductForge (esa condición
# prevalece siempre: hay hilos reales que solo se salvan por ahí, como «Medidas
# Extra-detail», donde no se menciona al squad pero responde Adrián Rábade):
#   1. MANTENER   → mención al squad o participación de un miembro.
#   2. EXCLUIR    → sin mención ni participación, y el raíz se dirige a otro
#                   squad de PACMAN (`SQUAD_AJENO_TXT`) o el hilo habla de
#                   «Storefront <equipo ajeno>» (`SF_AJENO`).
#   3. PREGUNTAR  → sin mención, sin participación y sin destinatario
#                   identificable. NO se excluye ni se da por pendiente: el
#                   informe lo pregunta al usuario con el enlace completo, que
#                   es la política acordada para estos casos (09/11/2026).
#
# Lo que NO se hace aquí a propósito:
#   · No se estrecha `URL_PRODUCTO`. Se probó una lista blanca de endpoints y
#     rompía casos legítimos (`/itxrest/N/catalog/store/X/product/id/{cc}`), así
#     que un listado de categoría (`/category/N/product?...`) sigue pasando el
#     filtro de URL; el destinatario es quien lo descarta.
#   · No se usan etiquetas de Jira ni de Teams para decidir: la regla del flujo
#     es que el estado de un caso se decide por estado y equipo asignado, y aquí
#     el criterio es a quién se dirige el hilo, no qué etiqueta lleva.
#   · No se busca `\bgrids\b` ni `\bmenú\b` sueltos: en hilos de Producto se
#     habla de grids constantemente («en el grid de storefront»), y medido,
#     `\bgrids\b` suelto se comía dos hilos reales de Producto.
SF_AJENO = re.compile(r"storefront\s*(parrillas|grids|navigation|men[uú])", re.I)

# Nombres de los squads de PACMAN ajenos a Producto. Se buscan en el TEXTO del
# raíz (no en las etiquetas) porque el saludo explícito es la señal más fiable:
# «necesitamos que se migren las tiendas a Pacman menú» o «la implantación en
# menú pacman». Incluye las formas con tilde y sin ella.
SQUAD_AJENO_TXT = re.compile(
    r"pacman\s*men[uú]|\bmen[uú]\s*pacman|\bmenudelux\b|comercialmen[uú]"
    r"|comercialgrids|comercialparrillas|\bgridsf\b|pacman\s*grids"
    r"|\bnavigasf\b|comercialnavigation|t[aá]gticos|\bsearchsf\b|comercialsearch",
    re.I,
)

# Etiquetas y nombres del squad que cuentan como mención (canales 2-7).
# Se aplican sobre `mentions[].mentionText` y sobre el texto del mensaje, que es
# lo que antes cada subagente tenía que sacar por su cuenta con el CLI.
MENCIONES_SQUAD = (
    "productforge",
    "product forge",
    "storefront producto",
    "comercialproducto",
    "comercialproductostore",
    "pacman contributors",
    "pacman products",
)

# Miembros del squad (team.adoc, sección ProductForge, más Elias Ferreiro
# Borreiros). Muchos hilos no etiquetan al squad pero sí nombran a una persona
# del equipo; sin esto se perdían hilos reales (p. ej. «Irlanda OY» y «wishlist
# OY» en PRO Validación Pruebas, que solo mencionan a Jose Manuel Neto Delgado).
MIEMBROS_SQUAD = (
    "adrian rabade",
    "angel negrete",
    "alberto barrio",
    "adrian touza",
    "diego garcia ramallal",
    "beatriz adrian",
    "jose baz",
    "juan manuel magarino",
    "luis gijon",
    "aaron blanco",
    "david gomez alvarez",
    "francisco javier corchado",
    "jose manuel neto",
    "vicente vidal",
    "elias ferreiro",
)

# Squads y equipos AJENOS a ProductForge. Se usan para distinguir un hilo que
# nos pide algo de uno que reclama trabajo de otro equipo. Caso real que motivó
# esto (05/11/2026): en Incidencias 🐞, un miembro del squad abrió «Problemas con
# el cambio del filtro Tipo de grid» mencionando SOLO a Grids («Grids ¿le podéis
# echar un ojo?»). Como el autor era del squad, entró como pendiente propio
# cuando en realidad era una reclamación a otro equipo.
SQUADS_AJENOS = (
    "grids",
    "gridcore",
    "grid core",
    "gridsf",
    "imagen",
    "xmedia",
    "menu",
    "menudelux",
    "tagticos",
    "tags",
    "search",
    "searchsf",
    "navigation",
    "navigasf",
    "productcore",
    "product core",
    "adapter",
    "product adapter",
    "assets",
    "recommend",
    "insights",
    "sidequests",
    "frontales",
    "sre",
)

# Marca de relevancia estricta: el canal 2 (Incidencias 🐞) no se conforma con
# que el canal «implique» al squad. Se pasa como `mencion_obligatoria` y activa
# la rama estricta de `extraer`.
MENCION_ESTRICTA = ("__estricta__",)

WORKERS_DEFECTO = int(os.environ.get("PF_TEAMS_WORKERS", "8"))


class RequestStats:
    """Thread-safe counters for Graph data requests in one channel extraction."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._calls = 0
        self._pages = 0
        self._retries = 0
        self._errors = 0

    def call_started(self) -> None:
        with self._lock:
            self._calls += 1

    def page_received(self) -> None:
        with self._lock:
            self._pages += 1

    def retry_scheduled(self) -> None:
        with self._lock:
            self._retries += 1

    def request_failed(self) -> None:
        with self._lock:
            self._errors += 1

    def snapshot(self) -> dict[str, int]:
        with self._lock:
            return {
                "api_calls": self._calls,
                "pages": self._pages,
                "retries": self._retries,
                "errors": self._errors,
            }


# ── Cliente autenticado ──────────────────────────────────────────────────────
def graph_client():
    """Devuelve el cliente HTTP autenticado de Graph beta (el del paquete compartido).

    Intenta primero el cliente del paquete compartido; si su estructura interna
    cambia (el atributo es privado), construye uno propio con sus piezas
    públicas en lugar de romperse con AttributeError.
    """
    app = create_app()
    graph = app.graph

    # `_client`: paquete actual (OAuth device code). `_az`: versión antigua.
    for nombre in ("_client", "_az"):
        cliente = getattr(graph, nombre, None)
        if cliente is not None and hasattr(cliente, "get"):
            return cliente

    # Fallback solo para versiones antiguas del paquete (autenticación con `az`).
    # Las constantes se importan aquí: en el paquete actual ya no existen.
    try:
        from teams.auth.az import AzTokenProvider
        from teams.auth.cache import TokenCache
        from teams.config import GRAPH_RESOURCE, TOKEN_CACHE_GRAPH
        from teams.http import HttpClient
    except ImportError:
        raise SystemExit(
            "No encuentro el cliente HTTP de Graph en el paquete `teams` compartido "
            "(se esperaba `app.graph._client`). Revisa la versión del paquete."
        )

    print(
        "aviso: no encuentro el cliente interno del paquete compartido; "
        "construyo uno propio con AzTokenProvider",
        file=sys.stderr,
    )
    return HttpClient(auth=AzTokenProvider(GRAPH_RESOURCE, TokenCache(TOKEN_CACHE_GRAPH)))


# ── Utilidades de texto ──────────────────────────────────────────────────────
def texto(m) -> str:
    """Texto plano del mensaje."""
    if isinstance(m, ChannelMessage):
        return m.text or ""
    cuerpo = (m.get("body") or {}).get("content") or ""
    return html.unescape(re.sub(r"\s+", " ", TAG_RE.sub(" ", cuerpo))).strip()


def enlaces(m) -> list[str]:
    """URLs reales del mensaje.

    Teams trunca el texto VISIBLE de los enlaces con «…»; la URL completa solo
    está en el atributo href. Sin esto, el filtro por URL de Producto produce
    falsos negativos (comprobado con «Dudas Massimo Dutti»).
    """
    raw = m.raw if isinstance(m, ChannelMessage) else (m or {})
    return HREF_RE.findall(((raw.get("body") or {}).get("content") or ""))


# PR de GitHub: https://github.com/<owner>/<repo>/pull/<n>
PR_RE = re.compile(r"github\.com/([\w.-]+)/([\w.-]+)/pull/(\d+)")


def prs_del_hilo(raiz, respuestas) -> list[dict]:
    """PRs enlazadas en el hilo, sin duplicados y en orden de aparición.

    Se miran los `href` de la raíz y de todas las respuestas. Devuelve
    `{repo, owner, numero, url}`; el estado (OPEN/MERGED/CLOSED, aprobación) lo
    resuelve después `prs.py` en una sola llamada GraphQL.
    """
    vistos: dict[tuple[str, str, int], dict] = {}
    for m in [raiz] + list(respuestas or []):
        for url in enlaces(m):
            for owner, repo, numero in PR_RE.findall(url):
                clave = (owner, repo, int(numero))
                vistos.setdefault(
                    clave,
                    {
                        "owner": owner,
                        "repo": repo,
                        "numero": int(numero),
                        "url": f"https://github.com/{owner}/{repo}/pull/{numero}",
                    },
                )
    return list(vistos.values())


def a_madrid(iso: str) -> str:
    if not iso:
        return "-"
    try:
        d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return iso
    return d.astimezone(MADRID).strftime("%d/%m/%Y %H:%M")


def normaliza_utc_iso(iso: str) -> str:
    """Normaliza un timestamp ISO a UTC y precisión de milisegundo."""
    if not iso:
        return ""
    try:
        fecha = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return ""
    if fecha.tzinfo is None:
        return ""
    return fecha.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace(
        "+00:00", "Z"
    )


def esta_en_rango(iso: str, desde: str) -> bool:
    """Compara instantes normalizados; evita diferencias de precisión ISO."""
    instante = normaliza_utc_iso(iso)
    limite = normaliza_utc_iso(desde)
    return bool(instante and limite and instante >= limite)


def actividad_iso(m) -> str:
    """Instante de publicación del mensaje, normalizado a UTC."""
    raw = m.raw if isinstance(m, ChannelMessage) else (m or {})
    fechas = [raw.get("createdDateTime") or getattr(m, "created", "")]
    validas = [normaliza_utc_iso(valor) for valor in fechas if valor]
    validas = [valor for valor in validas if valor]
    return (
        max(validas, key=lambda x: datetime.fromisoformat(x.replace("Z", "+00:00")))
        if validas
        else ""
    )


def autor(m) -> str:
    if isinstance(m, ChannelMessage):
        return m.author or "(bot)"
    return ((m.get("from") or {}).get("user") or {}).get("displayName") or "(bot)"


def _sin_tildes(s: str) -> str:
    """Minúsculas y sin tildes, para comparar etiquetas y nombres del squad."""
    tabla = str.maketrans("áéíóúüàèìòùâêîôûñç", "aeiouuaeiouaeiounc")
    return s.lower().translate(tabla)


def menciones(m) -> list[str]:
    """Etiquetas mencionadas en el mensaje (`mentions[].mentionText`).

    `ChannelMessage` no expone `mentions`, así que antes cada subagente tenía que
    sacarlas con el CLI en un volcado aparte. Ahora salen del `raw`.
    """
    raw = m.raw if isinstance(m, ChannelMessage) else (m or {})
    salida = []
    for men in raw.get("mentions") or []:
        texto = men.get("mentionText") or ((men.get("mentioned") or {}).get("user") or {}).get("displayName")
        if texto:
            salida.append(str(texto))
    return salida


def es_del_squad(nombre: str) -> bool:
    """True si el nombre corresponde a un miembro de ProductForge."""
    limpio = _sin_tildes(nombre or "")
    return any(p in limpio for p in MIEMBROS_SQUAD)


def squad_participa(raiz, respuestas) -> bool:
    """True si algún miembro de ProductForge escribe en el hilo.

    No basta con el autor del raíz: en Incidencias 🐞 hay hilos abiertos por
    otras personas en los que el squad entra a responder, y esos sí son nuestros.
    """
    return any(es_del_squad(autor(m)) for m in [raiz] + list(respuestas or []))


def menciona_squad(
    m,
    etiquetas: tuple[str, ...] = MENCIONES_SQUAD,
    miembros: tuple[str, ...] = MIEMBROS_SQUAD,
) -> bool:
    """True si el mensaje menciona al squad.

    Las etiquetas y nombres del squad se buscan en `mentions` **y** en el texto
    (hay quien escribe «ProductForge» sin etiquetar). Los nombres de personas se
    buscan **solo** en `mentions`: así no se confunde una respuesta escrita por un
    miembro del squad con una mención a ese miembro.

    Un nombre suelto en el texto («Angel Negrete, ¿lo ves?») **no** cuenta como
    mención: en Teams sin etiqueta no hay garantía de que la persona esté
    siquiera en el canal, y aceptarlo metía hilos ajenos en el canal 2.
    """
    mencionados = [_sin_tildes(x) for x in menciones(m)]
    if any(any(p in men for p in miembros) for men in mencionados):
        return True
    for c in mencionados + [_sin_tildes(texto(m))]:
        if any(p in c for p in etiquetas):
            return True
    return False


def squads_ajenos(m) -> list[str]:
    """Squads/equipos ajenos mencionados en el mensaje.

    Se buscan solo en `mentions` (etiquetas reales), no en el texto: un «grids»
    suelto en una frase («los grids de la home») no indica que el hilo sea de
    Grids, mientras que una etiqueta sí. Alimenta `raiz_reclama_a_otro`, que
    distingue una petición hacia nosotros de una reclamación a otro equipo.
    """
    salida = []
    for men in menciones(m):
        limpio = _sin_tildes(men)
        for nombre in SQUADS_AJENOS:
            if nombre in limpio and men not in salida:
                salida.append(men)
                break
    return salida


def raiz_reclama_a_otro(raiz, respuestas) -> bool:
    """True si un miembro del squad abre el hilo para reclamar a OTRO equipo.

    Condiciones (las tres):
      1. el raíz lo escribe un miembro de ProductForge,
      2. el raíz etiqueta a un squad ajeno,
      3. nadie menciona al squad en todo el hilo.

    Ese hilo es trabajo ajeno: no es una petición hacia Producto/Storefront y
    debe omitirse como ✅, nunca listarse como pendiente ni como hilo interno.
    Si alguien etiqueta después al squad, deja de serlo: hay una petición viva
    hacia nosotros y se clasifica con los criterios normales.
    """
    if not es_del_squad(autor(raiz)):
        return False
    if not squads_ajenos(raiz):
        return False
    return not any(menciona_squad(m) for m in [raiz] + list(respuestas or []))


def destinatario_canales_externos(raiz, respuestas) -> tuple[str, str]:
    """Decide si un hilo de los canales 8-15 es nuestro, de otro squad, o dudoso.

    Solo tiene sentido en los canales con filtro reforzado (Q - Soporte API
    Storefront e Imp. XXX), donde convive funcionalidad de muchos equipos.

    Devuelve `(decision, motivo)` con `decision` en `{"mantener", "excluir",
    "preguntar"}`:

    - `mantener`: el hilo menciona al squad o un miembro de ProductForge
      participa. Esta condición prevalece SIEMPRE sobre las demás.
    - `excluir`: sin mención ni participación, y el raíz se dirige a otro squad
      de PACMAN (`SQUAD_AJENO_TXT`) o el hilo menciona a otro equipo pegado a
      la palabra «Storefront» (`SF_AJENO`).
    - `preguntar`: sin mención, sin participación y sin destinatario
      identificable. No se excluye ni se da por pendiente: el informe lo
      consulta con el usuario y el enlace del hilo.
    """
    todos = [raiz] + list(respuestas or [])

    # 1. Mención al squad o participación de un miembro: prevalece.
    if any(menciona_squad(m) for m in todos):
        return "mantener", "menciona al squad"
    if any(es_del_squad(autor(m)) for m in (respuestas or [])):
        return "mantener", "participa un miembro del squad"

    # 2. Destinatario explícito de otro squad.
    for m in todos:
        ajeno = SF_AJENO.search(texto(m))
        if ajeno:
            return "excluir", f"dirigido a {ajeno.group(0)}"
    otro = SQUAD_AJENO_TXT.search(texto(raiz))
    if otro:
        return "excluir", f"dirigido a {otro.group(0)}"

    # 3. Sin señal suficiente: no se decide en solitario.
    return "preguntar", "sin mención, participación ni destinatario claro"


# ── GET con reintento ────────────────────────────────────────────────────────
def _get(
    client, url: str, intentos: int = 3, request_stats: RequestStats | None = None
):
    """GET con reintento: Graph devuelve timeouts y 429 esporádicos."""
    for i in range(intentos):
        if request_stats is not None:
            request_stats.call_started()
        try:
            response = client.get(url)
            if request_stats is not None:
                request_stats.page_received()
            return response
        except Exception as exc:
            es_429 = "429" in str(exc)
            if i == intentos - 1:
                if request_stats is not None:
                    request_stats.request_failed()
                raise
            if request_stats is not None:
                request_stats.retry_scheduled()
            espera = (2 ** i) * (2 if es_429 else 1)
            print(f"aviso: reintento {i+1}/{intentos} en {espera}s ({exc})", file=sys.stderr)
            time.sleep(espera)


# ── Lectura paginada ─────────────────────────────────────────────────────────
def respuestas(
    client,
    team: str,
    canal: str,
    mid: str,
    tope_paginas: int = 20,
    request_stats: RequestStats | None = None,
) -> list:
    """TODAS las respuestas de un hilo, siguiendo @odata.nextLink."""
    url = f"{GRAPH_BETA}/teams/{team}/channels/{canal}/messages/{mid}/replies?$top=50"
    salida, pagina = [], 0
    while url and pagina < tope_paginas:
        try:
            datos = _get(client, url, request_stats=request_stats)
        except Exception as exc:  # 404 de mensaje borrado, 429 persistente, etc.
            print(f"aviso: respuestas de {mid} ilegibles ({exc})", file=sys.stderr)
            break
        salida.extend(ChannelMessage.from_json(x) for x in datos.get("value", []))
        pagina += 1
        url = datos.get("@odata.nextLink")
    return salida


def raices(
    client,
    team: str,
    canal: str,
    paginas: int = 8,
    request_stats: RequestStats | None = None,
) -> list:
    """Posts raíz del canal, siguiendo @odata.nextLink."""
    url = f"{GRAPH_BETA}/teams/{team}/channels/{canal}/messages?$top=50"
    salida, pagina = [], 0
    while url and pagina < paginas:
        datos = _get(client, url, request_stats=request_stats)
        salida.extend(ChannelMessage.from_json(x) for x in datos.get("value", []))
        pagina += 1
        url = datos.get("@odata.nextLink")
    return salida


# Nota de rendimiento (medido en este workspace):
#  - canal 4 (302 hilos, 4.711 respuestas): 43 s con una llamada por hilo → 16 s
#    con `$expand=replies`.
#  - canal 1 (316 hilos, 7.847 respuestas): 58 s con una llamada por hilo, 146 s
#    con `$expand` completo y 18 s con `$expand` + corte por fecha.
# El corte por fecha de las respuestas es lo que hace que `$expand` gane siempre:
# los dos hilos de 2025 con 3.000 y 2.601 respuestas costaban 113 páginas.


def raices_con_respuestas(
    client,
    team: str,
    canal: str,
    desde: str = "",
    paginas: int = 8,
    paginas_vacias: int = 2,
    request_stats: RequestStats | None = None,
) -> tuple[list, dict[str, list]]:
    """Posts raíz del canal CON sus respuestas incrustadas en la misma página.

    `$expand=replies` devuelve hasta 200 respuestas por hilo dentro de la propia
    página de raíces, así que un canal completo se resuelve en ~8 llamadas en vez
    de una por hilo. Además encuentra más hilos con respuestas que `hasReplies`
    (345 frente a 302 en el canal 4, sin perder ninguno).

    Los hilos con más de 200 respuestas traen `replies@odata.nextLink`. Se sigue,
    pero **solo mientras las respuestas vistas sigan dentro del rango**: Graph las
    devuelve ordenadas de más reciente a más antigua, así que al aparecer una
    anterior a `desde` el resto ya no interesa. Sin este corte, dos hilos de 2025
    con 3.000 y 2.601 respuestas costaban 113 páginas (275 llamadas y +90 s en el
    canal 1) para no aportar nada al informe.

    **Parada por páginas vacías (clave para el tiempo).** Las raíces vienen de más
    reciente a más antigua, así que en cuanto una página entera queda por debajo de
    `desde` ya no puede haber nada relevante detrás. Medido en el barrido del
    18/10-04/11: de las 8 páginas del canal 2 solo la primera aportaba mensajes en
    rango, y las 7 restantes costaban 42 de los 52 s del canal (paginación profunda
    de Graph, hasta 16 s por página) sin devolver ni un mensaje útil. Se para tras
    `paginas_vacias` páginas consecutivas sin nada en rango **y** con su mensaje
    más antiguo ya fuera del rango (la segunda condición evita cortar en canales
    con actividad intermitente, donde una página vacía puede tener detrás otra con
    hilos vivos). Verificado: mismo resultado exacto en los 15 canales, 0 hilos
    perdidos.

    Devuelve (raíces, {id_raiz: [respuestas]}).
    """
    url = f"{GRAPH_BETA}/teams/{team}/channels/{canal}/messages?$top=50&$expand=replies"
    raices_, por_hilo = [], {}
    pagina = 0
    vacias = 0
    while url and pagina < paginas:
        datos = _get(client, url, request_stats=request_stats)
        crudos = datos.get("value", [])
        aporta = False
        for bruto in crudos:
            raiz = ChannelMessage.from_json(bruto)
            raices_.append(raiz)
            rr = [ChannelMessage.from_json(x) for x in (bruto.get("replies") or [])]
            siguiente = bruto.get("replies@odata.nextLink")
            while siguiente and (
                not desde or all(esta_en_rango(m.created, desde) for m in rr[-50:])
            ):
                extra = _get(client, siguiente, request_stats=request_stats)
                rr.extend(ChannelMessage.from_json(x) for x in extra.get("value", []))
                siguiente = extra.get("@odata.nextLink")
            por_hilo[raiz.id] = rr
            if esta_en_rango(actividad_iso(raiz), desde) or any(
                esta_en_rango(actividad_iso(m), desde) for m in rr
            ):
                aporta = True
        pagina += 1
        vacias = 0 if aporta else vacias + 1
        if desde and vacias >= paginas_vacias:
            mas_antiguo = min(
                (b.get("createdDateTime") or "" for b in crudos), default=""
            )
            if mas_antiguo and not esta_en_rango(mas_antiguo, desde):
                if os.environ.get("PF_TEAMS_VERBOSE_PAGINAS"):
                    print(
                        f"aviso: parada tras {pagina} páginas en el canal {canal} "
                        f"({vacias} sin nada en rango, más antiguo {mas_antiguo[:10]})",
                        file=sys.stderr,
                    )
                break
        url = datos.get("@odata.nextLink")
    return raices_, por_hilo


# ── Núcleo ───────────────────────────────────────────────────────────────────
def extraer(
    team: str,
    canal: str,
    desde: str,
    *,
    filtro=None,
    mencion_obligatoria: tuple[str, ...] | None = None,
    destinatario_externo: bool = False,
    desde_ultima_actividad: bool = False,
    workers: int = WORKERS_DEFECTO,
    verbose: bool = False,
    excluidos_out: list | None = None,
    request_stats: RequestStats | None = None,
) -> list[dict]:
    client = graph_client()
    request_stats = request_stats or RequestStats()

    todos, por_hilo = [], {}
    try:
        todos, por_hilo = raices_con_respuestas(
            client, team, canal, desde, request_stats=request_stats
        )
    except Exception as exc:
        # Si `$expand=replies` fallara (cambio de contrato de Graph, 400…), se
        # degrada a la vía clásica: listado plano + respuestas hilo a hilo.
        print(f"aviso: $expand=replies no disponible ({exc}); vía clásica", file=sys.stderr)
        todos = raices(client, team, canal, request_stats=request_stats)
    # Fuera eventos de sistema (altas/bajas de miembros, reuniones).
    todos = [r for r in todos if r.message_type == "message"]

    if verbose:
        print(
            f"raíces leídas: {len(todos)}"
            + (" (respuestas incluidas en la misma página)" if por_hilo else ""),
            file=sys.stderr,
        )

    en_rango = [r for r in todos if esta_en_rango(r.created, desde)]

    # Hilos antiguos que siguen vivos. `lastModifiedDateTime` del raíz NO refleja
    # las respuestas (verificado: 0 de 323 raíces antiguos lo actualizan) y
    # `replyCount` no viene informado en Graph beta. Si las respuestas vinieron
    # incrustadas no hay llamadas extra: solo se comprueba la fecha.
    candidatos_antiguos = []
    if desde_ultima_actividad:
        for r in todos:
            if esta_en_rango(r.created, desde):
                continue
            if esta_en_rango(actividad_iso(r), desde) or any(
                esta_en_rango(actividad_iso(m), desde)
                for m in por_hilo.get(r.id, [])
            ):
                candidatos_antiguos.append(r)
        if verbose:
            print(
                f"hilos antiguos con actividad en el rango: {len(candidatos_antiguos)}",
                file=sys.stderr,
            )

    objetivos = en_rango + candidatos_antiguos

    # Solo hace falta pedir respuestas sueltas si no vinieron incrustadas (vía de
    # respaldo). Con `$expand=replies` los hilos sin respuestas vienen con lista
    # vacía, que es un hecho, no un fallo de lectura.
    faltan = [r for r in objetivos if r.id not in por_hilo]
    if faltan:
        if verbose:
            print(f"hilos a completar por separado: {len(faltan)}", file=sys.stderr)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            completas = list(
                pool.map(
                    lambda r: respuestas(
                        client, team, canal, r.id, request_stats=request_stats
                    ),
                    faltan,
                )
            )
        for r, rr in zip(faltan, completas):
            por_hilo[r.id] = rr

        if desde_ultima_actividad:
            # Sin `hasReplies` no se pueden descartar antes: se revisan ahora, con
            # las respuestas ya leídas, para no perder hilos antiguos vivos.
            conocidos = {r.id for r in objetivos}
            for r in todos:
                if r.id in conocidos or esta_en_rango(r.created, desde):
                    continue
                if esta_en_rango(actividad_iso(r), desde) or any(
                    esta_en_rango(actividad_iso(m), desde)
                    for m in por_hilo.get(r.id, [])
                ):
                    objetivos.append(r)

    filas = []
    excluidos: list[dict] = []
    for raiz in objetivos:
        rr = por_hilo.get(raiz.id, [])
        # Graph devuelve las respuestas de más reciente a más antigua. Se ordenan
        # aquí para que `ultima_actividad` y el orden de salida sean correctos:
        # antes se usaba `rr[-1]`, que es la MÁS ANTIGUA, y daba una fecha falsa.
        rr = sorted(rr, key=lambda m: m.created or "")
        reciente = any(esta_en_rango(actividad_iso(m), desde) for m in rr)
        reciente = reciente or esta_en_rango(actividad_iso(raiz), desde)
        if not esta_en_rango(raiz.created, desde) and not reciente:
            continue  # antiguo sin actividad en el rango

        if mencion_obligatoria == MENCION_ESTRICTA:
            # Canal 2 (Incidencias 🐞): relevancia estricta. Exige mención
            # EXPLÍCITA al squad o a un miembro de ProductForge en algún mensaje
            # del hilo. Antes bastaba con que un miembro participara, incluido el
            # autor del raíz, y por ahí entraba como pendiente un hilo abierto por
            # el squad para reclamar a Grids (05/11/2026, «Problemas con el cambio
            # del filtro Tipo de grid»).
            #
            # La única excepción es un hilo abierto por alguien de FUERA en el que
            # un miembro del squad entra a responder: esos sí son nuestros.
            #
            # Los hilos sin mención no se tiran en silencio: se acumulan en
            # `excluidos` con su motivo, para poder contarlos en «Omitidos» y
            # preguntar al usuario si alguno parece materialmente nuestro.
            #
            # Casos (en orden):
            #  - raíz del squad + etiqueta a otro squad + nadie nos menciona
            #    ⇒ reclamación a otro equipo, se excluye (falso positivo real).
            #  - raíz del squad sin mencionar a nadie
            #    ⇒ tema propio del squad, SE QUEDA: somos nosotros quienes
            #      reportamos una incidencia en este canal.
            #  - raíz de fuera sin mención y sin participación nuestra ⇒ ajeno.
            sin_mencion = not any(menciona_squad(m) for m in [raiz] + rr)
            if sin_mencion:
                if raiz_reclama_a_otro(raiz, rr):
                    excluidos.append(
                        {
                            "id": raiz.id,
                            "webUrl": raiz.raw.get("webUrl"),
                            "titulo": raiz.raw.get("subject") or (texto(raiz)[:90] or "(sin asunto)"),
                            "autor": autor(raiz),
                            "fecha": a_madrid(raiz.created),
                            "n_respuestas": len(rr),
                            "texto_raiz": texto(raiz),
                            "autor_raiz_es_squad": True,
                            "menciones_otras": squads_ajenos(raiz),
                            "reclama_a_otro": True,
                            "motivo": "causa fuera de Pacman, reclamada por el squad",
                        }
                    )
                    continue
                if not es_del_squad(autor(raiz)) and not squad_participa(raiz, rr):
                    excluidos.append(
                        {
                            "id": raiz.id,
                            "webUrl": raiz.raw.get("webUrl"),
                            "titulo": raiz.raw.get("subject") or (texto(raiz)[:90] or "(sin asunto)"),
                            "autor": autor(raiz),
                            "fecha": a_madrid(raiz.created),
                            "n_respuestas": len(rr),
                            "texto_raiz": texto(raiz),
                            "autor_raiz_es_squad": False,
                            "menciones_otras": squads_ajenos(raiz),
                            "reclama_a_otro": False,
                            "motivo": "sin mención ni participación del squad",
                        }
                    )
                    continue
        elif mencion_obligatoria:
            # Resto de canales con mención: vale mencionar al squad **o** que lo
            # haya abierto un miembro (sus hilos son trabajo del squad aunque no
            # se etiquete a sí mismo).
            if not any(menciona_squad(m) for m in [raiz] + rr) and not es_del_squad(autor(raiz)):
                continue

        cuerpo = " ".join(
            [texto(raiz)]
            + [texto(m) for m in rr]
            + enlaces(raiz)
            + [h for m in rr for h in enlaces(m)]
        )
        if filtro and not filtro(cuerpo):
            continue

        # Canales 8-15 (Q - Soporte API Storefront e Imp. XXX): además del filtro
        # reforzado, se decide a quién se dirige el hilo. Sin esto entraban como
        # pendientes nuestros hilos de Grids y de Menú que solo decían
        # «Storefront» (nombre genérico de la familia de APIs y del equipo
        # «Storefront Parrillas»). Ver `destinatario_canales_externos`.
        if destinatario_externo:
            decision, motivo = destinatario_canales_externos(raiz, rr)
            if decision == "excluir":
                excluidos.append(
                    {
                        "id": raiz.id,
                        "webUrl": raiz.raw.get("webUrl"),
                        "titulo": raiz.raw.get("subject") or (texto(raiz)[:90] or "(sin asunto)"),
                        "autor": autor(raiz),
                        "fecha": a_madrid(raiz.created),
                        "n_respuestas": len(rr),
                        "texto_raiz": texto(raiz),
                        "autor_raiz_es_squad": es_del_squad(autor(raiz)),
                        "menciones_otras": squads_ajenos(raiz),
                        "reclama_a_otro": False,
                        "motivo": f"destinatario ajeno: {motivo}",
                    }
                )
                continue
            if decision == "preguntar":
                # No se excluye ni se da por pendiente: se marca para que el
                # informe lo consulte al usuario con el enlace del hilo.
                excluidos.append(
                    {
                        "id": raiz.id,
                        "webUrl": raiz.raw.get("webUrl"),
                        "titulo": raiz.raw.get("subject") or (texto(raiz)[:90] or "(sin asunto)"),
                        "autor": autor(raiz),
                        "fecha": a_madrid(raiz.created),
                        "n_respuestas": len(rr),
                        "texto_raiz": texto(raiz),
                        "autor_raiz_es_squad": es_del_squad(autor(raiz)),
                        "menciones_otras": squads_ajenos(raiz),
                        "reclama_a_otro": False,
                        "motivo": "dudoso: sin mención ni destinatario claro",
                        "dudoso": True,
                    }
                )
                continue

        instantes = [actividad_iso(raiz)] + [actividad_iso(m) for m in rr]
        instantes = [instante for instante in instantes if instante]
        ultima_actividad_iso = max(
            instantes,
            key=lambda f: datetime.fromisoformat(f.replace("Z", "+00:00")),
        ) if instantes else ""
        filas.append(
            {
                "id": raiz.id,
                "webUrl": raiz.raw.get("webUrl"),
                "fecha": a_madrid(raiz.created),
                "fecha_raiz_fuera_de_rango": not esta_en_rango(raiz.created, desde),
                "titulo": raiz.raw.get("subject") or (texto(raiz)[:90] or "(sin asunto)"),
                "autor": autor(raiz),
                "n_respuestas": len(rr),
                "ultima_actividad": a_madrid(ultima_actividad_iso),
                # Mantener el instante original de Graph para comparar memoria
                # local de omisiones. `ultima_actividad` es solo para mostrar y
                # pierde precisión al formatearse a minuto en Europe/Madrid.
                "ultima_actividad_iso": ultima_actividad_iso,
                # Cuerpo del mensaje raíz. IMPRESCINDIBLE para clasificar: en un
                # hilo sin respuestas es el ÚNICO texto disponible, y sin él el
                # agente acaba decidiendo por el título. Caso real (05/11/2026):
                # «Problemas con el cambio del filtro Tipo de grid» tiene 0
                # respuestas y su raíz pedía a Grids que lo revisara; el título
                # no lo decía y el hilo se clasificó como pendiente propio.
                "texto_raiz": texto(raiz),
                "autor_raiz_es_squad": es_del_squad(autor(raiz)),
                "menciones_otras": squads_ajenos(raiz),
                "reclama_a_otro": raiz_reclama_a_otro(raiz, rr),
                "menciones_squad": sorted(
                    {
                        men
                        for m in [raiz] + rr
                        for men in menciones(m)
                        if any(p in _sin_tildes(men) for p in MENCIONES_SQUAD)
                    }
                ),
                "respuestas": [
                    {
                        "autor": autor(m),
                        "fecha": a_madrid(m.created),
                        "texto": texto(m),
                        "menciones": menciones(m),
                    }
                    for m in rr
                ],
                "urls_producto": [
                    u for u in (enlaces(raiz) + [h for m in rr for h in enlaces(m)])
                    if URL_PRODUCTO.search(u)
                ],
                # PRs enlazadas en el hilo (raíz o respuestas). Se extraen de los
                # `href` porque el texto visible viene truncado con «…». Las usa
                # `prs.py` para resolver el estado en lote: sin esto no se podía
                # aplicar la regla «PR aprobada ⇒ resuelto» y se publicaban como
                # pendientes hilos ya cerrados.
                "prs": prs_del_hilo(raiz, rr),
            }
        )

    filas.sort(key=lambda f: f["fecha"])
    # Los hilos descartados por relevancia (canal 2) se devuelven aparte: hay que
    # poder contarlos en «Omitidos» y revisar si alguno es materialmente nuestro.
    if excluidos_out is not None:
        excluidos_out.extend(excluidos)
    return filas


# ── Índice compacto (lectura en una sola pasada) ─────────────────────────────
# Motivo: el volcado íntegro de los 15 canales son ~430 KB de JSON, de los que
# el 83 % del texto se descarta al clasificar (medido: 130.529 de 157.594
# caracteres). Con el índice el agente lee una línea por hilo (~13 KB), decide
# cuáles son candidatos y pide el texto íntegro solo de esos (~26 KB). Es el
# mismo dato, leído una vez en vez de tres.
def _ultimo(f: dict):
    return f["respuestas"][-1] if f["respuestas"] else None


def linea_indice(f: dict, chars: int = 300) -> str:
    """Una línea por hilo con lo justo para triage: quién, cuándo, cuánto, qué."""
    resp = f["respuestas"]
    squad = [r for r in resp if es_del_squad(r["autor"])]
    ult = _ultimo(f)
    ult_autor = ult["autor"] if ult else f["autor"]
    ult_squad = "S" if (ult and es_del_squad(ult["autor"])) else "-"
    # Sin respuestas, el texto útil es el del RAÍZ. Antes quedaba vacío y el
    # triage se hacía solo con el título: así se colaron hilos cuyo raíz pedía
    # a otro equipo que revisara lo suyo (0 respuestas, cuerpo invisible).
    cuerpo = (ult["texto"] if ult else "") or f.get("texto_raiz") or ""
    if len(cuerpo) > chars:
        cuerpo = cuerpo[:chars].rstrip() + "…"
    cuerpo = re.sub(r"\s+", " ", cuerpo)
    fuera = "!" if f["fecha_raiz_fuera_de_rango"] else "-"
    # Marcas de relevancia: quién abrió el hilo y si reclama a otro equipo. Con
    # esto el triage no depende del último mensaje y se detecta el caso «el
    # squad pide a Grids que revise algo», que no es trabajo nuestro.
    marcas = []
    if f.get("autor_raiz_es_squad"):
        marcas.append("raizAUTOR")
    if f.get("menciones_otras"):
        marcas.append("otro=" + "/".join(f["menciones_otras"]))
    if f.get("reclama_a_otro"):
        marcas.append("RECLAMA_A_OTRO")
    extra = (" [" + ", ".join(marcas) + "]") if marcas else ""
    return (
        f"{f['id']} | {f['fecha'][:10]} {fuera} | {f['autor']} | "
        f"resp={f['n_respuestas']:>3} squad={len(squad):>2} | "
        f"ult={f['ultima_actividad'][:10]} {ult_squad} {ult_autor} | "
        f"urls={len(f['urls_producto'])}{extra} | {f['titulo'][:90]} | {cuerpo}"
    )


def resumen(filas: list[dict], chars: int = 300) -> str:
    """Índice legible: cabecera con recuentos y una línea por hilo."""
    total = len(filas)
    sin_resp = sum(1 for f in filas if f["n_respuestas"] == 0)
    sin_squad = sum(
        1 for f in filas if not any(es_del_squad(r["autor"]) for r in f["respuestas"])
    )
    cabecera = (
        f"# ÍNDICE · {total} hilos · {sin_resp} sin respuestas · "
        f"{sin_squad} sin respuesta del squad\n"
        f"# id | fecha fueraDeRango | autor | respuestas squad | últimaActividad "
        f"últimoEsDelSquad últimoAutor | urlsProducto | título | último mensaje\n"
        f"# «!» = raíz anterior al rango, incluida por actividad. "
        f"«S» = el último mensaje es del squad."
    )
    return cabecera + "\n" + "\n".join(linea_indice(f, chars) for f in filas)


def detalle(filas: list[dict], ids: list[str]) -> str:
    """Texto íntegro de los hilos indicados, a partir de filas ya extraídas."""
    por_id = {f["id"]: f for f in filas}
    partes = []
    for i in ids:
        f = por_id.get(i)
        if f is None:
            partes.append(f"### {i}\n(no está en este canal)")
            continue
        partes.append(
            f"### {f['id']} · {f['fecha']} · {f['autor']} · "
            f"{f['n_respuestas']} respuestas\n"
            f"TÍTULO: {f['titulo']}\n"
            f"WEBURL: {f['webUrl']}\n"
            f"MENCIONES_SQUAD: {', '.join(f['menciones_squad']) or '-'}\n"
            f"MENCIONES_OTRAS: {', '.join(f.get('menciones_otras') or []) or '-'}\n"
            f"RECLAMA_A_OTRO: {'SÍ' if f.get('reclama_a_otro') else 'no'}\n"
            f"URLS_PRODUCTO: {'; '.join(f['urls_producto']) or '-'}\n"
            # El cuerpo del raíz es obligatorio de mostrar: en hilos sin
            # respuestas es el único contenido, y quien lo abrió puede estar
            # pidiendo a otro equipo que revise lo suyo (no es trabajo nuestro).
            f"RAÍZ: {f.get('texto_raiz') or '(sin texto)'}"
        )
        for r in f["respuestas"]:
            marca = "SQUAD" if es_del_squad(r["autor"]) else "     "
            partes.append(f"  [{marca}] {r['fecha']} {r['autor']}: {r['texto']}")
    return "\n".join(partes)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("team")
    p.add_argument("canal")
    p.add_argument("desde", help="ISO 8601 UTC, p. ej. 2026-10-17T22:00:00Z")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--sin-filtro", action="store_true")
    g.add_argument("--solo-storefront", action="store_true")
    g.add_argument("--regex")
    p.add_argument("--desde-ultima-actividad", action="store_true")
    p.add_argument("--workers", type=int, default=WORKERS_DEFECTO)
    p.add_argument("--json", action="store_true")
    p.add_argument(
        "--resumen",
        action="store_true",
        help="índice compacto: una línea por hilo (lo que debe leer el agente)",
    )
    p.add_argument(
        "--resumen-chars",
        type=int,
        default=300,
        help="truncado del último mensaje en el índice (por defecto 300)",
    )
    p.add_argument("--verbose", action="store_true")
    p.add_argument(
        "--menciona",
        nargs="?",
        const="__defecto__",
        default=None,
        help="exige mención al squad por etiqueta o texto; sin valor usa las etiquetas "
        "y nombres del squad, con valor es una lista separada por comas",
    )
    p.add_argument(
        "--mencion-estricta",
        action="store_true",
        help="relevancia estricta (canal 2): exige mención al squad o a un miembro, "
        "o participación de un miembro en el hilo",
    )
    a = p.parse_args()

    filtro = None
    destinatario_externo = False
    if a.solo_storefront:
        filtro = lambda t: bool(MENCIÓN_SF.search(t) and URL_PRODUCTO.search(t))  # noqa: E731
        destinatario_externo = True
    elif a.regex:
        rx = re.compile(a.regex, re.I)
        filtro = lambda t: bool(rx.search(t))  # noqa: E731

    mencion_obligatoria = None
    if a.mencion_estricta:
        mencion_obligatoria = MENCION_ESTRICTA
    elif a.menciona:
        mencion_obligatoria = (
            MENCIONES_SQUAD
            if a.menciona == "__defecto__"
            else tuple(_sin_tildes(x.strip()) for x in a.menciona.split(",") if x.strip())
        )

    filas = extraer(
        a.team,
        a.canal,
        a.desde,
        filtro=filtro,
        mencion_obligatoria=mencion_obligatoria,
        destinatario_externo=destinatario_externo,
        desde_ultima_actividad=a.desde_ultima_actividad,
        workers=a.workers,
        verbose=a.verbose,
    )

    if a.json:
        print(json.dumps(filas, ensure_ascii=False, indent=2))
    elif a.resumen:
        print(resumen(filas, a.resumen_chars))
    else:
        print(f"{len(filas)} hilos relevantes")
        for f in filas:
            marca = " [raíz fuera de rango]" if f["fecha_raiz_fuera_de_rango"] else ""
            print(
                f"  {f['fecha']} · {f['n_respuestas']:>3} resp · "
                f"últ. {f['ultima_actividad']} · {f['titulo'][:70]}{marca}"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
