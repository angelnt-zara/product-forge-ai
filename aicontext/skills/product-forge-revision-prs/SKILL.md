---
name: product-forge-revision-prs
description: "Flujo de PR para el squad Products Forge: descubrir hilos que piden revisión, revisar una PR y avisar al squad de una PR propia."
---

# Product Forge: revisión de PR

> **Invocación explícita obligatoria:** esta skill solo se ejecuta cuando el usuario la pide de forma explícita. No la cargues ni ejecutes por inferencia, por coincidencia con la descripción ni desde otra skill o subagente. Si no está claro que la petición sea explícita, no inicies el flujo por inferencia; pide una instrucción clara sin usar `question`.

Flujo con tres modos que ejecuta el agente principal `product-forge-pana`. Son independientes y se pueden encadenar:

1. **Descubrir** los hilos de Teams que piden al squad la revisión de una PR (modo A).
2. **Revisar** una PR concreta contra los bloques de foco de [criterios.md](criterios.md) (modo B).
3. **Avisar al squad** de una PR propia (abierta por el usuario o por el agente) para que la revise (modo C). Es el sentido inverso de A y B: en lugar de atender peticiones de revisión, las origina.

El modo predeterminado es **no interactivo**: no uses `question` ni esperes confirmaciones. En modo A solo consulta. En modo B no interactivo/desatendido, la review de GitHub y el resumen de Teams que define este flujo quedan autorizados dentro de su propósito y alcance, sin autorización repetida ni confirmación por ejecución. En modo interactivo, publica solo si la petición lo solicita o el usuario confirma. El modo C publica cuando el prompt solicita expresamente avisar al squad. **Nunca apruebes una PR** sin autorización expresa para aprobar esa PR concreta.

**Título de las sesiones desatendidas:** el job usa como título por defecto `[Auto] PR Review`. En una ejecución automática de revisión, cuando quede identificado **un único hilo raíz de Teams** como origen, renombra la sesión actual a `[Auto] PR Review - <título del hilo>`. Usa el título del post raíz, no el título de la PR; elimina saltos de línea y recorta el resultado si hace falta. Renombra solo la sesión actual con `tools.opencode.session_rename` (sin `sessionID`). Si no se identifica un único hilo, o la herramienta no está disponible, conserva el título base `[Auto] PR Review` y continúa sin bloquear la revisión. No cambies otros títulos ni sesiones.

Skills de apoyo: `/product-forge-teams` (lectura de canales), `/product-forge-github` (`gh`, miembros del squad), `/product-forge-jira` (MCP de Jira) y `/product-forge-task-definition` (contenido funcional del ticket). No dupliques su contenido aquí.

## Disparadores típicos

- Modo A: "qué PR nos piden revisar", "hilos de revisión de PR", "PR pendientes de revisar", "revisiones pendientes en los canales".
- Modo B: "revisa esta PR", "revisa <URL de PR>", "análisis crítico de la PR", "¿cumple la PR el Jira?".
- Modo C: "publica la PR en el canal del equipo", "avisa al squad de la PR", "notifica la PR abierta", "pide revisión de la PR", "publica las PR que acabamos de abrir".
- Encadenado: "busca las PR que nos piden revisar y revísalas".

## Modo A: descubrir hilos que piden revisión

Un único comando, sin subagentes ni extractores a mano. Lee SOLO tres canales (SQUAD Product Forge, PRs y PACMAN Contributors) y aplica las reglas acordadas con el usuario:

```bash
python3 .opencode/skills/product-forge-revision-prs/scripts/hilos_pr.py <desde_iso> [--salida DIR] [--json] [--autor-hilo {equipo,externo}]
```

Ejecútalo desde el directorio de trabajo del agente, el que contiene `.opencode/` (p. ej. `runtimes/products`; no desde la raíz de `app-pacman`, donde `python3 -m teams` no encuentra el paquete) y con `PYTHONPATH="$PWD/.opencode/skills/_shared/scripts"` si invocas el CLI `teams` directamente, y con `az login` y `gh auth` activos. Si el usuario no da rango, usa **45 días** hacia atrás y dilo. Tarda ~20 s.

Un hilo entra en la lista si está en uno de esos tres canales y enlaza una PR abierta de un repositorio gestionado por el squad. Por defecto se incluyen tanto los hilos iniciados por miembros del squad como los iniciados por personas externas; el autor del hilo no es un filtro implícito:

1. **PR enlazada en el hilo:** basta con que el hilo incluya un enlace a una PR; no hace falta que el texto mencione ProductForge, el squad ni PACMAN Contributors. La pertenencia al canal ya establece el contexto de la notificación.
2. **Estado:** se incluyen PR en estado `OPEN`, también si están en borrador. El borrador, `reviewDecision=APPROVED` o que el squad ya haya respondido no excluyen el hilo: presenta esos datos para que el equipo decida si hace falta revisarlo.
3. **Repo propio:** por defecto solo se consideran las PR de repos de los que el squad es responsable: `mic-productstorefront`, `app-ecommhub`, `app-pacman` y `mic-pacmanproducts` (constante `REPOS_PROPIOS` del script). Las PR de otros repos (p. ej. `mic-gridstorefront`) no son responsabilidad del squad y se ignoran; no las revises ni las ofrezcas. Para listarlas igualmente, usa `--todos-los-repos`.

El filtro opcional `--autor-hilo equipo` o `--autor-hilo externo` restringe por quién inició el hilo de Teams, no por quién abrió la PR en GitHub. Sin ese argumento se muestran ambos tipos. Si el usuario pide «solo internas» o «solo colaboraciones», aplica el filtro y señala que se basa en el autor del hilo, que puede diferir del autor de la PR; no pidas confirmación.

Todos los hilos del alcance que enlacen una PR abierta de un repo propio entran en la lista, aunque no mencionen al squad.

**Fuente y definición de «pendiente».** La fuente de las notificaciones es Teams, no GitHub: no listes PR abiertas del squad sacadas directamente de GitHub como si fueran peticiones de revisión. Si el usuario pide «los pendientes» sin matizar, usa los hilos de los tres canales que enlacen PR abiertas de repos propios, incluidas las PR en borrador y con independencia de `reviewDecision` o de respuestas previas del squad. Muestra esos estados para que no se confundan con una petición nueva sin revisar. Por defecto incluye hilos de autores internos y externos; aplica `--autor-hilo` solo si el usuario pide filtrar por quién inició el hilo.

Presenta cada hilo con el canal, autor, fecha (Europe/Madrid), nº de respuestas, enlace al hilo y las PR abiertas con su `reviewDecision`. Los enlaces van como URL completa en su propia línea. Muestra las `limitaciones` que devuelva el script (canales o PR no leídos): un fallo de lectura nunca equivale a «sin hilos».

## Modo B: revisar una PR

### Herramientas de búsqueda

- `rg` (ripgrep) es opcional: no es un requisito de la revisión ni de sus criterios.
- Si no está disponible, usa las herramientas integradas `functions.grep`, `functions.glob` y `functions.read` para buscar y seguir usos por el repositorio. Si una búsqueda concreta no puede completarse con ellas, limita e indica esa búsqueda; no des por bloqueada toda la revisión.
- No intentes instalar `rg` mediante asdf como requisito previo ni detengas el flujo solo porque falte este ejecutable. Solo difiere la revisión por los motivos definidos en «Contexto previo» (p. ej. verificaciones relevantes activas o no verificables).

### 1. Reunir el contexto

```bash
python3 .opencode/skills/product-forge-revision-prs/scripts/contexto_pr.py <url_pr> <dir_salida> [--sin-clon]
```

Deja `pr.json`, `pr.diff`, `instrucciones/` (`AGENTS.md`, `CLAUDE.md`, `.github/copilot-instructions.md`, `.github/instructions/*` y los `.md` que enlazan, como `CODING-CONVENTIONS.md` o `CONTRIBUTING.md`), un clon disperso del repo en `repo/` y un `resumen.txt` con las claves de Jira detectadas y lo que falta.

