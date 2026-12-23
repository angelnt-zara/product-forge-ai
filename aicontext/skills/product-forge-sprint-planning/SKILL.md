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

## Evaluar la preparación

- Comprobar que el título comunica el objetivo funcional. En mejoras técnicas, aceptar un enfoque técnico si expresa claramente la mejora buscada.
- Evaluar problema, alcance, comportamiento esperado, excepciones, criterios verificables, pendientes y evidencias. Dar prioridad al contenido sobre la forma; conservar y usar ejemplos concretos. No inventar acuerdos ni estimaciones.
- Considerar **Lista para empezar** solo si el alcance está definido al 100 % y tiene estimación explícita. El estado Jira no determina la preparación: una tarea en `Refinement` puede estar lista y una en `Ready to Start` puede no estarlo.
- Usar **Requiere estimación** si el alcance está completo pero faltan Story Points; **Requiere refinamiento** si falta definición; **Bloqueada** si una decisión o evidencia pendiente impide cerrar el alcance; **No concluyente** si las fuentes no permiten evaluarlo.
- Distinguir la preparación de la asignación al sprint: el equipo suele incluir en sprints FUTURE tareas pendientes de refinamiento. Es normal que su alcance aún no esté cerrado al 100 %; identificarlas como **Requiere refinamiento** y señalar qué conviene resolver antes de que empiece el sprint, sin tratar su presencia en el sprint futuro como un error ni retirarlas automáticamente.
- Al arrancar el sprint, lo esperado es que las tareas estén refinadas. Si aún quedan dudas, destacarlas con su impacto y el trabajo de refinamiento pendiente, pero no tratarlas como un blocker estricto ni concluir que el sprint no puede arrancar por ese único motivo.
- El equipo no suele usar time-boxes para Spikes. Si el formato o proceso exige indicar uno, usar **3 días** como convención por defecto, sin pedir al usuario que lo decida.

## Comprobaciones opcionales

- En sprints no activos que se revisen, detectar tareas `Discarded` y señalarlas porque no aparecen en la vista de backlog. No cambiar su estado.
- Para tareas sin épica, sugerir épicas no cerradas de PACMAN con `sq#product`. Priorizar coincidencia funcional; tareas similares en sprints próximos son una pista, no prueba suficiente. Si el usuario pide o confirma la asignación, actualizar Epic Link y verificarlo.
- Sugerir una épica nueva solo si hay más de tres tareas con un objetivo funcional común y no son todo bugs. Crear una épica o vincular tareas solo por petición o confirmación explícita.

## Salida predeterminada

Presentar una tabla por sprint, sin columna de estado Jira:

| Jira / título | Preparación | Alcance y criterios | Pendiente / impedimento | SP | Épica |
|---|---|---|---|---:|---|

- Limitar **Alcance y criterios** y **Pendiente / impedimento** a 20–30 palabras por celda; usar `—` si no aplica.
- En **Épica**, indicar la actual o una sugerencia marcada como **sugerida** hasta que se aplique. Si procede, incluir un título funcional sugerido junto al título actual.
- Cerrar con el número de tareas listas, por estimar, por refinar, bloqueadas o no concluyentes; añadir aparte las `Discarded` detectadas en sprints futuros.
- Si se pide componer el sprint siguiente, separar las candidatas listas de las candidatas pendientes de refinamiento antes del arranque; esa falta de cierre no impide por sí sola que estén asignadas al sprint FUTURE. No inferir capacidad ni cambiar la selección.
- En la revisión de un sprint FUTURE, presentar las tareas pendientes de refinamiento como trabajo que el equipo normalmente abordará antes del arranque; en la revisión del sprint que va a comenzar, mostrar las que aún no estén cerradas y sus riesgos, sin convertirlo en una condición estricta para arrancar.
- Si el usuario pide otro formato o un análisis más concreto, seguir esa petición.
