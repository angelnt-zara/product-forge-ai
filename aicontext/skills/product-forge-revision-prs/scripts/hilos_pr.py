#!/usr/bin/env python3
"""Hilos de Teams que piden revisión de PR al squad Product Forge.

Lee SOLO tres canales (SQUAD Product Forge, PRs, PACMAN Contributors) con
`product-forge-incidencias/scripts/extract_channel.py` y aplica las reglas de
negocio acordadas:

  1. El hilo menciona a ProductForge / SQUAD Product Forge / PACMAN Contributors
     (en el raíz o en un mensaje del propio autor del hilo).
  2. El hilo enlaza al menos una PR de GitHub que sigue ABIERTA.
  3. El autor del hilo no se filtra por defecto. Opcionalmente, --autor-hilo
     permite incluir solo hilos iniciados por miembros del squad o por externos.
  4. Si TODAS las PR abiertas del hilo están aprobadas (reviewDecision=APPROVED),
     el hilo solo se incluye si nadie del squad ha respondido en él.
  5. Solo cuentan las PR de repos de los que el squad es responsable
     (REPOS_PROPIOS). Las de otros repos (p. ej. mic-gridstorefront) se ignoran,
     salvo con --todos-los-repos.

Uso:
    python3 hilos_pr.py <desde_iso> [--salida DIR] [--json] [--todos-los-repos]
        [--autor-hilo equipo|externo]

Solo lectura. Requiere `az login` (Teams) y `gh auth` (GitHub).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

AQUI = Path(__file__).resolve().parent
EXTRACT = AQUI.parent.parent / "product-forge-incidencias" / "scripts" / "extract_channel.py"

TEAM = "1301738f-827e-48ec-8770-3f0922c1c295"
CANALES = [
    ("SQUAD Product Forge", "19:c2d93e0c05834c5f885f7ebbb2a82da8@thread.tacv2"),
    ("PRs", "19:55a6454dfbbb4f8a917cee1c70c35d55@thread.tacv2"),
    ("PACMAN Contributors", "19:TFiV3Qv4kALmUMHeZJxzjdivoSYvaQ64PtQ0hPlG0tM1@thread.tacv2"),
]
EXTRA_SQUAD = ["Elias Ferreiro Borreiros"]
# Repos de los que el squad es responsable y en los que debe revisar PR.
REPOS_PROPIOS = {"mic-productstorefront", "app-ecommhub", "app-pacman", "mic-pacmanproducts"}
MENCION = re.compile(r"product\s*forge|pacman contributors", re.I)
PR_URL = re.compile(r"https://github\.com/inditex/([\w.-]+)/pull/(\d+)")


def norm(s: str) -> set[str]:
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return {t for t in re.findall(r"[a-z]+", s) if len(t) > 2}


def miembros_squad() -> list[str]:
    adoc = subprocess.run(
        ["gh", "api", "repos/inditex/doc-pacman/contents/docs/src/modules/equipo/pages/team.adoc",
         "-H", "Accept: application/vnd.github.raw"],
        capture_output=True, text=True, check=True).stdout
    sec = adoc.split("== ProductForge", 1)[1].split("\n== ", 1)[0]
    nombres = [m.group(1).strip() for m in re.finditer(r"^\|([^|\n]+)\|", sec, re.M)
               if m.group(1).strip() not in ("Persona", "—")]
    return nombres + EXTRA_SQUAD


def es_squad(nombre: str, squad: list[set[str]]) -> bool:
    t = norm(nombre)
    return any(len(t & m) >= 2 for m in squad)


def leer_canal(item):
    nombre, canal = item
    r = subprocess.run([sys.executable, str(EXTRACT), TEAM, canal, ARGS.desde, "--sin-filtro", "--json"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return nombre, None, r.stderr[-300:]
    return nombre, json.loads(r.stdout), ""


def estado_pr(par):
    repo, n = par
    r = subprocess.run(["gh", "pr", "view", n, "-R", f"inditex/{repo}", "--json",
                        "state,author,title,reviewDecision,isDraft,url"], capture_output=True, text=True)
    if r.returncode != 0:
        return par, None
    d = json.loads(r.stdout)
    d["autor_gh"] = d.pop("author", {}).get("login")
    return par, d


def main():
    squad_nombres = miembros_squad()
    squad = [norm(n) for n in squad_nombres]
    with ThreadPoolExecutor(3) as ex:
        canales = list(ex.map(leer_canal, CANALES))
    limitaciones = [f"{n}: no se pudo leer ({e})" for n, d, e in canales if d is None]

    candidatos = []
    for nombre, hilos, _ in canales:
        for h in hilos or []:
            if h["autor"] == "(bot)":
                continue
            autor_es_squad = h.get("autor_raiz_es_squad") or es_squad(h["autor"], squad)
            if ARGS.autor_hilo == "equipo" and not autor_es_squad:
                continue
            if ARGS.autor_hilo == "externo" and autor_es_squad:
                continue
            textos = [h["texto_raiz"]] + [r["texto"] for r in h["respuestas"] if r["autor"] == h["autor"]]
            mencion = bool(h.get("menciones_squad")) or any(MENCION.search(t) for t in textos)
            todo = h["texto_raiz"] + " ".join(r["texto"] for r in h["respuestas"])
            prs = sorted(set(PR_URL.findall(todo)))
            if not ARGS.todos_los_repos:
                prs = [(r, n) for r, n in prs if r in REPOS_PROPIOS]
            if mencion and prs:
                candidatos.append((nombre, h, prs))

    pares = sorted({p for _, _, prs in candidatos for p in prs})
    with ThreadPoolExecutor(8) as ex:
        estados = dict(ex.map(estado_pr, pares))

    salida, descartados = [], []
    for canal, h, prs in candidatos:
        abiertas = [{"repo": r, "numero": int(n), **estados[(r, n)]} for r, n in prs
                    if estados.get((r, n)) and estados[(r, n)]["state"] == "OPEN"]
        sin_leer = [f"{r}#{n}" for r, n in prs if not estados.get((r, n))]
        if sin_leer:
            limitaciones.append(f"hilo {h['id']}: PR sin estado ({', '.join(sin_leer)})")
        if not abiertas:
            continue
        resp_squad = [r["autor"] for r in h["respuestas"] if es_squad(r["autor"], squad)]
        todas_aprobadas = all(p["reviewDecision"] == "APPROVED" for p in abiertas)
        item = {"canal": canal, "id": h["id"], "url": h["webUrl"], "fecha": h["fecha"], "autor": h["autor"],
                "pr_abiertas": [{"url": p["url"], "titulo": p["title"], "autor_gh": p["autor_gh"],
                                 "borrador": p["isDraft"], "review": p["reviewDecision"]} for p in abiertas],
                "respuestas": h["n_respuestas"], "respuestas_squad": resp_squad,
                "ultima_actividad": h.get("ultima_actividad"),
                "texto": h["texto_raiz"][:400]}
        if todas_aprobadas and resp_squad:
            item["motivo_descarte"] = "PR aprobadas y el squad ya respondió en el hilo"
            descartados.append(item)
        else:
            salida.append(item)

    res = {"desde": ARGS.desde, "squad": squad_nombres, "hilos": salida, "descartados": descartados,
           "limitaciones": limitaciones}
    if ARGS.salida:
        Path(ARGS.salida).mkdir(parents=True, exist_ok=True)
        (Path(ARGS.salida) / "hilos_pr.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    if ARGS.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return
    print(f"# Hilos que piden revisión de PR (desde {ARGS.desde}): {len(salida)}")
    for i in salida:
        print(f"\n- [{i['canal']}] {i['autor']} · {i['fecha']} · {i['respuestas']} resp. "
              f"({len(i['respuestas_squad'])} del squad)\n  {i['url']}")
        for p in i["pr_abiertas"]:
            print(f"  PR {p['url']} · {p['review'] or 'sin revisión'}{' · borrador' if p['borrador'] else ''} · {p['autor_gh']}")
    if descartados:
        print(f"\n# Descartados por regla de aprobación+respuesta: {len(descartados)}")
        for i in descartados:
            print(f"- {i['autor']} · {i['url']}")
    for l in limitaciones:
        print(f"LIMITACIÓN: {l}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("desde")
    ap.add_argument("--salida")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--todos-los-repos", action="store_true",
                    help="no filtrar por REPOS_PROPIOS (incluye PR de repos de otros squads)")
    ap.add_argument("--autor-hilo", choices=("equipo", "externo"),
                    help="filtra por autor del hilo de Teams; por defecto incluye ambos")
    ARGS = ap.parse_args()
    main()