- **Haz siempre `checkout` de la cabeza de la PR antes de leer código** (`git fetch origin pull/<n>/head && git checkout FETCH_HEAD`) y comprueba que el hash coincide con `headRefOid`: el clon que deja el script está en la rama base y leer ahí el código induce a conclusiones sobre un estado que la PR no tiene. En una re-revisión, vuelve a hacerlo: los commits nuevos no están en el clon anterior.
- El clon (~1 min) es necesario para rastrear usos entre módulos; `gh search code` no basta para el punto de consistencia. Usa `--sin-clon` solo para PR triviales.
- Si la PR ya está mergeada, el clon ya contiene el cambio: usa el diff para el estado previo.
- Si no existe `AGENTS.md` ni `copilot-instructions.md`, dilo en el informe y revisa solo con las convenciones que encuentres en `CODING-CONVENTIONS.md` o `CONTRIBUTING.md`.
- Si el `.md` de una instrucción enlaza a una decisión (`docs/decisions/`, `docs/GH-*.md`) relevante para el cambio, léela.

### 2. Leer el Jira

Con el MCP de Jira (skill `/product-forge-jira`): `jira_get_issue` **y** `jira_get_issue_comments` de la clave del título o de la rama. Usa `/product-forge-task-definition` para auditar la **necesidad y el contenido funcional** del Jira y su trazabilidad hasta la PR. Contrasta también el hilo de origen cuando esté disponible; distingue acuerdos de propuestas. No impongas a Jira externo las convenciones de formato de Product Forge. Sin clave o acceso, dilo como limitación: revisa contra la descripción de la PR, pero no inventes ni des por verificada la necesidad.

### 2 bis. Contexto previo (antes de revisar el código)

- **Excluir `Advanced Reviewers Evaluation`:** ignora completamente este check de GitHub. No evalúes ni comuniques su estado (pendiente, fallido o satisfactorio), no lo uses para cambiar el veredicto y no esperes a que termine. Su estado depende de una aprobación externa y no aporta evidencia al análisis.
- **Esperar a las verificaciones relevantes:** antes de iniciar el análisis sustantivo, consulta las ejecuciones de workflows de la PR. Si alguno de tipo `pr-verify`, `paas-verify` o `custom-pr-verify` sigue activo (por ejemplo, `queued`, `in_progress` o `waiting`), o no puedes verificar que hayan terminado, difiere la revisión completa: no analices el código ni publiques review o informe todavía. No uses `sleep` ni esperes en bucle; registra el estado como `deferred` y termina sin preguntas. Una ejecución posterior puede reintentarlo cuando los workflows hayan terminado. Al volver, evalúa los resultados terminales normalmente.
- **Excepción manual:** si el usuario pide explícitamente continuar sin esperar a que termine la CI, analiza la PR actual. Indica qué checks siguen activos o no se pudieron verificar; no los presentes como satisfactorios. Esta excepción no se aplica a ejecuciones automáticas o desatendidas ni amplía la autorización para publicar.
- **CI primero:** una vez terminadas esas ejecuciones, revisa los checks de la PR, excluyendo siempre `Advanced Reviewers Evaluation`. Un check relevante en rojo (lint, validación de PaaS, verificación) es un bloqueante por sí solo y lo más barato de detectar: anótalo antes de analizar en profundidad. Un check omitido por estar en borrador no es un fallo.
- **Conflictos con otro trabajo en curso:** antes de dar veredicto, explora otras PR abiertas y otros Jira abiertos del mismo repo, componente o clases tocadas, para detectar si contradicen o duplican esta PR (p. ej. un Jira en curso que pide el comportamiento opuesto). Un conflicto funcional sin resolver impide que la PR sea «aprobable», aunque el código esté bien.
- **Alcance de alineamiento:** decide, según lo que diga el Jira, qué APIs entran en la revisión (p. ej. solo StoreFront o también los Adapters). Si el Jira no lo dice, asume solo la API afectada y anótalo como limitación; si lo piden los criterios del Jira y la PR lo deja fuera, es un hueco de alcance.

### 3. Revisar

Analiza todos los criterios comunes y los específicos del repo de la PR, más «Instrucciones del repo», definidos en [criterios.md](criterios.md), con la profundidad que indica según el riesgo de la PR. Ese fichero es la fuente única de qué revisar; la regla de delta de presentación se define en esta skill. No mantengas listas paralelas en el prompt o en el mensaje. Reglas generales:

- Basa cada hallazgo en el diff, el código del clon, los contratos, las pruebas o la configuración. Cita fichero o clase.
- **Analiza sin bloquear por preguntas:** lo que se pueda deducir leyendo el diff y el clon (qué cambia, qué se elimina o modifica, de dónde salen los datos, qué volumen) resuélvelo tú. Si algo no se puede comprobar, regístralo como pregunta/riesgo para el autor o como limitación; no preguntes al usuario salvo que solicite modo interactivo.
- **Duda de intención = análisis de impacto extremo a extremo.** Si no tienes claro si un cambio en una clase es intencionado, no preguntes al autor qué efectos tiene: averígualo. Parte de la clase cambiada y rastrea en el clon todos sus llamadores y consumidores hasta el resultado final (casos de uso, controladores y APIs que la usan, mappers, eventos, cachés, configuración que la activa), qué comportamiento existente cambia y para quién. Presenta el resultado como contexto de afectación («esta clase la usan A, B y C; el cambio altera X en B»). Lo que siga sin respuesta queda como pregunta/riesgo en el informe y, si procede, en la review; no detengas la ejecución.
- **Verifica antes de publicar un hallazgo.** Todo 🟡 o 🔴 que dependa de algo externo al diff (configuración efectiva, datos, otro servicio, traducciones, otra API) se investiga a fondo **antes** de publicarlo, no después con una enmienda. La **configuración efectiva** no es solo la del repo (`paas/`): en ConfigNow puede haber valores que la sobrescriban; consúltalos si tienes acceso. Si tras investigar sigue sin poderse comprobar, publícalo como pregunta o ❓, nunca como hallazgo.
- **Readiness de merge:** aplica los gates definidos en `criterios.md`; un gate abierto impide el veredicto «aprobable». La acción de GitHub correspondiente se rige por «Publicación».
- **Conserva la decisión explícita del equipo.** Si el usuario te da contexto de negocio (p. ej. que el copy ya está aprobado), úsalo como criterio y no lo vuelvas a señalar como riesgo.
- **Re-revisiones:** cuando el autor responde «corregido», compruébalo siempre en el código actual (diff desde tu revisión anterior), no te fíes de la respuesta; cierra explícitamente cada comentario atendido y revisa de nuevo lo que el cambio pueda haber afectado. Analiza todos los criterios aplicables; aplica el delta solo al presentar el informe al autor, según la regla de esta skill.
- **Decisiones funcionales:** si falta contexto para decidir entre dos comportamientos, no le pidas al usuario que decida a ciegas ni inventes una decisión: presenta las opciones con sus consecuencias y una recomendación como punto pendiente en el informe. Solo pregunta si el usuario ha solicitado modo interactivo.
- Si no se puede confirmar la intención del autor, formula **pregunta o riesgo potencial**, no defecto demostrado. Es lo que piden las `copilot-instructions` del repo.
- Prioriza los incumplimientos de arquitectura y de `AGENTS.md`. Los de estilo, solo si tienen impacto.
- Si una PR ya mergeada incumple o una conclusión depende de algo que no has podido leer (valores de ConfigNow, Jira sin acceso, CI), dilo expresamente.
- Distingue lo que has verificado leyendo código de lo que supones. No ejecutes build ni tests salvo petición expresa; si no lo haces, indícalo.

### 4. Informe

**Breve por defecto** y organizado por los bloques aplicables de [criterios.md](criterios.md). Máximo ~15 líneas en la respuesta inicial; el detalle (tablas, trazas de mapeo) solo si el usuario lo pide. Un hallazgo por viñeta, con fichero o clase.

#### Delta al presentar el informe al autor

El delta es una regla de **presentación**, no de análisis: en cada ejecución analiza y conserva el estado actual de todos los criterios aplicables. Solo filtra qué resultados se repiten en el informe dirigido al autor de la PR (resumen de Teams y, cuando corresponda, el contenido de la review de GitHub).

