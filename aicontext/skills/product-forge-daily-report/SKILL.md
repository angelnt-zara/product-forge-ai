---
name: product-forge-daily-report
description: >-
  Orquesta el informe manual combinado Daily Product Forge: recopila incidencias
  y estado del sprint, registra métricas por fases, compone HTML y valida el
  borrador para Teams. Usar solo cuando el usuario pide explícitamente una daily,
  un guion de daily o el informe de la daily. No usar para informes independientes.
---

# Daily Product Forge

## Propósito y límites

Orquestar una única salida manual con dos secciones: incidencias y estado del sprint.
El agente principal conserva la selección del foco, la correlación y la redacción.
Las skills de incidencias y sprint siguen siendo la fuente de sus procedimientos y
criterios; no dupliques sus recolectores ni cambies sus consultas.

- Cargar `/product-forge-incidencias` y `/product-forge-sprint-status` como fuentes.
- Cargar `/product-forge-jira`, `/product-forge-github` y `/product-forge-teams`
  cuando se consulten sus herramientas.
- No usar subagentes, escribir en Jira/GitHub, crear jobs/cron ni activar ejecución
  desatendida durante el piloto.
- Mantener independientes los informes de incidencias y sprint.
- Destino de borrador: `48:notes`. Un borrador y un `--dry-run` no autorizan envío.
  Publicar solo si el usuario pide expresamente enviar ese informe a `48:notes` en
  esa ejecución. No heredar autorizaciones del informe independiente de incidencias.

## Secuencia de ejecución

1. **Preparar el registro.** Crear un directorio temporal explícito bajo
   `$PWD/.aicontext/deliverables/` con `mktemp -d`; abortar si falla o la ruta está
   vacía. Generar `daily_metrics.py --template`, conservar su `started_at` y guardar
   una copia temporal del registro. No usar el directorio de trabajo como fallback.
2. **Recopilar incidencias.** Seguir `/product-forge-incidencias` en modo daily: un
   barrido de los 16 canales desde el primer día del mes de `Europe/Madrid`, y una
   búsqueda Jira paginada que combine los abiertos de la ventana activa con los
   tickets creados en el mes. Aplicar las reglas de recurrencia, omisiones, PRs,
   ITSMECOM citados y cierres del chat de incidencias de esa skill. Mantener como
   pendientes solo las raíces creadas en los últimos 7 días o las anteriores con
   actividad en ese periodo.
3. **Recopilar el sprint.** Seguir `/product-forge-sprint-status` sin cambiar su
   resolución del sprint, orden Jira, asociación Jira/PR, consulta independiente
   de Teams ni lectura paralela de respuestas. No consolidar el canal leído por el
   barrido de incidencias durante el piloto.
4. **Clasificar y componer.** Usar la escala de cinco niveles definida en
   [`clasificacion.md`](../product-forge-incidencias/clasificacion.md), separada
   del estado de atención y de la prioridad Jira. Si hay elementos Muy graves o
    Graves, desarrollar solo esos y contar los demás por nivel. Si no los hay,
    presentar Importantes, Normales y Poco prioritarias de forma compacta. Mantener
    en `Por confirmar` los casos que
   podrían ser graves por alcance/impacto desconocido. Componer un único informe con
   `Daily Product Forge · <fecha>` y estas secciones, en este orden:
   1. `Incidencias`.
   2. `Sprint Status <nombre>, <día>`.
5. **Validar y decidir publicación.** Guardar el HTML en un fichero, terminarlo con
   `<p>🤖 <i>Mensaje generado con IA</i></p>` y ejecutar una sola validación final
   sobre ese mismo fichero:

   ```bash
   python3 .opencode/skills/product-forge-teams/scripts/publish.py chat \
     --chat 48:notes --message-file <fichero> --html --dry-run
   ```

   Enviar con `publish.py` solo tras una petición explícita de publicación en esta
   ejecución. Si falla una fuente crítica o la validación, no publicar. Conservar
   el HTML y el JSONL de métricas; limpiar únicamente el directorio temporal creado
   al inicio.

## Medición v3: operaciones, fases del agente y cobertura

`daily_metrics.py` registra exactamente las etapas definidas en `STEP_NAMES`. No
añadir contenido de mensajes ni identificadores al registro.

### Capturar cada lote

- Para cada lote MCP ejecutado en paralelo, envolver la operación completa con
  `Date.now()` dentro de `execute`; guardar `started_at`, `finished_at`,
  `duration_ms` y `kind: "mcp_batch"`. Usar el tiempo de pared del lote, no la suma
  de llamadas paralelas. Si un mismo lote aporta datos a varias etapas, añadir el
  mismo span a cada etapa para atribuir su duración, sin duplicar la unión global.
- Para cada script local, capturar límites de pared con `datetime.now()`/`time.time()`
  y duración monotónica con `time.perf_counter()`; usar `kind: "local_script"`.
  En lecturas paralelas tipo `xargs`, cronometrar el lote exterior una sola vez.
- Para `publish.py --dry-run`, usar `kind: "dry_run"`. Si se modifica el HTML tras
  la validación, registrar y repetir el dry-run del fichero final.
