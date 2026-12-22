---
name: product-forge-incidencias
description: >-
  Recopila, clasifica y presenta incidencias y temas pendientes de Product Forge
  a partir de Teams y Jira. Usar para incidencias/temas pendientes o como fuente
  del informe combinado Daily Product Forge.
---

# Product Forge: incidencias

## Modos

- **Informe independiente:** solo ante petición explícita. Barrido propio de 16 canales para los últimos 7 días; conserva la publicación habitual en `[INCIDENCIAS] Product Forge 🛠️` (`19:c464808cd0a54e2ba8ee742d995f2341@thread.v2`), con la autorización recurrente. Respetar preview, no publicar, modo interactivo y destino alternativo cuando se pidan; no publicar si falla una fuente crítica o la validación.
- **Fuente de la daily:** solo cuando la orquestación `/product-forge-daily-report` la invoca. Consume su snapshot compartido; no inicia otra recogida de Teams ni publica.

## Recogida

- Independiente: barrido de 16 canales con ventana predeterminada de 7 días. Daily: consumir el snapshot compartido, sin otro barrido. `scripts/barrido.py` aplica los filtros y la memoria y genera `indice.txt`; si la memoria no se valida, abortar.
- Lee el índice una vez, selecciona todos los candidatos y pide su texto en **una sola invocación** de `scripts/detalle.py`. Incluye los candidatos de la daily compartida; usa el detalle local, no otra lectura de Teams. Revisa también los metadatos `excluidos` y conserva incertidumbres de relevancia.
- Aplicar la relevancia por canal de `clasificacion.md`; `barrido.py`/`extract_channel.py` implementan esos filtros.
- Jira: búsqueda combinada y paginada de abiertos de la ventana activa más tickets creados en el mes. Para ITSMECOM citado, reutiliza resultados existentes y consulta los que falten por estado y equipo asignado. Un ticket fuera de `jsdsoportepacman` no se lista ni se clasifica. Comentarios recientes solo de abiertos pertinentes; descripción únicamente si falta información esencial.
- JQL independiente: abiertos de los últimos 7 días. JQL daily: misma consulta más los tickets creados desde el día 1 del mes, aunque estén cerrados. Incluir `priority` porque la clasificación de las solicitudes de servicio la necesita:

  ```jql
  project = ITSMECOM AND labels = C-PacmanProduct
    AND "Equipo Asignado" in (jsdsoportepacman)
    AND issuetype in (Incidente, "Solicitud de servicio")
    AND ((status not in (Resolved, Cerrado, Cancelado)
      AND (created >= <activa> OR updated >= <activa>)) OR created >= <inicio_mes>)
  ORDER BY created ASC
  ```

  Aplicar la selección de campos, paginación y proyección de `/product-forge-jira`.
- PRs: usa `scripts/prs.py` en lote para los hilos candidatos. Deduplica por repositorio y número; `DESCONOCIDO` no permite concluir que la PR esté cerrada o aprobada. No revises diffs ni emitas veredictos de revisión.
- ITSMECOM citado: `scripts/itsmecom.py` extrae claves del barrido sin releer Teams; verificar por estado y equipo, nunca por etiquetas. Reutilizar la búsqueda principal y seguir `/product-forge-jira` para las claves ausentes. No duplicar el hilo y su ticket si son el mismo asunto.

## Cierre y memoria

Decide el estado a partir de las respuestas del propio hilo y del Jira relacionado. Aplica las reglas de cierre, reapertura y acuses de `clasificacion.md`; el ticket se contrasta por estado y equipo asignado.

No consultar el chat de Incidencias ni informes previos. La issue privada `inditex/mic-pacmanproducts#51080`, leída por `barrido.py`, es solo un **fallback de supresión**: oculta la identidad exacta `team_id + channel_id + root_id` hasta que haya actividad posterior; no demuestra el estado del hilo. Si un cierre fuera del hilo no está registrado, no inferirlo: marcarlo como no concluyente. Añadir o retirar memoria requiere petición explícita; la daily no la modifica.

## Clasificación y salida

- Aplicar la escala de cinco niveles, recurrencia y dudas de `clasificacion.md`; aplicar el triaje de propiedad de `triaje-escalado.md`. Recomendar reasignaciones, nunca ejecutarlas por iniciativa propia.
- Independiente: alcance y resumen por canal; cinco bloques (hilos externos, incidencias, consultas, hilos internos con PR abierta, hilos externos resueltos), omisiones y dudas. Deduplicar hilo/ticket y mantener numeración continua; la autorización recurrente permite publicar en el chat indicado arriba. Para la daily, seguir `/product-forge-daily-report` y no publicar salvo petición explícita.
- Cada línea independiente lleva criticidad y atención, fecha, enlace y contacto del squad si existe. Respetar los criterios y el orden de `clasificacion.md`; el detalle de mal escalado sale de `triaje-escalado.md`.
- Fechas en `Europe/Madrid`. Usar enlaces Jira/Teams/PR como evidencia. La publicación y el pie de IA siguen `/product-forge-teams`.

## Consulta de scripts

```bash
python3 .opencode/skills/product-forge-incidencias/scripts/barrido.py <desde_iso_utc> <salida_dir>
python3 .opencode/skills/product-forge-incidencias/scripts/detalle.py <salida_dir> <id> [<id> ...]
python3 .opencode/skills/product-forge-incidencias/scripts/prs.py <salida_dir> --json
python3 .opencode/skills/product-forge-incidencias/scripts/itsmecom.py <salida_dir>
```
