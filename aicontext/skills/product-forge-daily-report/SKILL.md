---
name: product-forge-daily-report
description: >-
  Prepara el informe manual combinado de incidencias y sprint de Product Forge,
  con una sola recogida compartida de Teams, métricas y borrador HTML. Usar solo
  ante una petición explícita de daily, guion o informe para la daily.
---

# Daily Product Forge

## Límites

- Cargar `/product-forge-incidencias`, `/product-forge-sprint-status` y las skills de Jira, GitHub y Teams que se consulten.
- Esta skill es la única orquestación: **una recogida compartida de Teams** para incidencias y sprint.
- Sin subagentes, escrituras en Jira/GitHub, jobs ni ejecución desatendida.
- `48:notes` es solo el destino piloto. Enviar únicamente si el usuario pide publicar allí en esta ejecución; el `--dry-run` no autoriza el envío.

## Flujo

1. Crear un directorio temporal con `mktemp -d` bajo `$PWD/.aicontext/deliverables/`; abortar si falla. Generar `daily_metrics.py --template` y conservar `started_at`.
2. Iniciar en paralelo: sprint activo del board `81970`, búsqueda Jira principal de ITSMECOM y un único `barrido.py` de los 16 canales. La ventana del barrido empieza en la fecha local más antigua entre `hoy - 30 días` y el primer día del mes, convertida de `Europe/Madrid` a UTC. El barrido aplica la memoria de omitidos.
3. Obtener las tareas padre del sprint y buscar sus PRs (una búsqueda por Jira padre, en paralelo). Filtrar sus raíces desde el snapshot, sin red, con `filter_sprint_threads.py --barrido-dir <snapshot> --issue-key <clave> [--pr <JIRA>=<URL>]`. Para incidencias, aplicar las ventanas y metadatos `excluidos` de la skill fuente. Llamar a `detalle.py` **una sola vez** con la unión de todos los hilos candidatos; no volver a consultar Teams.
4. Unir las claves ITSMECOM de la búsqueda principal y de los hilos. Consultar en Jira solo las claves citadas que falten en los resultados ya obtenidos; decidir siempre por estado y `Equipo Asignado`. Leer hasta tres comentarios recientes de los tickets abiertos que hagan falta; pedir descripción solo si aún no bastan los datos. Deduplicar PRs por `owner/repo#n`, reutilizar los estados ya recibidos y leer checks una vez por cada PR abierta única del sprint.
5. Aplicar las reglas de cierre, memoria y Jira de la skill fuente. No consultar el chat de Incidencias ni informes anteriores; en esta daily no escribir en la memoria.
6. Clasificar y escalar con las reglas de la skill fuente y sus referencias. Redactar un único HTML con `Daily Product Forge · <fecha>` y, en este orden, `Incidencias` y `Sprint Status <nombre>, <día>`.
7. Guardar el HTML, terminar con `<p>🤖 <i>Mensaje generado con IA</i></p>` y ejecutar un solo dry-run sobre ese fichero:

   ```bash
   python3 .opencode/skills/product-forge-teams/scripts/publish.py chat \
     --chat 48:notes --message-file <fichero> --html --dry-run
   ```

   Publicar solo con petición explícita en esta ejecución. Si falla una fuente crítica o la validación, no publicar. Conservar HTML y JSONL; limpiar únicamente el temporal.

## Métricas

Partir de la plantilla y conservar todos los `STEP_NAMES`; marcar `skipped` los pasos no usados (incluido `incident_closure_chat`). Medir cada lote MCP como un span de pared y cada script local con reloj de pared más `perf_counter`. Marcar fases secuenciales del agente —triage, correlaciones, clasificación, HTML y preparación del registro— inmediatamente antes y después; cerrar la fase antes de cualquier herramienta. Si no se midió un límite exacto, dejar la duración como `unavailable`, nunca estimarla.

No registrar mensajes, nombres, títulos, claves ni URLs. Al terminar, anexar un registro v3 a:
`$PWD/.aicontext/deliverables/product-forge-daily-metrics.jsonl`.
Mostrar fuera del HTML pared total, herramientas, fases del agente, solape, cobertura y mayores huecos; el wall de fase no es inferencia pura. No declarar cumplido el objetivo de 1–2 minutos hasta tener tres ejecuciones completas.
