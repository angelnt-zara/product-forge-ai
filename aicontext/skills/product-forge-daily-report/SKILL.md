---
name: product-forge-daily-report
description: >-
  Orquesta el informe manual combinado de incidencias y sprint de Product Forge
  con una lectura compartida de Teams, métricas y un mensaje Markdown para Teams.
  Usar solo ante una petición explícita de daily, guion o informe para la daily.
---

# Daily Product Forge

## Límites

- Cargar `/product-forge-incidencias`, `/product-forge-sprint-status` y las skills de Jira, GitHub y Teams usadas.
- Una sola orquestación y un único barrido de los 16 canales. Sin subagentes, escrituras Jira/GitHub, jobs ni ejecución desatendida.
- Destino piloto: `48:notes`. Enviar solo si el usuario pide publicar allí en esta ejecución y se cumplen las confirmaciones de Teams.

## Flujo

1. Crear un temporal bajo `$PWD/.aicontext/deliverables/`; guardar plantilla v4 y `started_at`.
2. En paralelo: sprint activo del board `81970`, búsqueda ITSMECOM según `/product-forge-incidencias` y un `barrido.py` compartido desde la fecha local más antigua entre hoy−30 días y el primer día del mes, convertida a UTC. Para obtención, paginación y compactación de Jira, seguir `/product-forge-jira` y las skills fuente; no devolver payloads Jira completos al contexto.
3. Obtener issues padre según `/product-forge-sprint-status` y buscar PRs una vez por clave. Filtrar raíces de sprint offline desde el snapshot; seleccionar incidencias y raíces de sprint y llamar a `detalle.py` una sola vez con su unión.
4. Verificar claves ITSMECOM citadas por estado y `Equipo Asignado`, reutilizando los resultados de la búsqueda principal y consultando solo las claves ausentes. Leer comentarios solo de tickets abiertos pertinentes y usar `/product-forge-jira` para recuperar los tres más recientes. No leer comentarios de tickets cerrados o fuera de la cola si solo se necesita verificar estado/equipo. Descripción solo si falta información esencial. Deduplicar PRs; leer checks una vez por PR abierta única del sprint.
5. Clasificar y decidir cierres con Jira y los propios hilos. No consultar el chat de Incidencias ni informes anteriores; no modificar la memoria de omitidos.
6. Redactar un único mensaje Markdown plano —sin tablas ni listas anidadas— con `Daily Product Forge · <fecha>`, `Incidencias` y `Sprint Status <nombre>, <día>`, en ese orden. Última línea: `🤖 *Mensaje generado con IA*`. No guardar fichero HTML; `publish.py` genera el render HTML transitorio para Teams.
7. Guardar `daily-product-forge-<fecha>.md` y validar una vez:

   ```bash
   python3 .opencode/skills/product-forge-teams/scripts/publish.py chat \
     --chat 48:notes --message-file <fichero.md> --dry-run
   ```

   El dry-run no publica ni valida en Teams. Para compartir allí el borrador o el informe, exigir petición explícita en esta ejecución y respetar la confirmación interactiva. No publicar si falla una fuente crítica o la validación.

## Métricas

- Usar `daily_metrics.py --template`; conservar todos los `STEP_NAMES` v4 y marcar `skipped` lo no usado.
- Medir lotes MCP con timestamps de pared dentro de `execute`. Medir scripts, CLI y fallbacks REST con `scripts/daily_timing.py`; no lanzar comandos auxiliares sin wrapper. Guardar stdout/stderr solo en el temporal y proyectar respuestas a los campos necesarios antes de devolverlas al contexto.
- Fases secuenciales: triage, correlaciones, clasificación, composición/validación y `metrics_preparation`. Marcar inicio/fin inmediatamente; cerrar antes de otra herramienta. Registrar la misma ventana de `detalle.py` en incidencias y respuestas de sprint; la unión de spans no duplica el wall total.
- Si un límite no se midió, duración `unavailable`, nunca estimada. No registrar mensajes, nombres, títulos, claves, URLs, comandos ni cuerpos en métricas.
- Anexar v4 a `$PWD/.aicontext/deliverables/product-forge-daily-metrics.jsonl`; conservar Markdown y JSONL y limpiar solo el temporal. Mostrar fuera del mensaje pared, herramientas, fases, solape, cobertura y mayores huecos. No evaluar el objetivo de 1–2 minutos hasta tres ejecuciones completas.
