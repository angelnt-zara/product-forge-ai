---
name: product-forge-daily-report
description: >-
  Orquesta el informe combinado de incidencias y sprint de Product Forge
  con una lectura compartida de Teams, métricas y un mensaje Markdown para Teams.
  Usar ante una petición explícita de daily, guion o informe para la daily, o cuando
  el job programado de la daily invoque la skill.
---

# Daily Product Forge

## Límites

- Cargar `/product-forge-incidencias`, `/product-forge-sprint-status` y las skills de Jira, GitHub y Teams usadas.
- Una sola orquestación y un único barrido de los 16 canales. Sin subagentes, escrituras Jira/GitHub ni creación/modificación de jobs. Puede ejecutarse manualmente o desde un job programado configurado con `autoApprove: true`.
- En ejecución programada, no usar `question`: la autorización recurrente explícita del prompt del job autoriza publicar en el destino predeterminado de esta skill. Si falla una fuente crítica, publicar igualmente el informe parcial con una advertencia visible sobre la fuente y la cobertura faltante; no inventar resultados. Mantener el dry-run y no publicar si falla la validación o la resolución del destino.
- Destino predeterminado: hilo de la daily, ID `1789993863727`. Resolver team y channel según `/product-forge-teams`. Usar `48:notes` solo si el usuario lo pide expresamente; si especifica otro destino, respetarlo sin fallback silencioso.

## Flujo

1. Crear un temporal bajo `$PWD/.aicontext/deliverables/`; generar `$TMP/metrics.json` con `daily_metrics.py --compact-template --template-output` y guardar `started_at`. Medir esa operación bajo `timing/metrics_preparation/template` con `daily_timing.py`.
2. En paralelo: sprint activo del board `81970`, búsqueda ITSMECOM según `/product-forge-incidencias` y un `barrido.py` compartido desde la fecha local más antigua entre hoy−30 días y el primer día del mes, convertida a UTC. Para obtención, paginación y compactación de Jira, seguir `/product-forge-jira` y las skills fuente; no devolver payloads Jira completos al contexto. Si una fuente falla, continuar con las demás, no inventar sus resultados y registrar qué fuente/alcance faltan.
3. Obtener issues padre y correlacionar sus PRs según `/product-forge-sprint-status`. Filtrar raíces de sprint offline desde el snapshot. Completar la selección de incidencias y raíces de sprint antes de invocar `detalle.py`; unir y deduplicar sus IDs y llamarlo una sola vez. Ejecutar esa llamada bajo `daily_timing.py` en `timing/incidents_teams/detalle/` con `--json --max-resp 4 --chars 900 --root-chars 1800`; raíces sin respuestas se conservan íntegras. La proyección fragmenta raíces largas, limita URLs de producto y marca cada recorte.
4. Verificar claves ITSMECOM citadas por estado y `Equipo Asignado`, reutilizando los resultados de la búsqueda principal y consultando solo las claves ausentes. Leer comentarios solo de tickets abiertos pertinentes y usar `/product-forge-jira` para recuperar los tres más recientes. No leer comentarios de tickets cerrados o fuera de la cola si solo se necesita verificar estado/equipo. Descripción solo si falta información esencial. Deduplicar PRs; leer checks una vez por PR abierta única del sprint.
5. Clasificar y decidir cierres con las proyecciones recopiladas. Hacer una sola pasada de clasificación y composición; no releer por partes una salida ya consultada ni repetir la extracción de detalle. Si un recorte o dato ausente afecta a la decisión, conservar la incertidumbre o hacer una consulta dirigida antes de cerrar las fuentes. No consultar el chat de Incidencias ni informes anteriores; no modificar la memoria de omitidos.
6. Redactar en esa misma pasada un único mensaje Markdown plano —sin tablas ni listas anidadas— con `Daily Product Forge · <fecha>`, `Incidencias` y `Sprint Status <nombre>, <día>`, en ese orden. Aplicar íntegramente el criterio de foco y formato de `/product-forge-incidencias/clasificacion.md`, su única fuente de verdad; no añadir detalle ni asignados a las incidencias de segundo plano. Si falló alguna fuente, incluir inmediatamente después de `Incidencias` una advertencia visible que indique las fuentes afectadas y qué cobertura/dato falta; publicar solo hechos verificables y conservar las secciones aunque queden parciales. Última línea: `🤖 *Mensaje generado con IA*`. No guardar fichero HTML; `publish.py` genera el render HTML transitorio para Teams.
7. Resolver el destino sin cambiar la fuente ni repetir las consultas del informe: usar el destino explícitamente pedido, si lo hay; de lo contrario, el hilo con ID `1789993863727`. Para un destino alternativo de chat, cargar `/teams-chats`, proyectar el resultado al nombre/tipo/ID del candidato y medir el CLI con `daily_timing.py` bajo `timing/teams_dry_run/destination/`. Si no se identifica de forma inequívoca, detener la publicación y pedir aclaración.
8. Guardar `daily-product-forge-<fecha>.md` y validar una vez en el destino resuelto. Para el destino predeterminado, obtener team y channel de `/product-forge-teams`:

   ```bash
   python3 .opencode/skills/product-forge-teams/scripts/publish.py reply \
     --team <TEAM_ID> \
     --channel <CHANNEL_ID> \
     --thread 1789993863727 --message-file <fichero.md> --dry-run
   ```

   Para un destino alternativo de chat, usar `publish.py chat --chat <CHAT_ID> --message-file <fichero.md> --dry-run`; para un hilo alternativo de canal, usar `publish.py reply` con su team, channel y raíz explícitos. El dry-run no publica ni valida en Teams. En una ejecución interactiva, exigir petición explícita, mostrar el texto exacto y destino y confirmar con `question` inmediatamente antes de enviar; tras confirmar, usar el mismo fichero y destino. En un job programado con `autoApprove: true` y autorización recurrente explícita en su prompt, no usar `question` ni esperar intervención: ejecutar el dry-run y, si es válido, enviar ese mismo fichero al destino autorizado sin alterar texto ni destino. En la daily combinada, un fallo de fuente no bloquea la publicación: adjuntar la advertencia al mensaje y publicar el informe parcial si el destino se resuelve y el dry-run pasa. En ambos modos, no publicar si falla el dry-run o la resolución del destino; conservar las dudas de clasificación en el informe. Esta excepción no cambia el modo independiente de `/product-forge-incidencias`.

