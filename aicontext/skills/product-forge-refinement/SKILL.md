---
name: product-forge-refinement
description: "Flujo de refinamiento del squad Products Forge: extrae de la grabación/transcripción de un refi las tareas refinadas y sus acuerdos, las correlaciona con su Jira, completa la descripción (alcance, acuerdos y criterios de aceptación) y publica un resumen en el hilo del refinamiento."
---

# Product Forge: refinamiento

> **Invocación explícita obligatoria:** esta skill solo se ejecuta cuando el usuario la pide de forma explícita (p. ej. "resume el refi de hoy", "actualiza los Jira del refinamiento", "deja el resumen del refi en el hilo"). No la cargues por inferencia ni desde otra skill o subagente. Si no está claro que la petición sea explícita, no inicies el flujo por inferencia; pide una instrucción clara sin usar `question`.

Flujo que ejecuta el agente principal `product-forge-pana`, sin subagentes. Convierte un refinamiento (reunión con grabación y transcripción en Teams) en tres resultados: **Jira actualizados**, **estado de cada tarea correcto** y **resumen en el hilo del refi**. Por defecto funciona de forma no interactiva y aplica automáticamente los cambios rutinarios que estén respaldados con claridad por la reunión.

Skills de apoyo, no dupliques su contenido: `/teams-meeting-summary` (descarga de transcripciones), `/product-forge-teams` (lectura y publicación en Teams), `/product-forge-task-definition` (contenido funcional y rúbrica común de preparación de las tareas), `/product-forge-jira` (MCP de Jira) y `/jira-cli` (CLI de Jira, descripción en Wiki Markup y sprints).

## Disparadores típicos

"resume el refi de hoy", "qué se refinó en el refinamiento", "actualiza los Jira con lo del refi", "deja el resumen del refi en el hilo", "transcripción del último refi".

## Principios

- **Modo no interactivo por defecto.** Al pedir el procesamiento de un refinamiento, el usuario autoriza de forma recurrente: (a) aclarar descripciones y títulos de Jira existentes cuando la correlación y la definición funcional sean claras; (b) actualizar estado y estimación cuando la reunión lo respalde inequívocamente; (c) mover las tareas refinadas al siguiente sprint FUTURE de Products según el Paso 5; y (d) publicar el resumen en el hilo raíz. No uses `question` ni solicites confirmación para esos cambios rutinarios. Si el prompt pide preview, solo lectura, no publicar o modo interactivo, sigue esa indicación.
- **Límites de la autorización recurrente.** No crees Jira ni cambies asignados por iniciativa propia. No actualices un ticket cuya correlación con la reunión sea dudosa ni escribas decisiones no confirmadas. Ante falta de datos o ambigüedad, deja el campo/ticket sin modificar, registra la duda en el panel «Pendiente» del Jira cuando la correlación sea segura y en la salida del informe; si no hay ticket seguro, anótala en una sección final «Pendientes de verificar» con los enlaces disponibles. Continúa con las demás tareas claras. Solo pregunta con `question` si el usuario pide expresamente preguntas o modo interactivo.
- **La skill de definición no altera estas autorizaciones.** Sigue aplicando la escritura rutinaria autorizada aquí: aclarar descripciones, actualizar estados, estimaciones y sprint cuando la reunión lo respalde claramente, y publicar el resumen. Crear Jira solo si el usuario lo solicita expresamente; nunca cambiar asignados por iniciativa propia.
- **No inventes.** IDs de Jira, responsables, estimaciones y acuerdos salen de la transcripción, del chat, del Jira o de lo que diga el usuario. Lo que sea interpretación tuya (p. ej. a qué se refiere "los 3 popups"), no lo presentes como acuerdo: déjalo anotado como pendiente y continúa sin modificar ese aspecto.
- **Fechas y horas** en `Europe/Madrid` (la transcripción y las fuentes vienen en UTC).
- **Castellano de España** en todo, incluidos los textos que escribas en Jira y Teams.

## Paso 1: localizar la sesión y su hilo

Los refinamientos son reuniones de canal: cada una tiene un hilo raíz en «SQUAD Product Forge 🛠️» (`groupId` `1301738f-827e-48ec-8770-3f0922c1c295`, `channelId` `19:c2d93e0c05834c5f885f7ebbb2a82da8@thread.tacv2`). El squad tiene refis recurrentes distintos (p. ej. «🛠️ Refi - Product & SF» y «🛠️ Refi - Product Experience»), cada uno con su propio hilo.

1. Si el usuario pasa un enlace de Teams, usa su `parentMessageId` como raíz del hilo.
2. Si no, localiza la sesión en el calendario del día siguiendo `/teams-meeting-summary`. Si hay varias candidatas y el prompt no identifica cuál, no elijas por aproximación ni preguntes por defecto: anótalas y termina como «Pendiente de identificar sesión» sin cambios ni publicación.
3. Verifica con `/teams-meeting-summary` que la grabación corresponde al `eventId` y que `meeting.root_message_id` coincide con la raíz del hilo. No continúes sin grabación.

