---
name: product-forge-refinement
description: "Flujo de refinamiento del squad Products Forge: extrae de la grabación/transcripción de un refi las tareas refinadas y sus acuerdos, las correlaciona con su Jira, completa la descripción (alcance, acuerdos y criterios de aceptación) y publica un resumen en el hilo del refinamiento."
---

# Product Forge: refinamiento

> **Invocación explícita obligatoria:** esta skill solo se ejecuta cuando el usuario la pide de forma explícita (p. ej. "resume el refi de hoy", "actualiza los Jira del refinamiento", "deja el resumen del refi en el hilo"). No la cargues por inferencia ni desde otra skill o subagente. Si no está claro que la petición sea explícita, no inicies el flujo por inferencia; pide una instrucción clara sin usar `question`.

Flujo que ejecuta el agente principal `product-forge-pana`, sin subagentes. Convierte un refinamiento (reunión con grabación y transcripción en Teams) en tres resultados: **Jira actualizados**, **estado de cada tarea correcto** y **resumen en el hilo del refi**. Por defecto funciona de forma no interactiva y aplica automáticamente los cambios rutinarios que estén respaldados con claridad por la reunión.

Skills de apoyo, no dupliques su contenido: `/teams-meeting-summary` (descarga de transcripciones), `/product-forge-teams` (lectura y publicación en Teams), `/product-forge-jira` (MCP de Jira) y `/jira-cli` (CLI de Jira, descripción en Wiki Markup y sprints).

## Disparadores típicos

"resume el refi de hoy", "qué se refinó en el refinamiento", "actualiza los Jira con lo del refi", "deja el resumen del refi en el hilo", "transcripción del último refi".

## Principios

- **Modo no interactivo por defecto.** Al pedir el procesamiento de un refinamiento, el usuario autoriza de forma recurrente: (a) completar descripciones de Jira existentes y claramente correlacionados con acuerdos explícitos; (b) actualizar estado, sprint o estimación solo cuando la decisión esté inequívocamente respaldada por la reunión y las reglas de esta skill; y (c) publicar el resumen en el hilo raíz de esa reunión. No uses `question` ni solicites confirmación para esos cambios rutinarios. Si el prompt pide preview, solo lectura, no publicar o modo interactivo, sigue esa indicación.
- **Límites de la autorización recurrente.** No crees Jira ni cambies asignados por iniciativa propia. No actualices un ticket cuya correlación con la reunión sea dudosa ni escribas decisiones no confirmadas. Ante falta de datos o ambigüedad, deja el campo/ticket sin modificar, registra la duda en el panel «Pendiente» del Jira cuando la correlación sea segura y en la salida del informe; si no hay ticket seguro, anótala en una sección final «Pendientes de verificar» con los enlaces disponibles. Continúa con las demás tareas claras. Solo pregunta con `question` si el usuario pide expresamente preguntas o modo interactivo.
- **No inventes.** IDs de Jira, responsables, estimaciones y acuerdos salen de la transcripción, del chat, del Jira o de lo que diga el usuario. Lo que sea interpretación tuya (p. ej. a qué se refiere "los 3 popups"), no lo presentes como acuerdo: déjalo anotado como pendiente y continúa sin modificar ese aspecto.
- **Fechas y horas** en `Europe/Madrid` (la transcripción y las fuentes vienen en UTC).
- **Castellano de España** en todo, incluidos los textos que escribas en Jira y Teams.

## Paso 1: localizar la sesión y su hilo

Los refinamientos son reuniones de canal: cada una tiene un hilo raíz en «SQUAD Product Forge 🛠️» (`groupId` `1301738f-827e-48ec-8770-3f0922c1c295`, `channelId` `19:c2d93e0c05834c5f885f7ebbb2a82da8@thread.tacv2`). El squad tiene refis recurrentes distintos (p. ej. «🛠️ Refi - Product & SF» y «🛠️ Refi - Product Experience»), cada uno con su propio hilo.

