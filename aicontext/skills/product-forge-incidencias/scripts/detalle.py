#!/usr/bin/env python3
"""Proyección local de hilos concretos, SIN volver a llamar a Teams.

Segunda mitad del flujo de lectura en una sola pasada: `barrido.py` ya dejó el
índice y los JSON por canal en disco; aquí solo se relee lo que el agente ha
marcado como candidato tras leer `indice.txt`.

Motivo: en el informe del 18/10-04/11 se leyeron 550 KB (JSON completo + un
digest intermedio + relectura de ~30 hilos) para acabar clasificando 26 KB de
texto útil. Con este helper el agente lee el índice (13 KB), decide, y pide solo
los candidatos.

Uso:
    python3 detalle.py <dir_salida> <id> [<id> ...]
    python3 detalle.py <dir_salida> --json <id> [<id> ...]
    python3 detalle.py <dir_salida> --canal 4 <id> [<id> ...]
    python3 detalle.py <dir_salida> --listar                 # ids del índice

Una SOLA invocación con todos los candidatos: decidirlos tras leer `indice.txt`
y pasarlos de golpe. Antes se hacía en 4 tandas según se iban descubriendo, y
eso son 3 vueltas de modelo de más.

Opciones:
    --canal N          limita la búsqueda a ese canal (más rápido)
    --incluir-omitidos incluye hilos de la lista compartida (solo auditoría)
    --json             proyecta solo los campos de clasificación y salida
    --max-resp N       solo las N respuestas MÁS RECIENTES de cada hilo
    --chars N          trunca cada respuesta a N caracteres (0 = íntegra)
    --root-chars N     limita raíces con respuestas; raíces sin respuestas quedan íntegras
    --completas        no aplica el recorte automático de hilos largos

Los ids son los de la primera columna de `indice.txt`. Se aceptan separados por
espacios, comas o dentro de un único argumento entrecomillado
(`"1793 1794"`, `1793,1794`): antes, un argumento con varios ids se trataba como
un id único, no se encontraba y el comando salía con 0 bytes de detalle, que es
indistinguible de «no hay nada que leer» y lleva a clasificar a ciegas.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from hilos_omitidos import es_omitido

AQUI = Path(__file__).resolve().parent

# Hilos largos: por encima de este número de respuestas se leen solo las N más
# recientes. Medido en el informe del 18/10-04/11: 5 hilos concentraban 130 KB
# de los 430 KB del JSON, y los 3 que se abrieron completos (67 KB) se
# resolvían igual con las 12 últimas respuestas (8,7 KB, -87 %). El estado de un
# hilo lo decide su cola, no su cabecera.
UMBRAL_LARGO = 20
MAX_RESP_LARGO = 12


def normaliza_ids(brutos: list[str]) -> list[str]:
    """Acepta ids separados por espacios o comas, también dentro de un argumento.

    Sin esto, `detalle.py <dir> "1793 1794"` buscaba un id llamado «1793 1794»,
    no lo encontraba y devolvía 0 bytes: un fallo silencioso que parece «no hay
    detalle». Se conserva el orden de aparición y se quitan duplicados.
    """
    vistos: dict[str, None] = {}
    for bruto in brutos:
        for trozo in re.split(r"[\s,;]+", bruto or ""):
            if trozo:
                vistos.setdefault(trozo, None)
    return list(vistos)


def cargar(
    dir_salida: Path, canal: int | None = None, incluir_omitidos: bool = False
) -> dict[str, dict]:
    """id -> fila de hilo, leyendo los JSON que dejó el barrido."""
    por_id: dict[str, dict] = {}
    patron = f"canal_{canal:02d}.json" if canal else "canal_*.json"
    for fichero in sorted(dir_salida.glob(patron)):
        try:
            datos = json.loads(fichero.read_text(encoding="utf-8"))
        except Exception as exc:  # JSON a medias por un barrido interrumpido
            print(f"aviso: {fichero.name} ilegible ({exc})", file=sys.stderr)
            continue
        for h in datos.get("hilos") or []:
            if es_omitido(h) and not incluir_omitidos:
                continue
            h["_canal"] = datos.get("canal")
            h["_canal_nombre"] = datos.get("nombre")
            por_id[h["id"]] = h
    return por_id


def seleccionar_respuestas(
    respuestas: list[dict], max_resp: int, completas: bool
) -> tuple[list[dict], bool]:
    """Return the requested tail of replies and whether the thread was clipped."""
    tope = max_resp
    if not tope and not completas and len(respuestas) > UMBRAL_LARGO:
        tope = MAX_RESP_LARGO
    seleccionadas = respuestas[-tope:] if tope else respuestas
    return seleccionadas, len(seleccionadas) < len(respuestas)


def fragmentar_texto(texto: str, limite: int) -> list[str]:
    """Split long text into bounded chunks so JSON projections stay readable."""
    if not texto:
        return []
    return [texto[inicio : inicio + limite] for inicio in range(0, len(texto), limite)]


def compactar_hilo(
    hilo: dict,
    *,
    max_resp: int = 0,
    chars: int = 0,
    root_chars: int = 0,
    completas: bool = False,
) -> dict:
    """Project a thread to the fields needed for classification and reporting."""
    respuestas_originales = hilo.get("respuestas") or []
    respuestas, respuestas_anteriores_omitidas = seleccionar_respuestas(
        respuestas_originales, max_resp, completas
    )
    respuestas_proyectadas = []
    for respuesta in respuestas:
        texto = respuesta.get("texto") or ""
        texto_truncado = bool(chars and len(texto) > chars)
        if texto_truncado:
            texto = texto[:chars].rstrip() + "…"
        respuestas_proyectadas.append(
            {
                "fecha": respuesta.get("fecha"),
                "autor": respuesta.get("autor"),
                "texto": texto,
                "texto_truncado": texto_truncado,
            }
        )

    texto_raiz = hilo.get("texto_raiz") or "(sin texto)"
    raiz_truncada = bool(
        root_chars and respuestas_originales and len(texto_raiz) > root_chars
    )
    if raiz_truncada:
        texto_raiz = texto_raiz[:root_chars].rstrip() + "…"

    urls_producto = hilo.get("urls_producto") or []
    max_urls = 3
    tamano_fragmento = chars or 1200
    urls_producto_proyectadas = []
    urls_producto_truncadas = 0
    for url in urls_producto[:max_urls]:
        truncada = len(url) > tamano_fragmento
        urls_producto_truncadas += int(truncada)
        urls_producto_proyectadas.append(
            url[:tamano_fragmento].rstrip() + "…" if truncada else url
        )
    return {
        "id": hilo.get("id"),
        "canal": hilo.get("_canal"),
        "canal_nombre": hilo.get("_canal_nombre"),
        "fecha": hilo.get("fecha"),
        "autor": hilo.get("autor"),
        "titulo": hilo.get("titulo"),
        "webUrl": hilo.get("webUrl"),
        "n_respuestas": hilo.get("n_respuestas", 0),
        "menciones_squad": hilo.get("menciones_squad") or [],
        "menciones_otras": hilo.get("menciones_otras") or [],
        "reclama_a_otro": bool(hilo.get("reclama_a_otro")),
        "urls_producto": urls_producto_proyectadas,
        "urls_producto_count": len(urls_producto),
        "urls_producto_omitidas": max(0, len(urls_producto) - max_urls),
        "urls_producto_truncadas": urls_producto_truncadas,
        "texto_raiz_partes": fragmentar_texto(texto_raiz, tamano_fragmento),
        "texto_raiz_truncado": raiz_truncada,
        "respuestas": respuestas_proyectadas,
        "respuestas_anteriores_omitidas": respuestas_anteriores_omitidas,
    }


def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    # `parse_intermixed_args` permite que las opciones vayan mezcladas con los ids
    # (`detalle.py <dir> --chars 500 <id>`), que es el orden natural al componer el
    # comando. Con `parse_args`, argparse tomaba `--chars` como un id más y abortaba
    # con "unrecognized arguments"; con `parse_known_args` seguía fallando porque
    # el primer posicional ya cerraba la lista.
    p.add_argument("salida", help="directorio que dejó barrido.py")
    p.add_argument("ids", nargs="*", help="ids de hilo (1ª columna de indice.txt)")
    p.add_argument("--canal", type=int, default=None)
    p.add_argument(
        "--incluir-omitidos",
        action="store_true",
        help="incluye hilos suprimidos localmente (solo para auditoría)",
    )
    p.add_argument("--max-resp", type=int, default=0)
    p.add_argument("--chars", type=int, default=0)
    p.add_argument(
        "--root-chars",
        type=int,
        default=0,
        help="trunca raíces largas con respuestas; conserva íntegras las raíces sin respuesta",
    )
    p.add_argument(
        "--json",
        action="store_true",
        help="devuelve una proyección compacta para el snapshot de la daily",
    )
    p.add_argument(
        "--completas",
        action="store_true",
        help=f"no recorta automáticamente los hilos de más de {UMBRAL_LARGO} respuestas",
    )
    p.add_argument("--listar", action="store_true", help="lista los ids disponibles")
    a = p.parse_intermixed_args()
    if a.max_resp < 0 or a.chars < 0 or a.root_chars < 0:
        p.error("max-resp, chars y root-chars deben ser valores no negativos")
    if a.root_chars and not a.json:
        p.error("root-chars solo se puede usar con --json")

    salida = Path(a.salida)
    if not salida.is_dir():
        sys.exit(f"no existe el directorio: {salida}")

    por_id = cargar(salida, a.canal, a.incluir_omitidos)

    if a.listar:
        for i, h in sorted(por_id.items(), key=lambda kv: kv[1]["fecha"]):
            print(f"{i} | c{h['_canal']:02d} | {h['fecha']} | {h['titulo'][:80]}")
        return 0

    ids = normaliza_ids(a.ids)
    if not ids:
        sys.exit("indica al menos un id (o usa --listar)")

    faltan = [i for i in ids if i not in por_id]
    if a.json:
        print(
            json.dumps(
                {
                    "requested_ids": ids,
                    "missing_ids": faltan,
                    "threads": [
                        compactar_hilo(
                            por_id[i],
                            max_resp=a.max_resp,
                            chars=a.chars,
                            root_chars=a.root_chars,
                            completas=a.completas,
                        )
                        for i in ids
                        if i in por_id
                    ],
                },
                ensure_ascii=False,
                indent=1,
            )
        )
        if faltan:
            print(
                f"aviso: {len(faltan)} id(s) no encontrados en {salida}: {', '.join(faltan)}",
                file=sys.stderr,
            )
            return 1
        return 0

    for i in ids:
        h = por_id.get(i)
        if h is None:
            continue
        print(
            f"\n### {i} · canal {h['_canal']:02d} {h['_canal_nombre']} · "
            f"{h['fecha']} · {h['autor']} · {h['n_respuestas']} respuestas"
        )
        print(f"TÍTULO: {h['titulo']}")
        print(f"WEBURL: {h['webUrl']}")
        print(f"MENCIONES_SQUAD: {', '.join(h.get('menciones_squad') or []) or '-'}")
        print(f"MENCIONES_OTRAS: {', '.join(h.get('menciones_otras') or []) or '-'}")
        print(f"RECLAMA_A_OTRO: {'SÍ' if h.get('reclama_a_otro') else 'no'}")
        print(f"URLS_PRODUCTO: {'; '.join(h.get('urls_producto') or []) or '-'}")
        # El cuerpo del raíz debe mostrarse siempre: en un hilo sin respuestas es
        # el único contenido disponible, y quien lo abrió puede estar pidiendo a
        # OTRO equipo que revise lo suyo, lo que no es trabajo de este squad.
        print(f"RAÍZ: {h.get('texto_raiz') or '(sin texto)'}")
        respuestas = h.get("respuestas") or []
        resp, respuestas_recortadas = seleccionar_respuestas(
            respuestas, a.max_resp, a.completas
        )
        if respuestas_recortadas and not a.max_resp and not a.completas:
            print(
                f"AVISO: hilo largo ({len(respuestas)} respuestas), se muestran las "
                f"{MAX_RESP_LARGO} más recientes. Usa --completas o --max-resp N "
                f"para verlo entero."
            )
        for r in resp:
            t = r.get("texto") or ""
            if a.chars and len(t) > a.chars:
                t = t[: a.chars].rstrip() + "…"
            print(f"  - {r['fecha']} {r['autor']}: {t}")

    if faltan:
        print(
            f"\naviso: {len(faltan)} id(s) no encontrados en {salida}: {', '.join(faltan)}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
