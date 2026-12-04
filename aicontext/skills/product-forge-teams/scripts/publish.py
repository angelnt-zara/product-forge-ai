#!/usr/bin/env python3
"""Publica en Teams con el formato correcto (aviso de IA, negrita, cursiva, código).

Existe porque el conversor Markdown->HTML del paquete compartido
(`teams.util.text.markdown_to_html`) **no** soporta cursiva (`*x*`) ni code spans
(`` `x` ``): los deja literales, y el mensaje publicado muestra los asteriscos y
las comillas invertidas. Además el CLI `teams` no tiene comando para publicar un
mensaje **raíz** de canal (solo `channel reply`, que responde a un hilo existente),
así que sin este script hay que escribir a mano `app.graph._client.post(...)`.

Uso:
    # Hilo nuevo en un canal (mensaje raíz, con asunto)
    python3 publish.py root --team <TEAM> --channel <CH> --subject "<titulo>" \\
        --message-file msg.md [--dry-run]

    # Respuesta en un hilo existente
    python3 publish.py reply --team <TEAM> --channel <CH> --thread <ID> \\
        --message-file msg.md [--dry-run]

    # Chat (grupo o notas personales)
    python3 publish.py chat --chat <CHAT_ID> --message-file msg.md [--dry-run]

Opciones:
    --message-file <ruta>  fichero con el texto en Markdown (recomendado: evita
                           problemas de escapado en la shell)
    --message <texto>      alternativa a --message-file
    --subject <texto>      asunto del hilo (obligatorio en `root`, 10-15 palabras)
    --html                 el texto ya es HTML y se envía tal cual
    --mention-tag <tag>    menciona una etiqueta de Teams (repetible). El texto debe
                           contener `@<tag>` (p. ej. `@ProductForge`); se sustituye por la
                           mención real y notifica a los miembros de la etiqueta. Solo en
                           canales (`root` y `reply`). Etiquetas conocidas: ver ETIQUETAS.
    --dry-run              imprime el HTML resultante (y las menciones) sin publicar
    --yes                  no pide confirmación interactiva

Soporta: **negrita**, *cursiva*, `código`, listas `- item`, listas numeradas
`N. item` (el primer número fija el inicio: <ol start="N">), enlaces
[texto](url), URLs sueltas y párrafos separados por línea en blanco.
"""
from __future__ import annotations

import argparse
import html as html_lib
import re
import sys
from pathlib import Path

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

from teams.app import create_app  # noqa: E402
from teams.config import GRAPH_BETA  # noqa: E402

AVISO_IA = "🤖 Mensaje generado con IA"

# Etiquetas de Teams del equipo «SQUAD Product Forge» que se pueden mencionar con
# `--mention-tag`. El id es el de la etiqueta en Graph (sale del campo `mentions[].mentioned.tag.id`
# de los mensajes del canal); solo vale en el team 1301738f-827e-48ec-8770-3f0922c1c295.
ETIQUETAS = {
    "ProductForge": "YzhlOGJkYjYtOGU3Yy00MWQ1LWJjNDEtMzdmZmYzYzMzYjc1IyMxMzAxNzM4Zi04MjdlLTQ4ZWMtODc3MC0zZjA5MjJjMWMyOTUjI3QxaURyUFYweQ==",
}

# Marcadores internos para proteger el código inline del resto de conversiones.
_CODE_OPEN, _CODE_CLOSE = "\x00CODE\x00", "\x00/CODE\x00"


def _inline(texto: str) -> str:
    """Convierte los elementos inline de Markdown a HTML de Teams.

    El orden importa: el código inline se extrae primero (para que su contenido
    no se interprete como negrita/cursiva), luego enlaces, luego negrita y
    finalmente cursiva.
    """
    text = texto
    # 0) Escapar el texto de origen ANTES de generar etiquetas: si el mensaje
    #    trae `&`, `<` o `>`, sin esto romperían el HTML de Teams.
    text = html_lib.escape(text, quote=False)
    # 1) Código inline: `x` -> <code>x</code> (se protege con marcadores).
    text = re.sub(r"`([^`]+)`", _CODE_OPEN + r"\1" + _CODE_CLOSE, text)

    # 2) Enlaces [texto](url) antes que las URLs sueltas.
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)

    # 3) Negrita **x** (antes que cursiva, si no `**x**` se parte).
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)

    # 4) Cursiva *x*: no debe tocar los asteriscos ya consumidos por la negrita
    #    ni los que formen parte de una URL. Se exige que no haya `*` dentro.
    text = re.sub(r"(?<![\w*])\*([^*\n]+?)\*(?![\w*])", r"<i>\1</i>", text)

    # 5) URLs sueltas (sin tocar las que ya están en href="").
    text = re.sub(
        r'(?<!href=")(?<!">)(https?://[^\s<>"]+)',
        r'<a href="\1">\1</a>',
        text,
    )

    # 6) Restaurar el código inline.
    text = text.replace(_CODE_OPEN, "<code>").replace(_CODE_CLOSE, "</code>")
    return text