## Métricas

- Usar `daily_metrics.py --compact-template`; el ensamblador repone todos los `STEP_NAMES` v4 y marca `skipped` los no usados.
- Medir lotes MCP con timestamps de pared dentro de `execute`. Medir scripts, CLI y fallbacks REST con `scripts/daily_timing.py`, guardando sus resultados bajo `$TMP/timing/<STEP_NAME>/<operacion>/`; no lanzar comandos auxiliares sin wrapper. Guardar stdout/stderr solo en el temporal y proyectar respuestas a los campos necesarios antes de devolverlas al contexto.
- Fases de agente, medidas por separado de las herramientas: triage, correlación, clasificación, composición/validación y `metrics_preparation`. Marcar inicio/fin inmediatamente con timestamps de pared en `execute`; no dejar una fase abierta al llamar a otra herramienta. Guardar cada intervalo como `agent_phase_wall` en el payload compacto. Se permiten varios spans de una fase si un resultado de herramienta obliga a reanudarla; no solapar spans de agente.
  - El esquema v4 no tiene un paso `triage` propio: guardar su span en `incidents_teams`. Leer primero las salidas iniciales; iniciar el span al comenzar la selección de candidatos y cerrarlo cuando quede fijada la unión de candidatos de incidencias y sprint, antes de correlacionarlos.
  - Medir la correlación de ITSMECOM, PRs, tareas Jira e hilos como `incident_correlation`; medir `sprint_correlation` aparte solo cuando se pueda delimitar como un tramo secuencial distinto. La ventana compartida de `detalle.py` se cuenta una sola vez; no copiarla ni duplicarla como span de agente.
  - Iniciar cada span al empezar el razonamiento de esa fase, después de recibir los resultados necesarios; cerrarlo antes de la siguiente llamada. Si hace falta consultar una fuente dirigida, cerrar primero, ejecutar la consulta con su span de herramienta y abrir otro span de agente al procesar el resultado. No estimar fases que no se midieron.
  - Registrar la misma ventana de `detalle.py` en incidencias y respuestas de sprint; la unión de spans no duplica el wall total.
- Si un límite no se midió, duración `unavailable`, nunca estimada. No registrar mensajes, nombres, títulos, claves, URLs, comandos ni cuerpos en métricas.
- Crear el payload compacto v4 al iniciar y guardar solo las etapas usadas, sus contadores/resultados y spans MCP/fase. Antes del append, pasar `--timing-root "$TMP/timing"` a `daily_metrics.py` para expandir todos los `STEP_NAMES`, importar spans locales/dry-run e incrementar `errors` si un comando falla o agota el tiempo; no copiar spans locales a mano ni importar contenido de stdout/stderr. Si la unión de detalle contiene raíces de sprint, compartir la ventana de detalle con `--share-timing sprint_teams_replies=incidents_teams/detalle/timing.json`; si no, dejar `sprint_teams_replies` como `skipped` y omitir el alias.
- En el payload, `steps` es un mapa `STEP_NAME -> {outcome, counters, spans}`. Para spans MCP/fase basta `kind`, `started_at` y `finished_at`; el helper deriva la duración. Las etapas omitidas se completan como `skipped`.
- Anexar v4 a `$PWD/.aicontext/deliverables/product-forge-daily-metrics.jsonl`; conservar Markdown y JSONL y limpiar solo el temporal. Mostrar fuera del mensaje pared, herramientas, fases, solape, cobertura y mayores huecos. No evaluar el objetivo de 1–2 minutos hasta tres ejecuciones completas.

Para el detalle de Teams, guardar la salida JSON de una única llamada con `--max-resp 4 --chars 900 --root-chars 1800`; no truncar raíces sin respuestas. Concatenar `texto_raiz_partes` al interpretar la raíz. Leer esa proyección completa una vez, no abrir los JSON de canal ni dividir la salida en lecturas sucesivas. Si una raíz o respuesta queda recortada y ese texto cambia la decisión, mantener la incertidumbre.

Append de métricas desde el temporal. Medir el propio escritor fuera de `timing-root` para no importar su span en un reintento:

```bash
python3 .opencode/skills/product-forge-incidencias/scripts/daily_timing.py \
  --out-dir "$TMP/metrics_append_timing" --cwd "$PWD" -- \
  python3 .opencode/skills/product-forge-incidencias/scripts/daily_metrics.py \
    --output "$PWD/.aicontext/deliverables/product-forge-daily-metrics.jsonl" \
    --timing-root "$TMP/timing" \
    --share-timing sprint_teams_replies=incidents_teams/detalle/timing.json \
    < "$TMP/metrics.json"
```