1. Si el usuario pasa un enlace de Teams, el `parentMessageId` es el hilo raíz.
2. Si no, lista el calendario del día y elige la sesión: `python3 -m teams calendar personal range --from <fecha> --to <fecha> --json` (la salida de `.data` es una lista de eventos). Si hay más de una sesión candidata y el prompt no identifica cuál, no elijas por aproximación ni preguntes por defecto: anota las reuniones candidatas y sus datos identificadores al final, no hagas cambios ni publiques sobre ninguna y termina como «Pendiente de identificar sesión». Pregunta cuál solo si el usuario pide modo interactivo.
3. Comprueba la sesión: `python3 -m teams meeting recordings --event "<eventId>" --json`. `meeting.root_message_id` debe coincidir con el hilo; `recordings` no debe estar vacío.

Gotchas medidos:

- **`--latest --query "refi"` puede elegir un día equivocado** (una sesión sin grabación o no celebrada) y es ambiguo si hay varios refis. Para no confundirte, usa el `eventId` del día concreto (`--event`).
- `recordings: []` significa que esa sesión no tiene grabación ni transcripción. Anótalo como limitación y termina sin cambios; **no descargues una sesión anterior**. Una grabación puede tardar en publicarse en el hilo.
- Ejecución: desde `runtimes/products`, `PYTHONPATH="$PWD/.opencode/skills/_shared/scripts" python3 -m teams …`.

## Paso 2: extraer la información del refinamiento

Fuentes, en este orden de peso:

1. **Transcripción:** `python3 -m teams meeting transcript --event "<eventId>" --no-filter --json > <fichero>` (volcar a un fichero temporal, no al contexto). `.data.entries[]` trae `time`, `name`, `speech`. Conviértelo a texto `hh:mm:ss Nombre: frase` y léelo entero.
2. **Chat del refinamiento:** los mensajes del hilo raíz durante la sesión (enlaces de Jira, capturas, aclaraciones). `python3 -m teams channel replies --team <GROUP_ID> --channel "<CHANNEL_ID>" --thread <rootId> --top 100 --json` devuelve un objeto `{parent, replies[]}`; ojo, corta en 50 respuestas (ver `/product-forge-teams`). Los enlaces de Jira publicados ahí son la primera pista de qué tarea es cada una.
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

## Paso 3: separar las tareas y correlarlas con su Jira

Antes de crear, editar o transicionar cualquier Jira, carga `/product-forge-jira`; sus reglas prevalecen sobre cualquier otra guía de Jira.

1. Agrupa el contenido en **tareas refinadas**: cada una es un tema con alcance propio. Una misma conversación puede repartirse en varias tareas, o varias conversaciones pueden ser la misma tarea.
2. Para cada tarea, busca su Jira:
   - Enlaces publicados en el hilo durante o justo después de la sesión (quién los publicó indica quién la lleva).
   - Búsqueda por texto/título con `jira_search` (JQL) en `PACMAN` con `labels = "sq#product"` si el enlace no aparece.
3. **Lee el Jira con `jira_get_issue` con `fields: "*all"`.** Con `fields: "summary,..."` la descripción llega `null` y puede parecer vacía. Comprueba título, descripción, estado, asignado, sprint y estimación (puntos de historia en `customfield_10866`).
4. **Si no existe el Jira, no lo crees por defecto.** Anota la tarea como «Sin Jira» en la salida con el resumen de alcance disponible. Solo crea un ticket si el prompt lo solicita expresamente, siguiendo `/product-forge-jira` y `/jira-pacman` (label `sq#product`, descripción con paneles sin color y sin encabezados) y las reglas de autorización aplicables.
5. Si una correspondencia entre tarea e issue es dudosa, no modifiques el issue ni preguntes por defecto: anota la tarea y sus candidatos en «Pendientes de verificar» con enlaces y continúa con las demás.

## Paso 4: completar la descripción del Jira

Edita el **cuerpo del Jira, no un comentario**, y respeta lo que ya hay (Contexto, Objetivo, criterios previos): complementa, no reescribas.