def markdown_to_teams_html(texto: str) -> str:
    """Convierte Markdown a HTML compatible con Teams.

    A diferencia de `teams.util.text.markdown_to_html`, soporta cursiva y código
    inline, que es justo lo que faltaba y provocaba que el aviso de IA saliera
    con asteriscos literales y los identificadores con backticks visibles.
    """
    if re.search(r"<(p|ul|ol|li|br|b|i|a|code|h[1-6])\b", texto, re.I):
        return texto  # ya es HTML

    partes: list[str] = []
    parrafo: list[str] = []
    en_lista: str | None = None  # "ul" | "ol" | None

    def cerrar_lista() -> None:
        nonlocal en_lista
        if en_lista:
            partes.append(f"</{en_lista}>")
            en_lista = None

    def cerrar_parrafo() -> None:
        if parrafo:
            partes.append(f"<p>{_inline(' '.join(parrafo))}</p>")
            parrafo.clear()

    for linea in texto.split("\n"):
        s = linea.strip()

        numerado = re.match(r"^(\d+)[.)]\s+(.+)$", s)
        if numerado:
            cerrar_parrafo()
            if en_lista != "ol":
                cerrar_lista()
                partes.append(f'<ol start="{int(numerado.group(1))}">')
                en_lista = "ol"
            partes.append(f"<li>{_inline(numerado.group(2))}</li>")
            continue

        vinyeta = re.match(r"^[-*+]\s+(.+)$", s)
        if vinyeta:
            cerrar_parrafo()
            if en_lista != "ul":
                cerrar_lista()
                partes.append("<ul>")
                en_lista = "ul"
            partes.append(f"<li>{_inline(vinyeta.group(1))}</li>")
            continue

        cerrar_lista()

        if not s:
            cerrar_parrafo()
            continue

        parrafo.append(s)

    cerrar_lista()
    cerrar_parrafo()

    return "\n".join(partes)


def _cliente_graph(app):
    """Cliente HTTP autenticado de Graph del paquete compartido.

    El atributo es privado y ha cambiado entre versiones del paquete: `_client`
    (OAuth device code, actual) y `_az` (versión antigua con `az`). Se prueban en
    ese orden en lugar de romperse con AttributeError.
    """
    for nombre in ("_client", "_az"):
        cliente = getattr(app.graph, nombre, None)
        if cliente is not None and hasattr(cliente, "post"):
            return cliente
    raise SystemExit(
        "No encuentro el cliente HTTP de Graph en el paquete `teams` compartido "
        "(se esperaba `app.graph._client` o `app.graph._az`). Revisa la versión del paquete."
    )


def _validar_entrada(texto: str) -> None:
    """Comprueba que el aviso de IA es la última línea del mensaje.

    La cursiva va sobre el texto y no sobre el emoji: `🤖 *Mensaje generado con IA*`.
    Se ignoran los asteriscos al comparar.
    """
    lineas = [l.replace("*", "").strip() for l in texto.split("\n") if l.strip()]
    if AVISO_IA not in "\n".join(lineas):
        sys.exit(
            "ERROR: falta el aviso de IA. Todo mensaje debe terminar con "
            f"'🤖 *{AVISO_IA[2:]}*' (cursiva solo en el texto)."
        )
    if AVISO_IA not in lineas[-1]:
        sys.exit("ERROR: el aviso de IA debe ser la última línea del mensaje.")


def _validar_salida(html: str) -> None:
    """Comprueba que la conversión no dejó Markdown sin procesar.

    Un backtick o un asterisco de énfasis en el HTML final significa que el
    mensaje se publicaría con la sintaxis a la vista, que es justo el fallo que
    este script evita.
    """
    problemas = []
    if "`" in html:
        problemas.append("backticks (código inline sin convertir)")
    if re.search(r"\*\*\S", html) or re.search(r"\S\*\*", html):
        problemas.append("negritas sin convertir (**)")
    if problemas:
        sys.exit(
            "ERROR: la conversión dejó sintaxis Markdown a la vista: "
            + ", ".join(problemas)
            + ".\nRevisa el mensaje; si el símbolo es literal, elimínalo del texto."
        )
    if AVISO_IA not in html_lib.unescape(re.sub(r"<[^>]+>", "", html)):
        sys.exit("ERROR: el aviso de IA se perdió en la conversión.")