Gotchas medidos:

- Evita selectores de «última sesión» cuando existan varios refis. `recordings: []` significa que no hay transcripción disponible: informa de la limitación y termina sin cambios; no uses una sesión anterior.
- Para comandos y autenticación de Teams, sigue `/teams-meeting-summary` y `/product-forge-teams`.

## Paso 2: extraer la información del refinamiento

Fuentes, en este orden de peso:

1. **Transcripción:** descárgala con `/teams-meeting-summary`, guárdala fuera del contexto y lee todas las entradas de habla.
2. **Chat del refinamiento:** lee con `/product-forge-teams` los mensajes del hilo raíz durante la sesión. Usa enlaces, capturas y aclaraciones como evidencia y pista para correlacionar tareas con Jira.
3. **Glosario:** aplica la tabla «Correcciones fonéticas» de `repos/doc-pacman/docs/src/modules/business/pages/llm-glossary.adoc` (Bundle, LAG, MOCACO, Milestone, Prewarming…). La transcripción es ruidosa: frases sueltas, cortes y nombres mal reconocidos.

Qué extraer de cada bloque de conversación:

- Qué se quiere conseguir y por qué (problema).
- Decisiones de alcance (qué entra y qué queda fuera) y alternativas descartadas.
- Acuerdos técnicos concretos (contratos de API, campos, compatibilidad, dependencias entre front y back).
- Dudas abiertas y puntos a comprobar.
- Estimación, responsable y reparto.
- Tareas que **no** se refinaron (comentarios de pasada, temas ajenos como reuniones o incidencias), para no mezclarlas.
- Dudas que la transcripción o el chat no resuelven: conserva literalmente el punto abierto, sin convertirlo en decisión.

Descarta la conversación logística (esperas, conexión, bromas).

Al terminar la extracción, carga `/product-forge-task-definition` y úsala para agrupar por resultado funcional, clasificar cada tarea y redactar títulos y contenido. Esta skill aporta el estándar de contenido; este flujo conserva la orquestación, la correlación con Jira y las autorizaciones de escritura. No lances subagentes.

## Paso 3: separar las tareas y correlarlas con su Jira

Antes de crear, editar o transicionar cualquier Jira, carga `/product-forge-jira`; sus reglas prevalecen sobre cualquier otra guía de Jira.

1. Aplica la agrupación y clasificación de `/product-forge-task-definition`; después correlaciona cada tarea funcional con Jira. Una conversación puede contener varios resultados y varias conversaciones pueden referirse a la misma tarea.
2. Para cada tarea, prioriza los enlaces del hilo; si falta el enlace, busca por contenido siguiendo `/product-forge-jira` y `/jira-pacman`.
3. Lee la tarea y su descripción completa, además de estado, asignado, sprint y estimación, siguiendo la selección de campos y proyección de `/product-forge-jira`.
4. **Si no existe el Jira, no lo crees por defecto.** Anota la tarea como «Sin Jira» en la salida. Si el usuario solicita expresamente crearla, usa `/product-forge-task-definition` para el contenido y las skills técnicas de Jira para persistirla, respetando las reglas de autorización.
5. Si una correspondencia entre tarea e issue es dudosa, no modifiques el issue ni preguntes por defecto: anota la tarea y sus candidatos en «Pendientes de verificar» con enlaces y continúa con las demás.

## Paso 4: completar la descripción del Jira

Edita el **cuerpo del Jira, no un comentario**. `/product-forge-task-definition` es la única fuente para su estructura y contenido funcional; este paso añade solo las reglas de actualización y formato Jira específicas del flujo.

- Lee primero la descripción actual completa y trabaja sobre ella.
- Sigue `/product-forge-jira` y `/jira-cli` para formato Wiki Markup, conversiones y persistencia; no dupliques aquí esos detalles.
- **Descripción existente:** conserva el contexto válido y los acuerdos previos; no dupliques contenido. Para cualquier decisión editorial, incluida la estructura o el nivel de detalle, remite a `/product-forge-task-definition`.
- **Summary:** al crear, usa el título producido según `/product-forge-task-definition`. En una existente, actualízalo solo si no expresa la necesidad y la reunión respalda claramente un título mejor sin cambiar el alcance; si no, consérvalo.
- Añade acuerdos, alcance, dependencias o notas técnicas del refi solo si aportan información nueva, siguiendo las secciones opcionales de `/product-forge-task-definition`; no impongas paneles adicionales por sistema.
- **Omite el reparto de personas** en el Jira si el usuario lo pide. El responsable vive en el campo asignado, no en el texto.
- Para criterios, límites y pendientes, sigue `/product-forge-task-definition`; aplica el Wiki Markup necesario para destacar los pendientes.
- Anota los pendientes y conserva la incertidumbre según `/product-forge-task-definition`; su presentación en Jira sigue `/product-forge-jira`.
- Trata la estimación según el Paso 5 y las reglas técnicas de Jira; no añadas detalles de Story Points a la descripción.
- **Escritura automática, sin preview por defecto.** Cuando el issue esté correlacionado con seguridad y los acuerdos sean claros, conserva la descripción y aplica los cambios respaldados por la reunión, sin mostrar un antes/después ni pedir confirmación. Si el prompt pide preview/solo lectura, prepara y muestra la propuesta sin escribir. Si hay una duda de interpretación, no la resuelvas con una pregunta por defecto: deja el contenido sin modificar y registra la incertidumbre en «Pendiente»; solo consulta si el prompt pide modo interactivo.
- **Si el refi no refinó la tarea** (se dejó para después), no inventes alcance ni cambies título, estimación o asignación. Si se registra seguimiento, aplica `/product-forge-task-definition`; si no hay base funcional suficiente, deja la descripción intacta.