- Lee primero la descripción actual completa y trabaja sobre ella.
- Formato Wiki Markup con **paneles** (`{panel:title=…}…{panel}`), sin color de fondo, sin `h1.`–`h6.`, una línea en blanco entre paneles (ver `/product-forge-jira`).
- **Si el Jira ya usa encabezados `h2.`, conviértelos a paneles** (una sección = un panel con su título), conservando el texto original. Es posible leer la descripción en bruto por REST (`curl -H "Authorization: Bearer $ITX_MCP_JIRA_TOKEN" …/rest/api/2/issue/<KEY>?fields=description`) para transformarla con un script y no copiarla a mano.
- **El equipo suele haber escrito ya la descripción** (contexto, objetivo, criterios). En ese caso añade solo lo que aporta el refi (acuerdos, criterios nuevos) y actualiza las notas que el refi resuelva; no dupliques lo existente.
- Añade (o amplía) un panel **«Alcance acordado en el refinamiento (dd/mm/aaaa)»** con lo discutido y decidido:
  - Motivación o problema adicional, si aporta.
  - Alcance: qué entra y qué queda explícitamente fuera.
  - Acuerdos técnicos: contratos (API en `{noformat}`, sin comentarios inline que lo hagan inválido), compatibilidad y deprecaciones, dependencias.
  - Debate relevante y decisiones (p. ej. «no se adelanta el rediseño de diseño»).
- **Omite el reparto de personas** en el Jira si el usuario lo pide. El responsable vive en el campo asignado, no en el texto.
- Ajusta el panel **«Criterios de finalización»** como **criterios de aceptación**: concretos, verificables y alineados con el alcance acordado (API, frontal, compatibilidad, fuera de alcance). Si ya había una propuesta o decisión (p. ej. «reutilizar los tooltips existentes»), refléjala; sustituye los criterios que ya no apliquen. Cita los sitios concretos donde debe verse reflejada la información.
- **Temas pendientes:** sácalos a un panel propio **«Pendiente»** (sin color de fondo) y resáltalos en el texto: cada punto en negrita y color ámbar, `* {color:#FFAB00}*Texto del pendiente*{color}`. El wiki de Jira solo colorea el texto (no admite fondo tipo rotulador) y el amarillo puro no se lee sobre blanco. Incluye ahí lo que el refi dejó abierto (scope por recibir, confirmaciones con negocio, dudas de alcance, refinar o estimar después). Si algo se deja deliberadamente como pendiente a petición del usuario, déjalo ahí en vez de decidirlo.
- **No escribas la estimación en la descripción.** Va solo en el campo de story points (`customfield_10866`); compruébalo y, si falta, actualízalo. Un «estimarla» pendiente sí puede constar en «Pendiente».
- **Claro y conciso:** lista de viñetas, sin prosa larga. El detalle completo es del Jira.
- Escribe el texto en un fichero UTF-8 y actualiza con la CLI (el MCP no trata bien Wiki Markup): `python3 -m jira issue update-description --issue PACMAN-NNN --file <fichero>` (requiere VPN y `ITX_MCP_JIRA_TOKEN`; límite 32 767 caracteres). La CLI verifica el resultado.
- **Escritura automática, sin preview por defecto.** Cuando el issue esté correlacionado con seguridad y los acuerdos sean claros, conserva la descripción y aplica los cambios respaldados por la reunión, sin mostrar un antes/después ni pedir confirmación. Si el prompt pide preview/solo lectura, prepara y muestra la propuesta sin escribir. Si hay una duda de interpretación, no la resuelvas con una pregunta por defecto: deja el contenido sin modificar y registra la incertidumbre en «Pendiente»; solo consulta si el prompt pide modo interactivo.
- **Si el refi no refinó la tarea** (se dejó para después), añade solo un panel breve de seguimiento y el panel «Pendiente», sin inventar alcance. No toques título, estimación ni asignación salvo que lo pida.

## Paso 5: estado, sprint y responsable

Estados de PACMAN (transiciones obtenidas con `jira_get_transitions` y aplicadas con `jira_transition_issue`; verifica siempre el estado resultante con `jira_get_issue`):

| Situación al terminar el refi | Estado | Transición |
|---|---|---|
| Refinada y estimada, lista para desarrollar | **Ready to Start** | `121` |
| Pendiente de refinar (se la lleva alguien a refinar) | **Refinement** | `111` |