- En la primera revisión, presenta todos los criterios aplicables, en el orden de `criterios.md`.
- En una re-revisión, compara el análisis interno completo actual con el último análisis completo de IA de esa PR en el hilo de Teams donde se notificó. Ignora respuestas humanas y mensajes de IA que solo actualicen revisiones automáticas o comentarios pendientes; no sustituyen la línea base de criterios.
- Considera ✅/🟢 como verdes y 🟡/🔴/❓/❌ como no verdes. Presenta los criterios que estaban no verdes (también si siguen así; si pasan a verde, indícalos una sola vez como resueltos), los que pasan de verde a no verde, los nuevos o recién aplicables y los verdes cuya evidencia haya cambiado materialmente de forma relevante.
- Omite los criterios que estaban verdes y siguen verdes sin cambios materiales. Si un criterio permanece no verde, resume su estado actual sin copiar toda la explicación anterior.
- Guarda el resultado interno completo y los estados de todos los criterios, incluidos los omitidos del informe. Registra el ID del último mensaje de análisis completo usado como referencia y el del mensaje que contiene el análisis actual. Un informe diferencial se basa en un análisis completo y pasa a ser la nueva línea base; los mensajes que solo actualizan aspectos de revisión automática no lo hacen.
- Si no se puede recuperar con seguridad el análisis anterior o identificar sus estados, indícalo como limitación, realiza igualmente el análisis completo y presenta los resultados actuales sin afirmar una comparación fiable ni inventar estados previos.
- Esta regla es idéntica en la ejecución manual y la automatizada; el prompt del cron no debe duplicarla ni enumerar criterios.

1. **Cabecera:** PR, autor, estado, Jira y veredicto (aprobable / aprobable con comentarios / cambios necesarios), en 2-3 líneas.
2. **Criterios:** en la primera revisión, una línea por cada criterio aplicable, en el orden de `criterios.md`, con su estado (✅ sin hallazgos / 🟡 / 🔴 / ❓) y, solo si los hay, sus hallazgos. En una re-revisión, presenta únicamente los criterios que el delta de esta sección indica; no repitas estados verdes estables.
3. **Preguntas al autor** (las que cambian el veredicto), con severidad 🔴 / 🟡 / 🟢 según `criterios.md`.
4. **Limitaciones** (lo no verificado: build, tests, ConfigNow, Jira sin acceso).

Un hallazgo es 🟡 o 🔴 solo si has comprobado que afecta al comportamiento; si no, es pregunta o 🟢. Si lo has deducido leyendo código sin ejecutar, dilo («por lectura de código»). Un conflicto funcional con otro trabajo en curso sin resolver nunca deja el veredicto en «aprobable». Enlaces como URL completa visible; fechas y horas en `Europe/Madrid`.

## Modo C: avisar al squad de una PR propia

Publica en Teams un hilo nuevo en el canal **SQUAD Product Forge 🛠️** que pide la revisión de una o varias PR abiertas por el usuario (o por el agente en la sesión). No revisa nada: solo reúne lo necesario, compone el mensaje y publica. La petición explícita de avisar/notificar es autorización para ese mensaje; no pidas confirmación adicional. Si el prompt pide preview/solo lectura, no publiques.

### 1. Reunir los datos

- **PR:** las URL que indique el usuario; si dice «las PR que acabamos de abrir», las abiertas en esta conversación (nunca las deduzcas de otra fuente). Con `gh pr view <url> --json number,title,state,isDraft,baseRefName,headRefName,labels,reviewDecision`.
- **Jira:** la clave del título o de la rama (`jira_get_issue`, skill `/product-forge-jira`). Una PR de rama `internal/` no tiene ticket: dilo en el mensaje, no inventes uno.
- **Qué pretende el cambio:** sal de la descripción de la PR, del Jira y de lo hecho en la conversación; no releas el diff si ya lo conoces.
  - Si la PR está en **borrador**, avísalo en el mensaje; no cambies su estado. Una PR cerrada o mergeada no se notifica.
- **Hilo previo:** antes de abrir un hilo nuevo, comprueba si ya hay uno del squad con esa PR en el canal (por ejemplo con `extract_channel.py` sobre el canal y buscando el número de PR). Si existe, propón **responder en él** (`publish.py reply`) en lugar de duplicarlo.

### 2. Componer el mensaje

