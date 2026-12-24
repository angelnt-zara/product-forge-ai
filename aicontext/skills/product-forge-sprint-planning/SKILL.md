---
name: product-forge-sprint-planning
description: >-
  Evalúa la preparación y calidad de tareas de Product Forge para planificar un sprint.
  Usar al revisar tareas de un refinamiento, preparar el sprint activo o el siguiente,
  validar nuevas incorporaciones al activo o analizar un sprint indicado por nombre o ID.
---

# Planificación de sprints Product Forge

## Uso y límites

Revisar tareas con foco en contenido, no en el cumplimiento estricto de la plantilla. Usar `product-forge-task-definition` para evaluar la definición y seguir `product-forge-jira`, `jira-pacman` y `jira-cli` para consultar Jira. Apoyar al PO y al equipo; no decidir prioridad ni compromiso de sprint. Puede actualizar Epic Links por petición o confirmación del usuario; no cambiar automáticamente otros campos.

## Seleccionar el sprint

- Board Products: `81970`. Si se indica sprint o claves de tarea, limitar el análisis a ellos.
- Por defecto, revisar el sprint activo y el sprint FUTURE con la fecha de inicio más próxima. Si no existe un activo, decirlo; no sustituirlo por otro sprint sin indicarlo.
- Obtener todos los issues paginando hasta `total`; leer el detalle y la descripción de cada tarea, no solo el título o el estado.
- Excluir las subtareas de la tabla y de los recuentos del informe; su alcance y estimación se valoran en la tarea padre.

## Evaluar la preparación

- Usar `product-forge-task-definition` para evaluar el contenido funcional y asignar la preparación con la rúbrica «Preparación para empezar» de esa skill. No dupliques aquí sus criterios ni infieras acuerdos o estimaciones.
- Distinguir la preparación de la asignación al sprint: el equipo suele incluir en sprints FUTURE tareas cuyo alcance aún no está cerrado. Evaluarlas con la rúbrica común y señalar qué conviene resolver antes de que empiece el sprint, sin tratar su presencia en el sprint futuro como un error ni retirarlas automáticamente.
- Al arrancar el sprint, lo esperado es que las tareas estén refinadas. Si aún quedan dudas, destacarlas con su impacto y el trabajo de refinamiento pendiente, pero no tratarlas como un blocker estricto ni concluir que el sprint no puede arrancar por ese único motivo.
- El equipo no suele usar time-boxes para Spikes. Si el formato o proceso exige indicar uno, usar **3 días** como convención por defecto, sin pedir al usuario que lo decida.

## Comprobaciones opcionales

- En sprints no activos que se revisen, detectar tareas `Discarded` y señalarlas porque no aparecen en la vista de backlog. No cambiar su estado.
- Para tareas sin épica, sugerir épicas no cerradas de PACMAN con `sq#product`. Priorizar coincidencia funcional; tareas similares en sprints próximos son una pista, no prueba suficiente. Si el usuario pide o confirma la asignación, actualizar Epic Link y verificarlo.
- Sugerir una épica nueva solo si hay más de tres tareas con un objetivo funcional común y no son todo bugs. Crear una épica o vincular tareas solo por petición o confirmación explícita.

## Salida predeterminada

Presentar una tabla por sprint, sin columna de estado Jira, con este orden:

| Jira + título | Alcance | Preparación | SP | Épica |
|---|---|---|---:|---|

- Prefijar Jira + título con un icono según tipo: 🆕 `Historia`, 🪛 `Mejora Técnica`, 🐞 `Incidencia`/`Bug` y 🤔 `Spike`.
- En **Preparación**, usar en negrita el indicador y la etiqueta exactos definidos en la rúbrica común. Si hay una aclaración, decisión o evidencia pendiente, añadirla en la misma celda tras dos puntos, en 20–30 palabras como máximo. Si no hay nada pendiente, mostrar solo el indicador y la etiqueta; no añadir guion.
- Limitar **Alcance** a 20–30 palabras por celda. No crear una columna aparte para pendientes/impedimentos.
- Usar una tabla Markdown normal, una fila por tarea. No insertar HTML ni saltos de línea dentro de las celdas.
- En **Épica**, mostrar solo `PACMAN-NN: título`; si no hay épica, usar `—`. Marcar como **sugerida** cualquier épica propuesta que aún no se haya aplicado.
- Cerrar con el número de tareas por categoría de preparación de la rúbrica común; añadir aparte las `Discarded` detectadas en sprints futuros.
- Si se pide componer el sprint siguiente, separar las candidatas que cumplen el criterio de inicio de las que requieren trabajo previo; que una tarea necesite ese trabajo no impide por sí solo que esté asignada al sprint FUTURE. No inferir capacidad ni cambiar la selección.
- En la revisión de un sprint FUTURE, presentar el trabajo de definición que el equipo normalmente abordará antes del arranque; en la revisión del sprint que va a comenzar, mostrar lo que aún no esté cerrado y sus riesgos, sin convertirlo en una condición estricta para arrancar.
- Si el usuario pide otro formato o un análisis más concreto, seguir esa petición.
