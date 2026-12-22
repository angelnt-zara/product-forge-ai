#!/usr/bin/env python3
"""Test de humo de los helpers del flujo de incidencias. Sin red, sin Teams.

Cubre los cuatro fallos que costaron vueltas de modelo o clasificaciones
erróneas en el informe del 18/10-04/11, para que no vuelvan sin que nadie se dé
cuenta:

1. `detalle.py` acepta ids separados por espacios o comas dentro de un único
   argumento (antes devolvía 0 bytes y parecía «no hay detalle»).
2. `detalle.py` recorta los hilos de más de 20 respuestas y avisa.
3. `extract_channel.prs_del_hilo` extrae las PR de los `href` y deduplica.
4. `prs.py` normaliza y agrupa las PR de todos los hilos sin repetirlas.
5. `itsmecom.py` extrae los ITSMECOM citados (título y respuestas, sin duplicados)
   y emite la JQL de verificación troceada.
6. La memoria compartida de omisiones solo oculta el hilo hasta la siguiente
   actividad; las herramientas auxiliares no recuperan hilos omitidos.
7. El modo JSON de `detalle.py` proyecta únicamente los campos necesarios,
   conserva raíces sin respuesta y marca los recortes de texto.

Uso:
    python3 scripts/test_humo.py
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

fallos: list[str] = []


def check(nombre: str, cond: bool, detalle: str = "") -> None:
    print(f"  {'OK  ' if cond else 'FALLO'} {nombre}" + (f" · {detalle}" if detalle and not cond else ""))
    if not cond:
        fallos.append(nombre)


def hilo(id_: str, respuestas: int, prs_hrefs: list[str] | None = None) -> dict:
    rs = [
        {
            "autor": f"persona{i}",
            "fecha": f"0{i % 9 + 1}/10/2026 10:00",
            "texto": f"mensaje numero {i} " + ("x" * 80),
            "menciones": [],
        }
        for i in range(respuestas)
    ]
    return {
        "id": id_,
        "webUrl": f"https://teams.example/{id_}",
        "fecha": "01/10/2026 10:00",
        "fecha_raiz_fuera_de_rango": False,
        "titulo": f"Hilo {id_}",
        "autor": "alguien",
        "n_respuestas": respuestas,
        "ultima_actividad": "04/11/2026 10:00",
        "menciones_squad": [],
        "respuestas": rs,
        "urls_producto": [],
        "prs": [
            {
                "owner": "inditex",
                "repo": u.split("/")[4],
                "numero": int(u.rsplit("/", 1)[1]),
                "url": u,
            }
            for u in (prs_hrefs or [])
        ],
    }


def monta_dir(base: Path) -> Path:
    canal = {
        "canal": 1,
        "nombre": "SQUAD Product Forge",
        "filtro": "sin filtro",
        "segundos": 1.0,
        "error": None,
        "hilos": [
            hilo("1001", 5),
            hilo("1002", 163),
            hilo(
                "1003",
                2,
                ["https://github.com/inditex/app-ecommhub/pull/1108"],
            ),
        ],
    }
    (base / "canal_01.json").write_text(
        json.dumps(canal, ensure_ascii=False), encoding="utf-8"
    )
    return base


def main() -> int:
    import detalle
    import extract_channel as ec

    with tempfile.TemporaryDirectory() as tmp:
        base = monta_dir(Path(tmp))

        print("1. normalización de ids")
        check(
            "espacios dentro de un argumento",
            detalle.normaliza_ids(["1001 1002"]) == ["1001", "1002"],
        )
        check(
            "comas dentro de un argumento",
            detalle.normaliza_ids(["1001,1002"]) == ["1001", "1002"],
        )
        check(
            "mezcla de argumentos y deduplicado",
            detalle.normaliza_ids(["1001 1002", "1002", "1003"]) == ["1001", "1002", "1003"],
        )

        print("2. recorte de hilos largos")
        por_id = detalle.cargar(base)
        largo = por_id["1002"]
        check(
            f"umbral y tope coherentes ({detalle.UMBRAL_LARGO}/{detalle.MAX_RESP_LARGO})",
            detalle.UMBRAL_LARGO < len(largo["respuestas"]),
        )
        # La lógica del recorte se replica aquí: si cambia en detalle.py, este
        # check avisa de que hay que revisar el test.
        tope = 0
        if len(largo["respuestas"]) > detalle.UMBRAL_LARGO:
            tope = detalle.MAX_RESP_LARGO
        check("hilo de 163 respuestas se recorta", tope == 12, f"tope={tope}")
        check(
            "hilo corto no se recorta",
            not (len(por_id["1001"]["respuestas"]) > detalle.UMBRAL_LARGO),
        )

        print("2a. proyección compacta para el snapshot")
        largo["texto_raiz"] = "R" * 100
        largo["urls_producto"] = [f"https://example.invalid/{i}" for i in range(5)]
        proyeccion = detalle.compactar_hilo(
            largo, max_resp=2, chars=20, root_chars=10
        )
        check("trunca raíces con respuestas y lo señala", proyeccion["texto_raiz_truncado"])
        check(
            "mantiene el límite de caracteres del raíz",
            len("".join(proyeccion["texto_raiz_partes"])) == 11,
        )
        check("mantiene solo las respuestas recientes", len(proyeccion["respuestas"]) == 2)
        check(
            "limita URLs de producto y conserva su recuento",
            len(proyeccion["urls_producto"]) == 3
            and proyeccion["urls_producto_count"] == 5
            and proyeccion["urls_producto_omitidas"] == 2
            and proyeccion["urls_producto_truncadas"] == 3,
        )
        check(
            "marca el recorte de respuestas",
            proyeccion["respuestas_anteriores_omitidas"]
            and all(respuesta["texto_truncado"] for respuesta in proyeccion["respuestas"]),
        )
        check(
            "no expone campos internos del recolector",
            set(proyeccion)
            == {
                "id",
                "canal",
                "canal_nombre",
                "fecha",
                "autor",
                "titulo",
                "webUrl",
                "n_respuestas",
                "menciones_squad",
                "menciones_otras",
                "reclama_a_otro",
                "urls_producto",
                "urls_producto_count",
                "urls_producto_omitidas",
                "urls_producto_truncadas",
                "texto_raiz_partes",
                "texto_raiz_truncado",
                "respuestas",
                "respuestas_anteriores_omitidas",
            },
        )
        sin_respuestas = por_id["1001"]
        sin_respuestas["respuestas"] = []
        sin_respuestas["n_respuestas"] = 0
        sin_respuestas["texto_raiz"] = "raíz completa " + ("x" * 50)
        raiz_unica = detalle.compactar_hilo(sin_respuestas, chars=20, root_chars=3)
        check(
            "conserva íntegra la raíz sin respuestas",
            "".join(raiz_unica["texto_raiz_partes"]) == sin_respuestas["texto_raiz"]
            and not raiz_unica["texto_raiz_truncado"],
        )
        check(
            "divide el raíz completo en fragmentos acotados",
            all(len(parte) <= 20 for parte in raiz_unica["texto_raiz_partes"]),
        )
        salida_json = StringIO()
        with patch.object(
            sys,
            "argv",
            [
                "detalle.py",
                str(base),
                "--json",
                "--max-resp",
                "2",
                "--chars",
                "20",
                "1002",
            ],
        ), redirect_stdout(salida_json):
            codigo = detalle.main()
        respuesta = json.loads(salida_json.getvalue())
        check("modo JSON termina correctamente", codigo == 0)
        check("modo JSON proyecta el ID solicitado", respuesta["requested_ids"] == ["1002"])
        check("modo JSON devuelve una salida compacta", len(respuesta["threads"]) == 1)

        print("3. extracción de PR desde href")
        # `enlaces` acepta ChannelMessage o el dict crudo (rama de respaldo); el
        # test usa el dict para no depender del paquete compartido de Teams.
        def msg(*hrefs: str) -> dict:
            return {
                "body": {
                    "content": " ".join(f'<a href="{h}">ver…</a>' for h in hrefs)
                }
            }

        prs = ec.prs_del_hilo(
            msg("https://github.com/inditex/app-ecommhub/pull/1108"),
            [msg("https://github.com/inditex/app-ecommhub/pull/1108")],
        )
        check("deduplica la misma PR en raíz y respuesta", len(prs) == 1, str(prs))
        check("extrae owner/repo/numero", prs and prs[0]["numero"] == 1108, str(prs))
        check(
            "ignora enlaces que no son PR",
            ec.prs_del_hilo(msg("https://github.com/inditex/app-pacman/pull/3487"), [])
            and not ec.prs_del_hilo(
                msg("https://github.com/inditex/app-pacman/issues/3"), []
            ),
        )

        print("3a. relevancia ponderada por canal")

        def mensaje(autor: str, cuerpo: str = "", menciones: list[str] | None = None) -> dict:
            return {
                "from": {"user": {"displayName": autor}},
                "body": {"content": cuerpo},
                "mentions": [{"mentionText": nombre} for nombre in (menciones or [])],
            }

        raiz_miembro = mensaje("Angel Negrete Tuñas")
        raiz_externa = mensaje("Solicitante")
        respuesta_miembro = mensaje("Jose Manuel Neto Delgado")
        raiz_reclama_grids = mensaje(
            "Angel Negrete Tuñas", menciones=["ComercialGrids"]
        )
        check(
            "Incidencias no acepta solo autor interno",
            ec.relevancia_incidencias(raiz_miembro, [])
            == (False, "sin mención ni participación del squad"),
        )
        check(
            "Incidencias acepta raíz externa con respuesta del squad",
            ec.relevancia_incidencias(raiz_externa, [respuesta_miembro]) == (True, ""),
        )
        check(
            "Incidencias excluye reclamación interna a otro squad",
            ec.relevancia_incidencias(raiz_reclama_grids, [])
            == (False, "causa fuera de Pacman, reclamada por el squad"),
        )
        check(
            "canales públicos B/P/PRO/PRE aceptan raíz del squad",
            ec.relevancia_canal_publico(raiz_miembro, []),
        )
        check(
            "canales públicos no aceptan solo por ser públicos",
            not ec.relevancia_canal_publico(raiz_externa, []),
        )

        print("3b. instrumentación de GETs y reintentos")

        class FakeClient:
            def __init__(self):
                self.calls = 0

            def get(self, _url):
                self.calls += 1
                if self.calls == 1:
                    raise RuntimeError("429 throttled")
                return {"value": []}

        stats = ec.RequestStats()
        with patch.object(ec.time, "sleep"):
            ec._get(FakeClient(), "https://example.invalid/page", request_stats=stats)
        check(
            "GETs cuentan la página correcta y el reintento",
            stats.snapshot()
            == {"api_calls": 2, "pages": 1, "retries": 1, "errors": 0},
            str(stats.snapshot()),
        )

        class FailingClient:
            def get(self, _url):
                raise RuntimeError("503 unavailable")

        failed_stats = ec.RequestStats()
        with patch.object(ec.time, "sleep"):
            try:
                ec._get(
                    FailingClient(),
                    "https://example.invalid/page",
                    intentos=2,
                    request_stats=failed_stats,
                )
            except RuntimeError:
                pass
        check(
            "GETs registran error final tras reintento",
            failed_stats.snapshot()
            == {"api_calls": 2, "pages": 0, "retries": 1, "errors": 1},
            str(failed_stats.snapshot()),
        )

        import barrido as barrido_mod

        def fake_extraer(*_args, request_stats=None, cobertura_out=None, **_kwargs):
            request_stats.call_started()
            request_stats.page_received()
            if cobertura_out is not None:
                cobertura_out.append(True)
            return []

        with patch.object(barrido_mod.ec, "extraer", side_effect=fake_extraer):
            resultado = barrido_mod.un_canal(
                barrido_mod.CANALES[0], "2026-12-01T00:00:00Z", True, 8
            )
        check(
            "barrido conserva contadores agregados por canal",
            resultado["metricas"]
            == {"api_calls": 1, "pages": 1, "retries": 0, "errors": 0},
            str(resultado["metricas"]),
        )
        check("barrido expone la cobertura del canal", resultado["coverage_complete"])

    print("4. agrupación de PR sin repetir (prs.py)")
    import prs as prs_mod

    with tempfile.TemporaryDirectory() as tmp:
        base = monta_dir(Path(tmp))
        cargados = prs_mod.cargar(base)
        todas, vistos = [], set()
        for h in cargados.values():
            for pr in h["prs"]:
                clave = (pr["owner"], pr["repo"], pr["numero"])
                if clave not in vistos:
                    vistos.add(clave)
                    todas.append(pr)
        check("solo carga hilos con PR", list(cargados) == ["1003"], str(list(cargados)))
        check("una PR única no se duplica", len(todas) == 1, str(todas))

    print("5. verificación de ITSMECOM citados (itsmecom.py)")
    import itsmecom

    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        canal = {
            "canal": 4,
            "nombre": "B - Gestion incidencias Tecnologia",
            "hilos": [
                {
                    "id": "2001",
                    "fecha": "21/10/2026 17:32",
                    "titulo": "[ZARA][ITSMECOM-5859496] ERROR IMPORTE TR CZ",
                    "autor": "Bruno Sanchez",
                    "respuestas": [
                        {
                            "autor": "Alba",
                            "fecha": "21/10/2026 17:56",
                            "texto": "nos llega de Alemania ITSMECOM-5861950",
                            "menciones": [],
                        },
                        {
                            "autor": "Vicente",
                            "fecha": "21/10/2026 18:00",
                            "texto": "otra vez itsmecom-5859496 en el hilo",
                            "menciones": [],
                        },
                    ],
                },
                {
                    "id": "2002",
                    "fecha": "04/11/2026 09:00",
                    "titulo": "Hilo sin tickets",
                    "autor": "alguien",
                    "respuestas": [],
                },
                {
                    "id": "2004",
                    "fecha": "04/11/2026 09:01",
                    "titulo": "Hilo con ticket solo en el texto raíz",
                    "texto_raiz": "El bot creó ITSMECOM-5966146 para este caso",
                    "autor": "alguien",
                    "respuestas": [],
                },
                {
                    "id": "2003",
                    "fecha": "21/09/2026 14:31",
                    "titulo": "Ha programado una reunión",
                    "autor": "(bot)",
                    "respuestas": [
                        {
                            "autor": "(bot)",
                            "fecha": "21/09/2026 14:32",
                            "texto": " ".join(
                                f"ITSMECOM-{n}" for n in range(5900000, 5900012)
                            ),
                            "menciones": [],
                        }
                    ],
                },
            ],
        }
        (base / "canal_04.json").write_text(
            json.dumps(canal, ensure_ascii=False), encoding="utf-8"
        )
        filas = itsmecom.cargar(base)
        por_id = {f["id"]: f for f in filas}
        check(
            "título, raíz o respuestas con ITSMECOM",
            sorted(por_id) == ["2001", "2003", "2004"],
            str(list(por_id)),
        )
        check(
            "extrae claves citadas solo en la raíz",
            por_id["2004"]["claves"] == ["ITSMECOM-5966146"],
            str(por_id["2004"]["claves"]),
        )
        check(
            "título + respuestas, sin duplicados y normalizado",
            por_id["2001"]["claves"] == ["ITSMECOM-5859496", "ITSMECOM-5861950"],
            str(por_id["2001"]["claves"]),
        )
        check("marca el resumen automático del bot", por_id["2003"]["bot"], str(por_id["2003"]))
        consultas = itsmecom.jql(filas)
        check("una sola consulta si caben todas", len(consultas) == 1, str(consultas))
        check(
            "la JQL incluye las claves de todos los hilos",
            all(
                f"ITSMECOM-{n}" in consultas[0]
                for n in list(range(5900000, 5900012)) + [5859496, 5861950]
            ),
            consultas[0],
        )
        troceadas = itsmecom.jql(filas, tamano_lote=5)
        check("trocea cuando se pide un lote menor", len(troceadas) == 3, str(len(troceadas)))

    print("6. relevancia estricta del canal 2 (Incidencias 🐞)")
    # Regresión de los tres fallos del informe del 18/10–04/11: un hilo de
    # Tágticos sin mención ni participación del squad entraba por «el canal
    # implica al squad»; un hilo abierto por el squad para reclamar a otro equipo
    # no debe contar como petición nuestra.

    def m(texto_: str, autor_: str, menciones_: list[str] | None = None) -> dict:
        """Mensaje crudo de Graph, que es lo que consumen los helpers."""
        return {
            "from": {"user": {"displayName": autor_}},
            "createdDateTime": "2026-11-04T10:00:00Z",
            "body": {"content": f"<p>{texto_}</p>"},
            "mentions": [{"mentionText": x} for x in (menciones_ or [])],
        }

    # (a) ajeno: ni mención ni participación de ProductForge
    ajeno = m("dadlo de alta porfi y unificad", "Antonio Diaz Maroto Chacon")
    check(
        "hilo de otro squad sin mención ni participación no es relevante",
        not (ec.menciona_squad(ajeno) or ec.squad_participa(ajeno, [ajeno])),
    )
    # (b) participación: un miembro responde en el hilo
    check(
        "la participación de un miembro hace relevante el hilo",
        ec.squad_participa(ajeno, [ajeno, m("reviso", "Jose Manuel Neto Delgado")]),
    )
    # (c) mención por etiqueta
    check(
        "la etiqueta del squad hace relevante el hilo",
        ec.menciona_squad(m("cc", "alguien", ["ProductForge"])),
    )
    # (d) nombre suelto en el texto NO es mención
    check(
        "un nombre sin etiquetar no cuenta como mención",
        not ec.menciona_squad(m("Angel Negrete, ¿lo ves?", "alguien")),
    )
    check(
        "una etiqueta a un miembro sí cuenta",
        ec.menciona_squad(m("cc", "alguien", ["Angel Negrete Tuñas"])),
    )
    # (e) la marca estricta se propaga desde barrido
    import barrido

    check(
        "barrido aplica relevancia estricta solo al canal 2",
        barrido.CANALES_CON_MENCION_ESTRICTA == {2}
        and 2 not in barrido.CANALES_CON_MENCION,
        str(barrido.CANALES_CON_MENCION_ESTRICTA),
    )
    print("6 bis. validación temprana del directorio de salida")
    try:
        barrido.validar_directorio_salida("")
        salida_vacia_rechazada = False
    except argparse.ArgumentTypeError:
        salida_vacia_rechazada = True
    check(
        "rechaza una salida vacía antes de lanzar el barrido",
        salida_vacia_rechazada,
    )
    with tempfile.TemporaryDirectory() as tmp:
        check(
            "acepta un directorio temporal explícito",
            barrido.validar_directorio_salida(tmp) == Path(tmp),
        )

    print("7. reclamación a otro squad y cuerpo del raíz (05/11/2026)")
    # Dos fallos reales detectados por el usuario:
    #  a) el squad abre un hilo en Incidencias 🐞 para pedir a Grids que revise
    #     lo suyo: NO es trabajo nuestro.
    #  b) un hilo con 0 respuestas se clasificó por el título porque el cuerpo del
    #     raíz no se guardaba.

    # (a) raíz del squad etiquetando SOLO a otro equipo ⇒ reclamación, no nuestro
    raiz_otro = m(
        "Grids ¿le podéis echar un ojo?",
        "Alberto Barrio Louzao",
        ["Grids"],
    )
    check(
        "raíz del squad que solo etiqueta a Grids se detecta como reclamación",
        ec.raiz_reclama_a_otro(raiz_otro, [raiz_otro]),
    )
    check(
        "squads_ajenos extrae la etiqueta Grids",
        ec.squads_ajenos(raiz_otro) == ["Grids"],
        str(ec.squads_ajenos(raiz_otro)),
    )
    # si además nos etiquetan, deja de ser reclamación: hay petición hacia nosotros
    check(
        "si el hilo menciona al squad deja de ser reclamación a otro",
        not ec.raiz_reclama_a_otro(
            raiz_otro, [raiz_otro, m("cc", "alguien", ["ProductForge"])]
        ),
    )
    # raíz del squad SIN etiquetar a nadie: es tema propio, NO se excluye
    raiz_propio = m("No se muestran los grids donde cae un outfit", "Adrian Rabade Rodriguez")
    check(
        "raíz del squad sin etiquetas no es reclamación a otro equipo",
        not ec.raiz_reclama_a_otro(raiz_propio, [raiz_propio]),
    )
    # raíz de fuera etiquetando a otro equipo: tampoco es «reclamada por el squad»
    raiz_ajena = m("MenuDelux, tenemos un 503", "Luca Saletta Sillero", ["MenuDelux"])
    check(
        "raíz ajeno que etiqueta a otro equipo no se marca como reclamación nuestra",
        not ec.raiz_reclama_a_otro(raiz_ajena, [raiz_ajena]),
    )
    check(
        "un 'grids' suelto en el texto no cuenta como etiqueta a Grids",
        ec.squads_ajenos(m("los grids de la home fallan", "alguien")) == [],
    )

    # (b) el cuerpo del raíz debe llegar al índice aunque no haya respuestas
    fila = {
        "id": "1",
        "fecha": "05/11/2026 16:34",
        "fecha_raiz_fuera_de_rango": False,
        "titulo": "Problemas con el filtro Tipo de grid",
        "autor": "Alberto Barrio Louzao",
        "n_respuestas": 0,
        "ultima_actividad": "05/11/2026 16:34",
        "texto_raiz": "Grids ¿le podéis echar un ojo?",
        "autor_raiz_es_squad": True,
        "menciones_otras": ["Grids"],
        "reclama_a_otro": True,
        "menciones_squad": [],
        "respuestas": [],
        "urls_producto": [],
        "prs": [],
    }
    linea = ec.linea_indice(fila)
    check(
        "el índice muestra el texto del raíz cuando no hay respuestas",
        "¿le podéis echar un ojo?" in linea,
        linea[-90:],
    )
    check(
        "el índice marca RECLAMA_A_OTRO para el triage",
        "RECLAMA_A_OTRO" in linea,
        linea[:120],
    )

    # ── 8. Destinatario ajeno en los canales 8-15 (09/11/2026) ───────────────
    # Cuatro falsos positivos reales: dos de Grids y dos de Menú, que entraban
    # porque «Storefront» a secas contaba como mención al squad y el nombre de
    # otro equipo forma parte del saludo («Storefront Parrillas»).
    print("8. destinatario ajeno en los canales 8-15 (09/11/2026)")

    def _msg(autor_, txt, menciones_=()):
        raw = {
            "id": "1",
            "createdDateTime": "2026-11-01T10:00:00Z",
            "messageType": "message",
            "from": {"user": {"displayName": autor_}},
            "body": {"contentType": "html", "content": f"<p>{txt}</p>"},
            "mentions": [{"mentionText": m} for m in menciones_],
        }
        return ec.ChannelMessage.from_json(raw)

    def _decide(autor_, raiz, respuestas):
        return ec.destinatario_canales_externos(
            _msg(autor_, raiz), [_msg(a, t) for a, t in respuestas]
        )[0]

    casos = [
        (
            "Grids: saludo a Storefront Parrillas se excluye",
            "Arnau Comas Codina",
            "Buenas Storefront Parrillas, dudas sobre getGridFiltersByGridId",
            [("Julian Blodinger", "Paso a responder")],
            "excluir",
        ),
        (
            "Grids: media[] dirigido a Storefront Parrillas se excluye",
            "Arnau Comas Codina",
            "Buenas Storefront Parrillas Daniel Ramos, recibimos menos media[]",
            [("Enmanuel Vegas Acosta", "Hola, revisamos")],
            "excluir",
        ),
        (
            "Menú: petición explícita a Pacman menú se excluye",
            "Marc Sanchez Burgos",
            "necesitamos que se migren las tiendas a Pacman menú en Stage",
            [("David Rojo Antona", "rollback realizado")],
            "excluir",
        ),
        (
            "Menú: implantación en menú pacman se excluye",
            "Montserrat Aguilar Fuego",
            "la implantación del primer mercado de MC en menú pacman en STG",
            [("Iván Fernández López", "solucionado")],
            "excluir",
        ),
        (
            "Producto: participación de un miembro prevalece sin mención",
            "Marcos Mel Vila",
            "necesitamos que en extra detail se devuelvan los dos pesos",
            [("Adrian Rabade Rodriguez", "Dejo la tarea PACMAN-35944")],
            "mantener",
        ),
        (
            "Producto: mención al squad mantiene el hilo",
            "Oscar Merce Pont",
            "el producto llega con nombre distinto en storefront",
            [("Jose Miguel Coro Riopiedre", "Pacman Products, revisad")],
            "mantener",
        ),
        (
            "sin mención ni destinatario claro se pregunta, no se excluye",
            "Alejandro Druso Losada Pedrouzo",
            "Nos traslanda de duti cuatro dudas técnicas para revisar",
            [("Enmanuel Vegas Acosta", "claro!")],
            "preguntar",
        ),
    ]
    for nombre, autor_, raiz, respuestas, esperado in casos:
        obtenido = _decide(autor_, raiz, respuestas)
        check(nombre, obtenido == esperado, f"esperado={esperado} obtenido={obtenido}")

    check(
        "un 'grids' suelto en el raíz no excluye un hilo de Producto",
        _decide(
            "Ramon Meana Vallina",
            "Hemos visto que /extra-detail no funciona en los grids de storefront",
            [("Aaron Blanco Meis", "hemos solucionado el 404")],
        )
        == "mantener",
        "el sintagma debe ser 'Storefront <equipo>', no la palabra suelta",
    )
    check(
        "actividad en el límite temporal se compara como instante UTC",
        ec.esta_en_rango(
            "2026-12-10T01:00:00+01:00", "2026-12-10T00:00:00Z"
        )
        and not ec.esta_en_rango(
            "2026-12-09T23:59:59.999Z", "2026-12-10T00:00:00Z"
        ),
    )

    print("9. memoria compartida y reactivación por actividad nueva")
    import hilos_omitidos as omitidos

    enlace = (
        "https://teams.microsoft.com/l/message/19%3Ac2d93e0c05834c5f885f7ebbb2a82da8"
        "%40thread.tacv2/123?groupId=1301738f-827e-48ec-8770-3f0922c1c295"
        "&createdTime=123&parentMessageId=123"
    )
    identidad = omitidos.parsear_url_teams(enlace)
    check("parsea team, canal y raíz desde el enlace", identidad == {
        "team_id": "1301738f-827e-48ec-8770-3f0922c1c295",
        "channel_id": "19:c2d93e0c05834c5f885f7ebbb2a82da8@thread.tacv2",
        "root_id": "123",
        "web_url": enlace,
    })

    original_cliente, original_get = ec.graph_client, ec._get
    graph_base = ec.GRAPH_BETA
    raiz_url = (
        f"{graph_base}/teams/{identidad['team_id']}/channels/"
        f"{identidad['channel_id']}/messages/{identidad['root_id']}"
    )
    respuestas_url = f"{raiz_url}/replies?$top=50"
    pagina_enlaces = {
        raiz_url: {
            "createdDateTime": "2026-12-17T05:00:00Z"
        },
        respuestas_url: {
            "value": [
                {"createdDateTime": "2026-12-17T06:00:00Z"},
                {"createdDateTime": "2026-12-17T06:10:00Z"},
            ],
            "@odata.nextLink": "https://graph.example/next",
        },
        "https://graph.example/next": {
            "value": [{"createdDateTime": "2026-12-17T06:20:00Z"}]
        },
    }
    ec.graph_client = lambda: object()
    ec._get = lambda _client, url: pagina_enlaces[url]
    try:
        ultima = omitidos.buscar_ultima_actividad(
            identidad["team_id"], identidad["channel_id"], identidad["root_id"]
        )
    finally:
        ec.graph_client, ec._get = original_cliente, original_get
    check(
        "captura la última respuesta siguiendo todas las páginas",
        ultima == "2026-12-17T06:20:00.000Z",
        str(ultima),
    )

    cutoff = "2026-12-17T06:00:00.000Z"
    fila_omitida = hilo("123", 0)
    fila_omitida["ultima_actividad_iso"] = cutoff
    key = omitidos.clave_hilo(
        identidad["team_id"], identidad["channel_id"], identidad["root_id"]
    )
    index = {
        key: {
            **identidad,
            "activity_at_ignore": cutoff,
            "ignored_at": "2026-12-17T06:01:00.000Z",
            "reason": "resuelto fuera del hilo",
        }
    }
    estado = omitidos.evaluar_hilo(
        fila_omitida, identidad["team_id"], identidad["channel_id"], index
    )
    check("sin actividad posterior se aplica la omisión", estado and estado["aplicada"])

    fila_reactivada = hilo("123", 1)
    fila_reactivada["ultima_actividad_iso"] = "2026-12-17T06:00:00.001Z"
    estado = omitidos.evaluar_hilo(
        fila_reactivada, identidad["team_id"], identidad["channel_id"], index
    )
    check(
        "actividad posterior reactiva el hilo",
        estado and estado["reactivada"] and not estado["aplicada"],
    )

    otro_canal = omitidos.evaluar_hilo(
        fila_omitida, identidad["team_id"], "19:otro@thread.tacv2", index
    )
    check("la misma raíz en otro canal no se omite", otro_canal is None)

    fila_sin_timestamp = hilo("123", 0)
    estado = omitidos.evaluar_hilo(
        fila_sin_timestamp, identidad["team_id"], identidad["channel_id"], index
    )
    check(
        "si falta timestamp, falla abierto y no suprime",
        estado and estado["no_verificable"] and not estado["aplicada"],
    )

    cuerpo_issue = """### Propósito