- **Título (`--subject`, obligatorio, 10-15 palabras):** empieza por la clave de Jira entre corchetes (`[PACMAN-NNN] …`). Si el aviso incluye varias PR y alguna no tiene ticket (`internal/`), el título lleva la clave de la que sí lo tiene y aclara al final que hay otra PR internal (p. ej. «… (más una PR internal)»). Si ninguna tiene ticket, usa `[INTERNAL]`.
- **Cuerpo, en este orden:**
  1. Una frase que diga cuántas PR son, en qué repo y cuál es la del Jira y cuál es internal.
  2. **Un bloque por PR**: enlace (`[PR 12345](url)`, sin corchetes ni `(`/`)` dentro del texto del enlace), enlace al Jira si lo tiene y 2-4 viñetas con la **explicación funcional**: qué problema resuelve, qué cambia para el sistema o para quien lo opera y a qué tenants o marcas afecta. Sin nombres de clases, sin detalle de implementación.
  3. **Efectos a tener en cuenta** si los hay (p. ej. «activa el export en el resto de tenants», «cambia el comportamiento en PRO») y **pasos pendientes tras desplegar** (limpiar ConfigNow, reejecutar jobs). Solo lo que hayas verificado; lo que no, no lo afirmes.
  4. **Mención al equipo:** una línea con `@ProductForge` justo antes del aviso de IA, para que la etiqueta ProductForge reciba la notificación. Es parte fija del aviso: se publica con `--mention-tag ProductForge` (ver `/product-forge-teams`).
  5. Aviso de IA como última línea, según `/product-forge-teams`.
- Si hay varias PR, van **en el mismo hilo**, no en uno por PR.
- Formato: solo la sintaxis admitida por `publish.py` (sin tablas ni encabezados `#`).

### 3. Publicar

1. Comprueba el HTML con `--dry-run` (debe salir `<at id="0">ProductForge</at>` y la sección «menciones»). En modo normal, publica automáticamente el mensaje exacto solicitado con `publish.py root --team 1301738f-827e-48ec-8770-3f0922c1c295 --channel "19:c2d93e0c05834c5f885f7ebbb2a82da8@thread.tacv2" --subject "<título>" --message-file <fichero> --mention-tag ProductForge`. Si el aviso va como respuesta en un hilo existente, `publish.py reply ... --mention-tag ProductForge`. Si el prompt pide preview, muestra el borrador validado y no publiques.
3. Tras publicar, muestra el enlace al hilo, a cada PR y al Jira (URL completa en su propia línea).

Menciona siempre a `@ProductForge`, y solo a esa etiqueta, salvo que el usuario pida otra cosa. No avises de PR de repos que no sean del squad; en modo no interactivo, omítelas y anota el motivo en el resultado, sin preguntar. Un aviso ya publicado no se puede editar ni borrar: ante una duda material, no publiques hasta resolverla por evidencia; deja la limitación indicada y pregunta solo si se pidió modo interactivo.

## Publicación

El modo predeterminado es no interactivo. En modo A, solo muestra los resultados. En modo B no interactivo/desatendido, publica la review de GitHub y el resumen de Teams definidos por este flujo, sin pedir confirmación ni autorización repetida por ejecución. En modo B interactivo, publica solo si la petición lo solicita o el usuario confirma. En modo C, la petición de notificar autoriza el mensaje de Teams. Una solicitud de preview/solo lectura impide publicar en ambos destinos. **Nunca uses `APPROVE` sin autorización explícita para esa PR concreta**, incluso en modo desatendido. Hay **dos destinos con distinto nivel de detalle**:

- **GitHub (detalle):** los comentarios concretos, en las líneas relevantes del diff, como **una única review** con `scripts/publicar_review.py` (JSON con `event`, `body` y `comments[{path,line,body}]`; usa `--dry-run` para comprobarlo). El `event` lo decide la severidad:
  - hallazgos solo menores o no bloqueantes y sin gates abiertos según `criterios.md` → `COMMENT` (no bloquea el merge);
  - hallazgos 🔴 bloqueantes, gates definidos en `criterios.md` abiertos, o puntos preocupantes a juicio del usuario → `REQUEST_CHANGES`;
  - `APPROVE` solo si el usuario ha **autorizado expresamente la aprobación de esa PR** en esta conversación; se pasa entonces `--autorizado-aprobar`. Sin esa autorización, no aprobar nunca, aunque el veredicto sea «aprobable».
  **Todo lo atado a código va en línea** (`comments`), en la línea concreta del diff que lo motiva. El `body` lleva solo lo que no tiene línea en el diff (decisiones de alcance, código fuera del diff, desalineamientos para otro Jira, descripción de la PR) y se mantiene corto: el resumen global va **solo** en Teams. Antes de publicar, comprueba que cada `line` pertenece al lado derecho del diff de la PR (hunks `+`); una línea fuera del diff hace fallar o descoloca el comentario, y en ese caso va al `body` o a la línea añadida más próxima. El `body` y cada comentario indican que los genera un agente de IA, con una línea final en cursiva (`🤖 *Comentario generado por un agente de IA*`), no al principio.
