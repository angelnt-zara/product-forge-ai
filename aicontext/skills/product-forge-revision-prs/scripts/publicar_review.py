#!/usr/bin/env python3
"""Publica una review en GitHub con comentarios en línea.

Lee un JSON con la review y la envía con `gh api` como una única review:

    {
      "event": "COMMENT" | "REQUEST_CHANGES" | "APPROVE",
      "body": "<resumen de la review en Markdown>",
      "comments": [ {"path": "ruta/Fichero.java", "line": 123, "body": "..."} ]
    }

Uso:
    python3 publicar_review.py <url_pr> <review.json> [--dry-run] [--autorizado-aprobar]

Reglas:
  - `COMMENT`: hallazgos no bloqueantes (no impide el merge).
  - `REQUEST_CHANGES`: hallazgos bloqueantes o preocupantes (🔴, o 🟡 que el usuario considera preocupante).
  - La autorización para publicar `COMMENT` o `REQUEST_CHANGES` la determina el flujo llamante;
    los flujos desatendidos pueden publicarlas sin confirmación por ejecución.
  - `APPROVE`: solo con `--autorizado-aprobar`, que requiere autorización explícita del usuario
    para aprobar esa PR concreta.
  - El `body` debe indicar que lo genera un agente (se exige «IA» o «agente»); por convención va como última línea, en cursiva.
  - Los comentarios van sobre líneas del diff (lado nuevo, RIGHT). Si una línea no está en el diff,
    GitHub rechaza la review: pásalo al `body` en vez de a `comments`.
  - `--dry-run` imprime la petición sin enviarla.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys

EVENTOS = {"COMMENT", "REQUEST_CHANGES", "APPROVE"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("review")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--autorizado-aprobar", action="store_true")
    a = ap.parse_args()

    m = re.match(r"https://github\.com/([\w.-]+)/([\w.-]+)/pull/(\d+)", a.url)
    if not m:
        sys.exit("URL de PR no válida")
    org, repo, n = m.groups()
    rev = json.load(open(a.review))

    event = rev.get("event")
    if event not in EVENTOS:
        sys.exit(f"event debe ser uno de {sorted(EVENTOS)}")
    if event == "APPROVE" and not a.autorizado_aprobar:
        sys.exit("APPROVE exige --autorizado-aprobar (autorización explícita del usuario para esta PR)")
    body = (rev.get("body") or "").strip()
    if not re.search(r"\bIA\b|agente", body, re.I):
        sys.exit("El body debe indicar que lo genera un agente de IA")
    comments = rev.get("comments") or []
    for c in comments:
        if not all(k in c for k in ("path", "line", "body")):
            sys.exit(f"Comentario inválido (faltan path/line/body): {c}")
    payload = {
        "event": event,
        "body": body,
        "comments": [{"path": c["path"], "line": int(c["line"]), "side": "RIGHT", "body": c["body"]} for c in comments],
    }
    if a.dry_run:
        print(f"[dry-run] POST repos/{org}/{repo}/pulls/{n}/reviews")
        print(json.dumps(payload, ensure_ascii=False, indent=1))
        return
    r = subprocess.run(["gh", "api", f"repos/{org}/{repo}/pulls/{n}/reviews", "--input", "-"],
                       input=json.dumps(payload), capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"gh api falló: {r.stderr[:500]}")
    print(f"✓ Review {event} publicada: {json.loads(r.stdout).get('html_url')}")


if __name__ == "__main__":
    main()