Registro de prueba.

<!-- PF-HILOS-OMITIDOS:BEGIN -->
```json
{
  "version": 1,
  "threads": []
}
```
<!-- PF-HILOS-OMITIDOS:END -->
"""
    estado_issue = omitidos.parsear_cuerpo_issue(cuerpo_issue)
    check("lee el bloque JSON de la issue", estado_issue == {"version": 1, "threads": []})
    cuerpo_nuevo = omitidos.renderizar_cuerpo_issue(
        cuerpo_issue, {"version": 1, "threads": list(index.values())}
    )
    check(
        "actualiza solo el bloque de datos de la issue",
        cuerpo_nuevo.startswith("### Propósito\nRegistro de prueba.")
        and omitidos.parsear_cuerpo_issue(cuerpo_nuevo)["threads"] == list(index.values()),
    )
    try:
        omitidos.parsear_cuerpo_issue("sin marcadores")
        valido = False
    except omitidos.EstadoOmisionesError:
        valido = True
    check("issue sin bloque válido falla sin asumir lista vacía", valido)

    issue_mock = {
        "number": omitidos.ISSUE_NUMBER,
        "url": omitidos.ISSUE_URL,
        "body": cuerpo_issue,
        "state": "CLOSED",
    }
    llamadas_gh = []
    gh_original = omitidos._gh

    def gh_issue_cerrada(args, timeout=30):
        llamadas_gh.append(args)
        if args[:2] == ["issue", "view"]:
            return json.dumps(issue_mock)
        if args[:2] == ["issue", "edit"]:
            body_path = Path(args[args.index("--body-file") + 1])
            issue_mock["body"] = body_path.read_text(encoding="utf-8")
            return ""
        raise AssertionError(f"llamada gh inesperada: {args}")

    omitidos._gh = gh_issue_cerrada
    try:
        omitidos._guardar_estado(
            {"version": 1, "threads": list(index.values())}, cuerpo_issue
        )
    finally:
        omitidos._gh = gh_original
    check(
        "actualiza la memoria sin reabrir una issue cerrada",
        issue_mock["state"] == "CLOSED"
        and len(omitidos.parsear_cuerpo_issue(issue_mock["body"])["threads"]) == 1
        and any(args[:2] == ["issue", "edit"] for args in llamadas_gh),
    )

    print("10. propagación de la omisión a los helpers del informe")
    hilo_con_ticket = hilo(
        "3001", 1, ["https://github.com/inditex/app-pacman/pull/42"]
    )
    hilo_con_ticket.update(
        {
            "titulo": "[ITSMECOM-5000001] caso resuelto fuera de Teams",
            "omision_local": {"aplicada": True, "reactivada": False},
        }
    )
    activos = omitidos.hilos_visibles([hilo_con_ticket, hilo("3002", 0)])
    check("el índice solo recibe hilos no suprimidos", [x["id"] for x in activos] == ["3002"])

    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        canal = {
            "canal": 1,
            "nombre": "SQUAD Product Forge",
            "hilos": [hilo_con_ticket],
        }
        (base / "canal_01.json").write_text(json.dumps(canal), encoding="utf-8")
        detalle_filtrado = detalle.cargar(base)
        detalle_auditoria = detalle.cargar(base, incluir_omitidos=True)
        check("detalle no recupera omitidos por defecto", "3001" not in detalle_filtrado)
        check("detalle permite inspección explícita de auditoría", "3001" in detalle_auditoria)
        check("prs no consulta PRs de hilos suprimidos", prs_mod.cargar(base) == {})
        check("itsmecom no recoge tickets de hilos suprimidos", itsmecom.cargar(base) == [])

    print()
    if fallos:
        print(f"FALLARON {len(fallos)} comprobaciones: {', '.join(fallos)}")
        return 1
    print("Todas las comprobaciones OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