## Paso 5: estado, sprint y responsable

Estado final según el resultado del refinamiento. Para transiciones y verificación, sigue las skills técnicas de Jira.

| Situación | Estado |
|---|---|
| Refinada y estimada, lista para desarrollar | **Ready to Start** |
| Pendiente de refinar (se la lleva alguien a refinar) | **Refinement** |

- **Sprint por defecto (aplícalo en este paso, no lo dejes sin hacer):** las tareas refinadas van al **siguiente sprint FUTURE de Products**, el más próximo de la board (nombre tipo `Products/Wnn/Qn/yy-SPnnn`), también si abarcan varios artefactos. Si ya tienen sprint, déjalo y avisa. Localiza y verifica el sprint con Jira o `/jira-cli`; muévelo usando su ID numérico. Si no se puede determinar con seguridad, no lo muevas y anota el pendiente.
- **Asignación:** respeta el asignado actual. Solo asigna si el usuario lo pide y da el usuario de Jira exacto: la búsqueda de usuarios del MCP puede fallar y los nombres de pila son ambiguos (comprueba el squad en la sección `ProductForge` de `team.adoc`). Si el usuario dice «déjalo», no asignes.
- **Estimación:** extrae la votación/acuerdo explícito y actualiza Story Points aunque el issue ya tuviera una estimación distinta, si el refi acordó una nueva. Nunca la infieras. Si es ambigua (p. ej. «3 o 5»), conserva el valor y anota la duda en «Pendiente» y en el resumen final. Para la unidad de estimación, sigue `/product-forge-task-definition`.
- **Preparación:** para cada tarea, evalúa si está lista para empezar aplicando la rúbrica «Preparación para empezar» de `/product-forge-task-definition`, con la definición y la estimación explícita respaldadas por las fuentes. No infieras la preparación del estado Jira ni uses esta evaluación para cambiarlo; las transiciones siguen la tabla de este paso.
- Aplica la autorización recurrente descrita en «Modo no interactivo por defecto» a los cambios rutinarios autorizados. No crees tickets ni cambies asignados sin una petición expresa.

## Paso 6: resumen en el hilo del refinamiento

Publica **una respuesta en el hilo raíz verificado del refinamiento** usando `/product-forge-teams`.

Mantén la autorización y destino del flujo: publica automáticamente salvo petición de preview/solo lectura; no publiques si la sesión/hilo no está verificado o falla una fuente crítica. Sigue `/product-forge-teams` para validar, formatear y publicar el mensaje.

**Breve; el detalle está en el Jira.** Formato, por cada tarea refinada, en este orden:

```markdown
**Resumen del refi de hoy (dd/mm)**

**1. [PACMAN-NNN: título funcional](https://jira.inditex.com/jira/browse/PACMAN-NNN)**
- **Objetivo:** una frase.
- **Acuerdos:** los acuerdos principales, en pocas frases (no las viñetas anidadas; el conversor las aplana).
- **Estado Jira:** valor actualizado según el paso 5.
- **Preparación:** etiqueta de la rúbrica «Preparación para empezar» de `/product-forge-task-definition`. Añade una explicación breve si no está lista o no es concluyente.
- **Responsable:** nombre(s) y reparto si aplica (p. ej. «X (backend) e Y (frontend y API)»).

**2. [PACMAN-MMM: título](https://jira.inditex.com/jira/browse/PACMAN-MMM)**
- …

🤖 *Mensaje generado con IA*
```

- **Estado Jira** refleja el workflow actualizado según el paso 5. **Preparación** es una evaluación independiente y sigue la rúbrica de `/product-forge-task-definition`; no enumeres aquí sus etiquetas.
- Evita viñetas anidadas (el conversor las aplana) y tablas.

## Salida al usuario

Resume en la consola: tareas detectadas y su Jira (o «Sin Jira; no creado»), cambios hechos (descripción, estado, sprint), dudas pendientes y datos dejados sin modificar, y el enlace al mensaje publicado. Indica limitaciones (transcripción ruidosa o incompleta, sesión sin grabación, tareas sin correlación). Si el usuario pidió preview/solo lectura, dilo y confirma que no se hicieron cambios.