- **Teams (resumen):** mensaje breve y de alto nivel en el hilo de la petición, con `/product-forge-teams` (`publish.py`, aviso de IA como última línea, según esa skill). Contenido:
  - **Veredicto** y **una línea por cada bloque** de `criterios.md` (todos, también los que no tienen hallazgos, indicándolo en pocas palabras).
  - **Detalle solo** en los puntos de un bloque que no se cumplen o conviene revisar; el resto, sin desarrollar. Si hay comentarios en la PR, remite a ellos.
  - **Objetivo de la PR:** en **tu primer comentario del hilo**, abre con un resumen del objetivo de la PR (qué problema resuelve y para quién, en 1-2 frases) y, si el análisis del bloque «Alcance» encuentra huecos funcionales, señálalos. En los comentarios posteriores del mismo hilo no lo repitas. Comprueba en el hilo si ya hay un comentario tuyo anterior.
  - **Autonomía y legibilidad:** escribe para que una persona del equipo entienda el objetivo, el resultado y qué queda pendiente leyendo solo el mensaje de Teams, sin tener que abrir GitHub para descifrarlo. Usa lenguaje claro y explica brevemente el impacto funcional de los hallazgos; conserva nombres de clases o ficheros cuando ayuden a localizar el detalle.
  - **Filtra el ruido técnico:** no incluyas hashes/IDs de commits, IDs internos de checks o ejecuciones, identificadores opacos, comandos, fragmentos de logs ni trazas crudas. Esos datos pertenecen a la review de GitHub o al registro técnico, donde pueden ser clicables o útiles para depurar. En Teams conserva enlaces útiles (PR, Jira y review) y referencias funcionales; no reemplaces una explicación por un identificador. Incluye una referencia técnica solo si es imprescindible para entender el impacto, y explícalo en términos comprensibles.

En modo B no interactivo, publica en **ambos destinos** (GitHub con el detalle y Teams con el resumen) según los pasos definidos en este flujo. Prepara ambos textos en el mismo fichero estable, valida con `--dry-run` y publica sin pedir confirmación. En modo interactivo, requiere petición o confirmación antes de publicar. Cada versión editada dentro de un modo interactivo solicitado debe volver a validarse. Un comentario en Jira solo se publica si es un paso definido por el flujo no interactivo/desatendido o si el usuario lo pide expresamente; no añadas comentarios Jira por iniciativa propia.

**Verifica el resultado de cada publicación.** Escribe los borradores en un directorio estable (no en uno temporal que pueda desaparecer) y comprueba la salida de `publicar_review.py` y `publish.py` antes de decir que algo está publicado; si un comando falla o no se ejecuta, dilo y repítelo, no lo des por hecho.

**Mantén coherente lo ya publicado.** Un texto publicado no se edita. Si después una decisión o una verificación invalida un hallazgo, publica una **enmienda breve** en el mismo hilo solo si la autorización original o la del job cubre enmiendas; si no, deja la corrección como pendiente y no preguntes en modo desatendido. Si tu review era `REQUEST_CHANGES` y el bloqueante deja de aplicar (p. ej. la PR se descarta o el conflicto se resuelve), retira o descarta tu review para que no bloquee el merge solo si el job autoriza expresamente esa acción; en otro caso, anótalo como pendiente de retirar, sin interacción.

**Enlaces tras publicar:** una vez publicada la review, en cualquier destino, muestra siempre al usuario, como URL completa en su propia línea, el enlace al **hilo de Teams** (`webUrl` del mensaje raíz), a la **PR de GitHub** (y al comentario o review publicados, si los hay) y al **Jira** (`https://jira.inditex.com/jira/browse/<CLAVE>`). Si alguno no existe (p. ej. PR sin hilo o sin clave de Jira), indícalo.

## Orquestación

No se usan subagentes: el modo A es un script, el modo B necesita juicio sobre el código y el Jira y el modo C compone un mensaje con datos que ya tiene el agente principal. Si el usuario pide revisar varias PR, hazlo en serie: cada una requiere su propio clon y su propia lectura, y mezclar contextos degrada la revisión. Lanza en paralelo, en el mismo bloque de llamadas, solo el `contexto_pr.py` de cada PR y la lectura de Jira.