def _aplicar_menciones(html: str, etiquetas: list[str]) -> tuple[str, list[dict]]:
    """Sustituye `@<etiqueta>` por `<at id="N">etiqueta</at>` y construye `mentions`.

    Falla si la etiqueta no es conocida o si el texto no contiene `@<etiqueta>`: una
    mención pedida y no colocada se perdería en silencio.
    """
    menciones: list[dict] = []
    for i, nombre in enumerate(dict.fromkeys(etiquetas)):
        if nombre not in ETIQUETAS:
            sys.exit(f"ERROR: etiqueta desconocida '{nombre}'. Conocidas: {', '.join(ETIQUETAS)}.")
        marca = f"@{nombre}"
        if marca not in html:
            sys.exit(f"ERROR: el texto no contiene '{marca}' para colocar la mención.")
        html = html.replace(marca, f'<at id="{i}">{nombre}</at>')
        menciones.append({
            "id": i,
            "mentionText": nombre,
            "mentioned": {"tag": {"id": ETIQUETAS[nombre], "displayName": nombre}},
        })
    return html, menciones


def _leer_texto(args) -> str:
    if args.message_file:
        return Path(args.message_file).read_text(encoding="utf-8").strip()
    if args.message:
        return args.message.strip()
    sys.exit("ERROR: indica --message-file o --message.")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def comunes(sp):
        sp.add_argument("--message-file", default=None)
        sp.add_argument("--message", default=None)
        sp.add_argument("--html", action="store_true", help="el texto ya es HTML")
        sp.add_argument("--dry-run", action="store_true")
        sp.add_argument("--yes", action="store_true")

    def con_menciones(sp):
        sp.add_argument("--mention-tag", action="append", default=[], metavar="TAG",
                        help="menciona una etiqueta de Teams (el texto debe contener @TAG)")

    sp = sub.add_parser("root", help="Publica un mensaje raíz (hilo nuevo) en un canal")
    sp.add_argument("--team", required=True)
    sp.add_argument("--channel", required=True)
    sp.add_argument("--subject", required=True, help="Título del hilo (10-15 palabras)")
    comunes(sp)
    con_menciones(sp)

    sp = sub.add_parser("reply", help="Responde en un hilo existente")
    sp.add_argument("--team", required=True)
    sp.add_argument("--channel", required=True)
    sp.add_argument("--thread", required=True)
    comunes(sp)
    con_menciones(sp)

    sp = sub.add_parser("chat", help="Envía a un chat")
    sp.add_argument("--chat", required=True)
    comunes(sp)

    args = p.parse_args()

    texto = _leer_texto(args)
    if args.html:
        cuerpo = texto
    else:
        _validar_entrada(texto)
        cuerpo = markdown_to_teams_html(texto)
        _validar_salida(cuerpo)

    menciones: list[dict] = []
    if getattr(args, "mention_tag", None):
        cuerpo, menciones = _aplicar_menciones(cuerpo, args.mention_tag)

    if args.dry_run:
        print("=== HTML a publicar ===")
        print(cuerpo)
        if menciones:
            print("\n=== menciones ===")
            for m in menciones:
                print(f"@{m['mentionText']} (etiqueta {m['mentioned']['tag']['id'][:12]}…)")
        if getattr(args, "subject", None):
            print(f"\n=== subject ===\n{args.subject}")
        return

    app = create_app()

    if args.cmd == "root":
        url = f"{GRAPH_BETA}/teams/{args.team}/channels/{args.channel}/messages"
        payload = {
            "subject": args.subject,
            "body": {"contentType": "html", "content": cuerpo},
        }
        if menciones:
            payload["mentions"] = menciones
        data = _cliente_graph(app).post(url, body=payload)
        print(f"✓ Hilo publicado (id {data.get('id')}).")
        print(f"  {data.get('webUrl', '')}")

    elif args.cmd == "reply":
        if menciones:
            # `reply_to_channel` no admite menciones: se publica directamente en Graph.
            url = f"{GRAPH_BETA}/teams/{args.team}/channels/{args.channel}/messages/{args.thread}/replies"
            data = _cliente_graph(app).post(
                url,
                body={"body": {"contentType": "html", "content": cuerpo}, "mentions": menciones},
            )
            msg_id = data.get("id")
        else:
            msg_id = app.graph.reply_to_channel(args.team, args.channel, args.thread, cuerpo)
        print(f"✓ Respuesta publicada (id {msg_id}).")

    else:  # chat
        # OJO: `teams chat send` antepone "🤖 " si el mensaje no empieza por 🤖,
        # y con HTML eso inserta un emoji suelto antes del <p>. Aquí se envía el
        # HTML ya completo, sin ese prefijo.
        app.chat.send_message(args.chat, cuerpo)
        print("✓ Mensaje enviado al chat.")


if __name__ == "__main__":
    main()