- **Sprint por defecto (aplícalo en este paso, no lo dejes sin hacer):** las tareas refinadas van al **siguiente sprint de Products** (el sprint en estado FUTURE más próximo de la board de Products, nombre tipo `Products/Wnn/Qn/yy-SPnnn`). Si ya tienen sprint, déjalo y avisa. Localiza el sprint con `jira_search` (JQL con `sprint in futureSprints()` y `labels = "sq#product"`) o con `/jira-cli` (`python3 -m jira sprint overview --sprint-id <id>` para verificarlo) y asígnalo con `python3 -m jira sprint move-to-sprint --sprint-id <id> …` (ID numérico, nunca el nombre). Si no se puede determinar con seguridad, no muevas la tarea y anota el sprint pendiente de verificar.
- **Asignación:** respeta el asignado actual. Solo asigna si el usuario lo pide y da el usuario de Jira exacto: la búsqueda de usuarios del MCP puede fallar y los nombres de pila son ambiguos (comprueba el squad en `team.adoc`, sección «ProductForge»; Elias Ferreiro Borreiros se considera siempre miembro). Si el usuario dice «déjalo», no asignes.
- **Estimación:** si la tarea quedó estimada inequívocamente en la reunión y el Jira no tiene puntos, actualiza el campo de story points. Si la transcripción es ambigua (p. ej. «3 o 5»), no la cambies; anota la duda en «Pendiente» y en el resumen final. No preguntes salvo que el usuario pida modo interactivo.
- Aplica la autorización recurrente descrita en «Modo no interactivo por defecto» a los cambios rutinarios autorizados. No crees tickets ni cambies asignados sin una petición expresa.

## Paso 6: resumen en el hilo del refinamiento

Publica **una respuesta en el hilo raíz del refinamiento** (el mismo del Paso 1), con `publish.py` de `/product-forge-teams` (nunca con `teams channel reply`: no soporta cursiva ni código):

```bash
python3 .opencode/skills/product-forge-teams/scripts/publish.py reply \
  --team 1301738f-827e-48ec-8770-3f0922c1c295 \
  --channel "19:c2d93e0c05834c5f885f7ebbb2a82da8@thread.tacv2" \
  --thread <rootId> --message-file <fichero.md>
```

Reglas: escribe el mensaje en un fichero y valídalo con `--dry-run`. Por defecto, publícalo automáticamente en el hilo raíz verificado del refinamiento, sin mostrar preview previa ni pedir confirmación; la autorización recurrente está descrita en «Modo no interactivo por defecto». Si el prompt pide preview/solo lectura, muestra el borrador validado y no publiques. Si pide otro destino, úsalo solo si corresponde al mensaje y queda explícitamente indicado. No publiques si la sesión/hilo no se ha verificado con seguridad o falla una fuente crítica. No se puede editar ni borrar después. Termina siempre con `🤖 *Mensaje generado con IA*` como última línea. Sin corchetes en el texto de los enlaces (`PACMAN-NNN: título`).

**Breve; el detalle está en el Jira.** Formato, por cada tarea refinada, en este orden:

```markdown
**Resumen del refi de hoy (dd/mm)**

**1. [PACMAN-NNN: título](https://jira.inditex.com/jira/browse/PACMAN-NNN)**
- **Objetivo:** una frase.
- **Acuerdos:** los acuerdos principales, en pocas frases (no las viñetas anidadas; el conversor las aplana).
- **Estado:** refinada y estimada (N), pendiente de empezar (Ready to Start) | pendiente de refinar (Refinement).
- **Responsable:** nombre(s) y reparto si aplica (p. ej. «X (backend) e Y (frontend y API)»).

**2. [PACMAN-MMM: título](https://jira.inditex.com/jira/browse/PACMAN-MMM)**
- …

🤖 *Mensaje generado con IA*
```

- **Estado:** «pendiente de empezar» si ya está refinada y estimada; «pendiente de refinar» si se la ha llevado alguien para refinarla.
- Evita viñetas anidadas (el conversor las aplana) y tablas.

## Salida al usuario

Resume en la consola: tareas detectadas y su Jira (o «Sin Jira; no creado»), cambios hechos (descripción, estado, sprint), dudas pendientes y datos dejados sin modificar, y el enlace al mensaje publicado. Indica limitaciones (transcripción ruidosa o incompleta, sesión sin grabación, tareas sin correlación). Si el usuario pidió preview/solo lectura, dilo y confirma que no se hicieron cambios.