- Para el trabajo del agente que no sea una llamada a herramienta —selección de
  candidatos, correlación de fuentes, clasificación y composición— capturar un span
  acotado `kind: "agent_phase_wall"` con dos marcadores `Date.now()` dentro de
  `execute`: uno inmediatamente antes de empezar la fase y otro al terminarla. Asignar
  el span al paso más específico ya definido en `STEP_NAMES`. No envolver operaciones
  MCP/local que ya tienen span; si hay que intercalar una llamada, cerrar el span antes
  y abrir otro después. Se pueden usar varios spans secuenciales por paso.
  Conservar el timestamp devuelto por el marcador inicial y construir el span final así:

  ```javascript
  // Marcador inicial
  const started = Date.now();
  return { started_at: new Date(started).toISOString() };

  // Marcador final; sustituir START_ISO por el valor literal anterior
  const started_at = "START_ISO";
  const finished = Date.now();
  return {
    kind: "agent_phase_wall",
    started_at,
    finished_at: new Date(finished).toISOString(),
    duration_ms: finished - Date.parse(started_at),
  };
  ```
- `agent_phase_wall` mide pared de fase del agente: incluye generación del modelo,
  lectura/procesado de resultados y sobrecoste del turno entre marcadores. **No** es
  tiempo de cómputo/inferencia puro del modelo ni permite separarlo del retardo del
  cliente o del orquestador. No atribuirle una causa no observada. Cuando el inicio o
  fin exacto de una fase no se haya marcado, mantener `duration_ms: null` y
  `duration_quality: "unavailable"`; nunca rellenarlo con la duración total.
- Como mínimo, medir fases separadas para: triage del índice antes de pedir detalles,
  correlación Teams/Jira/PR tras recopilar sus datos (`incident_correlation`),
  correlación Jira/PR/Teams del sprint (`sprint_correlation`), clasificación semántica
  y composición/validación del HTML. Asignar el triage a `incidents_teams` y las fases
  nombradas a sus pasos correspondientes; no registrar texto, títulos, claves ni IDs.
- Acumular spans secuenciales por etapa en `duration_ms`; `daily_metrics.py` calcula
  además la unión de todos los spans para no contar paralelismo dos veces, los totales
  de MCP, scripts locales, dry-run y fases del agente, el solape entre categorías, la
  cobertura medida y los intervalos de pared no atribuidos con sus etapas vecinas.
  Los intervalos no atribuidos muestran dónde falta instrumentación; no asumir que
  pertenecen a una fase ni atribuirles una causa. El resumen distingue los spans de
  herramienta de los `agent_phase_wall`; estos últimos son pared de fase, no inferencia
  pura del modelo.

### Contadores y salida compacta

- En `incidents_teams`, usar el resumen de `barrido.py`: llamadas GET Graph,
  páginas correctas, reintentos, errores finales, duración de la lectura auxiliar
  de omisiones y número de canales. No abrir los JSON de canal para recuperar esos
  contadores.
- En Jira/GitHub, registrar llamadas, páginas, elementos candidatos/seleccionados,
  reintentos, errores, incertidumbres y correcciones usando las respuestas ya
  recibidas. Paginar solo hasta cubrir `total`; no repetir consultas para reformatear.
- Dentro de `execute`, proyectar cada payload MCP a los campos que realmente se
  usan. No devolver búsquedas Jira con campos extra, historial de checks completo ni
  JSON bruto al contexto. Para checks, conservar solo resumen de nombre/estado/
  conclusión necesarios para el siguiente paso.
- Mantener `calls`, `pages`, `candidates`, `selected`, `retries`, `errors`,
  `uncertainties` y `manual_corrections` como contadores no negativos.
- Al terminar, conservar `started_at` del template, completar `finished_at`, marcar
  `skipped` los pasos no ejecutados y pasar el JSON por stdin a:

  ```bash
  python3 .opencode/skills/product-forge-incidencias/scripts/daily_metrics.py \
    --output "$PWD/.aicontext/deliverables/product-forge-daily-metrics.jsonl"
  ```

  El JSONL mantiene un registro por ejecución y no se sobrescribe. La versión 3 añade
  `agent_phase_wall` y los desgloses de tiempo; se pueden conservar líneas anteriores
  con esquemas v1/v2 en el mismo JSONL. Mostrar fuera del mensaje de Teams el tiempo
  total, wall de herramientas, wall de fases del agente, solape, cobertura y mayores
  huecos no atribuidos. No presentar el wall de fase como tiempo de inferencia puro.
  El objetivo del piloto es 1–2 minutos de principio a fin; no declararlo cumplido
  hasta observar al menos tres ejecuciones con spans completos.

## Fallos, seguridad y salida

- Si una etapa falla, registrar `outcome`, error como contador y límites de cobertura
  sin volcar el mensaje de error ni datos de la fuente. Continuar lo independiente.
- Si el registro falla, entregar el informe y explicar que las métricas no se
  pudieron guardar; no detener la daily por el log.
- Si faltan spans, dejar la duración como `unavailable`; nunca usar el tiempo total
  de pared como sustituto de la duración de una etapa.
- Si una fuente crítica falla, entregar un borrador con la limitación visible y no
  publicar.
- No crear ni modificar scheduler/jobs, no delegar y no hacer escrituras en Jira o
  GitHub. Fechas/horas del informe: `Europe/Madrid`.
