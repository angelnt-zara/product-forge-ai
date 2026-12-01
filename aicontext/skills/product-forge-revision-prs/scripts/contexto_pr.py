#!/usr/bin/env python3
"""Reúne el contexto de una PR para revisarla (solo lectura).

Deja en <salida>/ :
  pr.json              título, cuerpo, autor, estado, ramas, ficheros, revisiones, comentarios, checks
  pr.diff              diff completo
  instrucciones/       AGENTS.md, .github/copilot-instructions.md, .github/instructions/*.md, CLAUDE.md (los que existan)
  repo/                clon superficial y disperso del repo en la rama base (--sin-clon para omitirlo)
  resumen.txt          lo que ha encontrado y lo que falta (claves Jira, instrucciones ausentes...)

Uso:
    python3 contexto_pr.py <url_pr> <salida> [--sin-clon]

El Jira NO lo lee este script: la clave se imprime y el agente la consulta con el MCP de Jira.
"""
from __future__ import annotations

import argparse
import json
import posixpath
import re
import subprocess
import sys
from pathlib import Path


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def gh_raw(repo, path, ref=None):
    url = f"repos/{repo}/contents/{path}" + (f"?ref={ref}" if ref else "")
    r = run(["gh", "api", url, "-H", "Accept: application/vnd.github.raw"])
    return r.stdout if r.returncode == 0 else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("salida")
    ap.add_argument("--sin-clon", action="store_true")
    a = ap.parse_args()

    m = re.match(r"https://github\.com/([\w.-]+)/([\w.-]+)/pull/(\d+)", a.url)
    if not m:
        sys.exit("URL de PR no válida")
    org, repo, n = m.groups()
    full = f"{org}/{repo}"
    out = Path(a.salida)
    (out / "instrucciones").mkdir(parents=True, exist_ok=True)
    resumen = []

    campos = ("title,body,author,state,isDraft,baseRefName,headRefName,files,additions,deletions,changedFiles,"
              "commits,reviews,comments,labels,statusCheckRollup,mergedAt,reviewDecision")
    r = run(["gh", "pr", "view", n, "-R", full, "--json", campos])
    if r.returncode != 0:
        sys.exit(f"gh pr view falló: {r.stderr[:300]}")
    pr = json.loads(r.stdout)
    (out / "pr.json").write_text(json.dumps(pr, ensure_ascii=False, indent=1))
    d = run(["gh", "pr", "diff", n, "-R", full])
    (out / "pr.diff").write_text(d.stdout)
    if d.returncode != 0 or not d.stdout:
        resumen.append(f"LIMITACIÓN: diff no disponible ({d.stderr[:200]})")
    base = pr["baseRefName"]

    # El diff real manda: la descripción (a menudo generada por un bot) puede estar desfasada tras merges de develop.
    dn = run(["gh", "pr", "diff", n, "-R", full, "--name-only"])
    if dn.returncode == 0:
        reales = dn.stdout.split()
        resumen.append(f"Ficheros del diff real ({len(reales)}): " + ", ".join(reales))
        citados = set(re.findall(r"`([\w./-]+\.\w+)`", pr["body"] or "")) | set(
            re.findall(r"`code/[\u200b\w./-]+`", pr["body"] or ""))
        citados = {c.strip("`").replace("\u200b", "") for c in citados}
        ausentes = sorted(c for c in citados if "/" in c and not any(r.endswith(c) or c.endswith(r) for r in reales))
        if ausentes:
            resumen.append("AVISO: la descripción cita ficheros que NO están en el diff actual (descripción desfasada o cambio ya en la rama base): "
                           + ", ".join(ausentes))

    resumen.append(f"PR {a.url}\n{pr['title']} · {pr['state']}{' (borrador)' if pr['isDraft'] else ''} · "
                   f"{pr['baseRefName']} <- {pr['headRefName']} · +{pr['additions']}/-{pr['deletions']} · "
                   f"{pr['changedFiles']} ficheros · reviewDecision={pr['reviewDecision']}")
    resumen.append(f"Diff: {len(d.stdout.splitlines())} líneas")

    claves = sorted(set(re.findall(r"\b[A-Z][A-Z0-9]+-\d+\b", " ".join([pr["title"], pr["body"] or "", pr["headRefName"]]))))
    resumen.append("Claves Jira detectadas: " + (", ".join(claves) if claves else "NINGUNA (señalarlo en la revisión)"))

    candidatos = ["AGENTS.md", "CLAUDE.md", ".github/copilot-instructions.md"]
    lst = run(["gh", "api", f"repos/{full}/contents/.github/instructions?ref={base}", "--jq", ".[].name"])
    if lst.returncode == 0:
        candidatos += [f".github/instructions/{x}" for x in lst.stdout.split() if x.endswith(".md")]
    for c in candidatos:
        txt = gh_raw(full, c, base)
        if txt is None:
            resumen.append(f"Instrucciones: {c} NO existe")
            continue
        (out / "instrucciones" / c.replace("/", "__")).write_text(txt)
        resumen.append(f"Instrucciones: {c} ({len(txt.splitlines())} líneas)")
        # documentos enlazados desde AGENTS/copilot (p. ej. CODING-CONVENTIONS.md, CONTRIBUTING.md)
        for ref in sorted(set(re.findall(r"\]\((?!http)([\w./-]+\.md)\)", txt))):
            p = posixpath.normpath(posixpath.join(posixpath.dirname(c), ref))
            if p.startswith("..") or p == c or p in candidatos:
                continue
            dest = out / "instrucciones" / p.replace("/", "__")
            if dest.exists():
                continue
            sub = gh_raw(full, p, base)
            if sub:
                dest.write_text(sub)
                resumen.append(f"  enlazado: {p} ({len(sub.splitlines())} líneas)")

    if not a.sin_clon:
        tops = sorted({f["path"].split("/")[0] for f in pr["files"] if "/" in f["path"]} | {"paas", "docs"})
        dest = out / "repo"
        if not dest.exists():
            c = run(["gh", "repo", "clone", full, str(dest), "--", "--depth", "1", "--branch", base,
                     "--filter=blob:none", "--sparse", "-q"])
            if c.returncode == 0:
                run(["git", "-C", str(dest), "sparse-checkout", "set", *tops])
                resumen.append(f"Clon disperso en {dest} (rama {base}, directorios: {', '.join(tops)})")
                if pr["state"] == "MERGED":
                    resumen.append("AVISO: la PR ya está mergeada; el clon incluye ya el cambio. Para ver el estado previo usar el diff.")
            else:
                resumen.append(f"LIMITACIÓN: clon fallido ({c.stderr[:200]})")

    (out / "resumen.txt").write_text("\n".join(resumen))
    print("\n".join(resumen))


if __name__ == "__main__":
    main()
