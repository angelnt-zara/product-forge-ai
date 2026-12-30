---
name: product-forge-task-definition
description: >-
  Define or review PACMAN Jira task content with a consistent, functional focus.
  Use when converting Teams transcripts/chats or refinement agreements into task
  titles, context, objectives and acceptance criteria, or auditing task descriptions.
  Jira mechanics and writes belong to the invoking workflow and technical Jira skills.
---

# Definición funcional de tareas Product Forge

## Uso y límites

Convertir acuerdos de Teams, peticiones o tareas existentes en definiciones claras del
problema, valor funcional y comportamiento esperado. Esta skill guía el **contenido**:
no crea, modifica ni publica por sí misma. Para operar Jira, seguir el flujo invocador y
`product-forge-jira`, `jira-pacman` y `jira-cli`.

Opera sobre un ticket cada vez. La propuesta, agrupación o asignación de épicas corresponde al PO y al flujo de planning.

## Método

1. Extraer la necesidad y por qué se requiere el desarrollo, quién o qué está afectado,
   el comportamiento esperado y el alcance,
   excepciones, decisiones, pendientes y estimación explícita. Distinguir acuerdos finales
   de propuestas o alternativas exploratorias.
2. Agrupar por resultado funcional. Si el mismo resultado requiere varios artefactos o
   servicios, definir por defecto **un único Jira end to end**, con criterios para cada parte.
   Crear subtareas solo si son unidades independientes o se solicita el desglose. La estimación
   de alcance end to end pertenece al padre.
3. Comprobar si ya existe un Jira equivalente y revisar enlaces/contexto. Si el comportamiento
   acordado sigue fallando aunque el ticket anterior esté cerrado, definir un bug de seguimiento
   y relacionarlo; no reabrir ni duplicar el anterior automáticamente.
4. Clasificar, redactar y pasar la lista de calidad antes de entregar o escribir.

## Tipo de tarea

| Tipo | Cuándo usarlo | Enfoque |
|---|---|---|
| **Historia** | Nueva capacidad o cambio funcional solicitado por negocio. | 100 % funcional: necesidad, valor y comportamiento observable. |
| **Incidencia/Bug** | El código incumple el comportamiento acordado o esperado, incluida una implementación incompleta. | Describir comportamiento actual incorrecto, impacto y resultado esperado. Relacionar el trabajo previo si existe. |
| **Mejora Técnica** | No hay impacto funcional directo: rendimiento, refactor o deuda técnica. | Explicar el problema técnico y la mejora de calidad esperada. |
| **Spike** | Investigación de entidad propia para reducir una incertidumbre funcional relevante que requiere un esfuerzo sustancial. | Delimitar la pregunta que se investigará, alcance, límites y resultado esperado de la investigación. |

No elegir tipo por repositorio, esfuerzo o número de servicios. Un ajuste solicitado por
negocio es Historia; una desviación del comportamiento acordado es Bug.

Reservar **Spike** para investigaciones grandes, no para el refinamiento habitual de una
Historia, Bug o Mejora Técnica. Antes de proponerlo, intentar acotar la tarea principal; si
queda una incertidumbre que exige investigación separada, el Spike debe declarar qué pregunta
resuelve y qué entregable permitirá decidir los siguientes pasos. No crear Spikes con alcance
genérico como «investigar la solución».

## Título y cuerpo

- El título expresa el problema o valor con una acción observable: «Evitar que…», «Permitir…»,
  «Mantener…» o «Mostrar…». Evitar títulos que solo nombren una operación técnica («Añadir
  un filtro en X», «Modificar el mapper»).
- **Alcance válido:** el Contexto justifica por qué hace falta el desarrollo, quién o qué está
  afectado y cuál es la necesidad, impacto, riesgo u obligación. La solución propuesta por sí sola
  no justifica el alcance. Para una Mejora Técnica, explicar el problema de calidad u operación y
  por qué importa; para un Spike, la incertidumbre y qué decisión permitirá tomar.
- Si queda una decisión que afecta al alcance, anteponer un panel **Pendiente de alcance** (sección cero) que diga qué decisión falta. Marcar como provisionales el objetivo o los criterios que dependan de ella; no presentar una hipótesis como acuerdo.
- Incluir siempre estas secciones, en este orden y cada una en su propio panel Jira `{panel:title=Nombre de la sección}...{panel}`; no presentarlas como encabezados (`h2.`, `##`, etc.). Para la sintaxis y las reglas completas de formato, seguir `product-forge-jira`:
  1. **Contexto**: situación funcional, quién se ve afectado y por qué hace falta el cambio.
  2. **Objetivo**: resultado concreto, comprensible sin conocer el código.
  3. **Criterios de aceptación**: condiciones observables y verificables que demuestran el resultado.
- Al resolverse una decisión, actualizar el cuerpo para reflejarla y retirar el pendiente ya resuelto; no dejar contradicciones entre paneles.
- Añadir después solo las secciones necesarias —por ejemplo, **Evidencias y casos de prueba**, Alcance, Acuerdos, Dependencias o Consideraciones de implementación— y separar los requisitos funcionales del detalle técnico.
- Los criterios cubren comportamiento esperado, inclusión/exclusión y casos relevantes. Evitar
  frases vagas («funciona correctamente») y pasos de implementación como criterios de aceptación.

## Evidencia y Jira

- Priorizar acuerdos explícitos y finales sobre ideas tentativas. Contrastar transcripción, chat,
  tickets y enlaces disponibles; corregir errores de voz solo cuando el contexto lo confirme.
- No inventar alcance, acuerdos, responsables ni estimaciones. Anotar dudas no resueltas como
  pendientes; si impiden definir el comportamiento, dejarlo bloqueado o pedir aclaración según
  el modo del flujo.
- No inferir el porqué de la existencia de una petición o PR. Si falta la justificación, dejarla
  pendiente; si las fuentes no permiten determinarla, clasificar la preparación como no concluyente.
- Aportar evidencias o casos concretos de reproducción cuando estén disponibles, en una sección extra. Al normalizar un ticket, conservar sus ejemplos y datos concretos; no retirarlos por estilo o concisión. Solo retirarlos si han dejado de ser válidos y hay instrucción explícita para hacerlo. Si su validez es dudosa, señalarlo sin borrarlos.
- Extraer estimaciones solo de una votación o acuerdo explícito; no inferirlas de la conversación
  informal ni narrarlas en el cuerpo de la tarea. La persistencia de estimaciones y demás campos
  sigue las skills de Jira.
- Esta skill fija el estándar de contenido, no decide permisos de escritura ni los detalles de
  proyecto, épica, asignación, sprint o formato de Jira. Eso corresponde al flujo invocador y a
  `product-forge-jira`, `jira-pacman` y `jira-cli`.

## Preparación para empezar

Cuando el flujo solicite evaluar si una tarea está lista, clasificar su **preparación** con estas
categorías. Basarse en la definición funcional, las evidencias disponibles y una estimación explícita;
no inferir acuerdos ni estimaciones.

- **✅ Lista para empezar**: necesidad y porqué justificados, alcance definido al 100 % y estimación explícita.
- **💬 Requiere refinamiento**: falta justificar la necesidad o concretar el alcance o el comportamiento esperado.
- **🔢 Requiere estimación**: alcance completo, pero sin estimación explícita.
- **⚠️ Bloqueada**: una decisión o evidencia pendiente impide cerrar el alcance.
- **❔ No concluyente**: las fuentes disponibles no permiten evaluar la preparación.

Aplicar **Bloqueada** cuando exista un impedimento concreto que impida cerrar el alcance; usar
**No concluyente** cuando la evidencia disponible no permita determinar la preparación. Si el
alcance sigue incompleto sin ese impedimento, usar **Requiere refinamiento**.

La preparación es una evaluación del contenido, no el estado del workflow de Jira ni la decisión de
incluir o mantener la tarea en un sprint. El estado Jira puede ser distinto y no determina esta
clasificación. No cambiar campos de Jira por aplicar esta rúbrica; las acciones corresponden al
flujo invocador.

## Comprobación final

- ¿El título comunica el problema/valor funcional?
- ¿El Contexto explica por qué se requiere el desarrollo, a quién afecta y cuál es su impacto o necesidad?
- ¿El tipo refleja si es funcionalidad nueva, incumplimiento o mejora sin impacto funcional?
- Si es Spike, ¿la investigación es sustancial, tiene pregunta y alcance claros y no es solo
  refinamiento de otra tarea?
- ¿Están Contexto, Objetivo y Criterios de aceptación, en ese orden?
- ¿Está cada sección dentro de su panel Jira, sin usar encabezados para separarla?
- ¿El pendiente de alcance, si existe, aparece al principio y distingue acuerdos de hipótesis?
- ¿Los criterios se pueden verificar desde el resultado observable?
- ¿Se conservan los ejemplos concretos y se incluyen evidencias reproducibles disponibles?
- ¿Un alcance entre servicios está unido bajo un resultado end to end?
- ¿Se han preservado la evidencia, los pendientes y la estimación sin inventar datos?
- Si el flujo solicita evaluar la preparación, ¿se ha aplicado la rúbrica de esta sección sin
  confundirla con el estado Jira?

Para calibrar el nivel esperado, consultar [los ejemplos del refinamiento del 23/12/2026](references/refinement-examples.md).
