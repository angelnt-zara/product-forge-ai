---
name: product-forge-incidencias
description: Flujo de temas pendientes del squad Products Forge.
---

# Product Forge: incidencias pendientes (Teams + Jira)

> **Invocación explícita obligatoria:** esta skill solo se usa cuando el usuario pide expresamente incidencias/temas pendientes o una daily. Excepción autorizada: `product-forge-scrum-master` puede cargarla como fuente de datos de incidencias cuando el usuario pide explícitamente el guion combinado de daily. Esa excepción es manual, no permite invocación por inferencia ni por otro agente/subagente y no autoriza cron.

Flujo para obtener los temas pendientes del squad Products (Product Forge): hilos de Teams que mencionan al squad —incluidos los canales de soporte de API Storefront y de implantación por cadena, filtrados por mención a Storefront y URL de API de Producto— y tickets ITSMECOM abiertos. En la invocación independiente conserva su informe actual y lo ejecuta `product-forge-pana`. En el guion combinado de daily sirve como fuente de incidencias para `product-forge-scrum-master`, que compone el informe junto al sprint.

Escanear y publicar son el mismo flujo: el modo predeterminado es **no interactivo** y publica automáticamente al terminar. El usuario ha autorizado de forma recurrente la publicación de este informe en el chat de grupo **[INCIDENCIAS] Product Forge 🛠️** (`19:c464808cd0a54e2ba8ee742d995f2341@thread.v2`); esta autorización no requiere confirmación por ejecución. No uses `question` ni detengas el flujo para resolver dudas: anótalas en el bullet correspondiente o, si no hay bloque defendible, al final del informe. Si el prompt especifica otro destino, publícalo allí; si pide **solo una preview**, muestra el borrador exacto y no lo envíes. Si pide expresamente modo interactivo, sigue esa indicación. No publiques si falla una fuente crítica, falta autenticación o no se puede validar con seguridad el mensaje; deja constancia del motivo.

Puede intervenir el subagente de solo lectura `product-forge-incidencias-teams-extractor`, únicamente para informes previos antes de publicar o una duda material sobre un hilo concreto. No lee los canales del alcance ni participa en el barrido normal. **No se usa subagente de Jira**: los ITSMECOM los obtiene el agente principal en línea con el MCP. Si se usa el subagente Teams, pásale todo el contexto necesario, incluida la norma de castellano. La clasificación siempre corresponde al agente principal. Criterios en [clasificacion.md](clasificacion.md).

La lectura de los canales la hace el script `scripts/barrido.py`, que recorre todos los canales del alcance en una sola invocación y se apoya en `scripts/extract_channel.py` (pagina las respuestas completas, corta por fecha y aplica los filtros de mención y de URL de Producto). El barrido es la vía normal; los subagentes ya no leen canales salvo para un hilo concreto. Nadie debe montar su propio extractor con `jq` y `xargs`, ni reejecutar el script con otros flags para «verificar».

Tres scripts más completan el flujo, y cada uno existe por un motivo medido:

| Script | Para qué | Por qué existe |
|---|---|---|
| `scripts/detalle.py` | texto íntegro de los hilos candidatos | evita releer los JSON completos; recorta los hilos largos |
| `scripts/prs.py` | estado de las PR enlazadas, en lote | sin él la regla «PR aprobada ⇒ resuelto» no se aplicaba nunca |
| `scripts/itsmecom.py` | ITSMECOM citados por hilo + JQL de verificación | sin él los hilos cuyo caso se cerró en Jira seguían publicándose como pendientes |
| `scripts/hilos_omitidos.py` + issue GitHub #51080 | omisiones compartidas y reactivación por nueva actividad | conserva decisiones tomadas fuera de Teams sin pedir al usuario que publique un cierre |

## Disparadores típicos

- Solo escaneo: "temas pendientes", "hilos pendientes", "incidencias pendientes", "hilos sin responder", "escanea los canales", "ITSMECOM", "qué tenemos en Incidencias".
- Publicación automática por defecto al ejecutar este flujo. El prompt puede indicar otro destino o pedir solo una preview/no publicación.

## Uso como fuente de incidencias para la daily

Solo el agente `product-forge-scrum-master` usa este modo, y solo cuando el usuario pide explícitamente el guion combinado. El Scrum Master conserva la clasificación y la redacción; no se crea un segundo proceso de extracción.

- Haz un único barrido de los 16 canales desde el primer día del mes natural en `Europe/Madrid`, convertido a ISO UTC para `barrido.py`. Usa los hilos creados en el mes como contexto de recurrencia. Para los pendientes actuales aplica la ventana habitual: raíz creada en los últimos 7 días o raíz anterior con última actividad en los últimos 7 días. Los hilos creados este mes sin actividad reciente pueden servir de antecedente de recurrencia, pero no se presentan como pendientes actuales.
- Durante el piloto, deja que `/product-forge-sprint-status` haga su propia consulta de raíces del canal del sprint y lea en paralelo las respuestas de los hilos coincidentes. Esa posible lectura repetida del canal se registra en las métricas; no la optimices ni modifiques el extractor antes de revisar los datos del piloto.
- En Jira combina en una búsqueda paginada los casos abiertos de la ventana normal con los tickets creados en el mes, aunque estén cerrados, para usarlos como antecedentes de recurrencia. Mantén los filtros de alcance y equipo asignado de la consulta existente. Usa una única JQL de esta forma y pagina hasta cubrir `total`:

  ```jql
  project = ITSMECOM AND labels = C-PacmanProduct
    AND "Equipo Asignado" in (jsdsoportepacman)
    AND issuetype in (Incidente, "Solicitud de servicio")
    AND (
      (status not in (Resolved, Cerrado, Cancelado)
        AND (created >= <ventana_activa> OR updated >= <ventana_activa>))
      OR created >= <inicio_mes>
    )
  ORDER BY created ASC
  ```

  Los cerrados sirven solo como antecedentes; no vuelven al bloque de pendientes. En `jira_search`, pide solo `fields=summary,status,issuetype,assignee,created,updated,customfield_18260`: la clave se devuelve siempre y estos campos bastan para tipo, fecha, estado, asignación, alcance y cola. No incluyas `description`, `labels`, comentarios ni `*all` en la búsqueda.

  En modo daily, inspecciona primero esos campos y lee con `jira_get_issue_comments` los comentarios recientes de los abiertos que hagan falta para clasificarlos. Si para un candidato concreto no bastan el resumen, los comentarios y la evidencia de Teams para evaluar alcance o causa, consulta solo ese ticket con `jira_get_issue(fields="description")`; no descargues descripciones en lote. De los cerrados, consulta comentarios históricos únicamente para los candidatos plausibles a una misma causa. Esta regla específica de la daily prevalece sobre la lectura de comentarios del flujo independiente.
- Aplica la escala de cinco niveles y las reglas de recurrencia de [clasificacion.md](clasificacion.md). El informe combinado desarrolla Muy graves y Graves si existen; si no, presenta los niveles restantes de forma compacta.
- En este modo el destino de pruebas es `48:notes`, pero preparar la daily no equivale a autorizar su envío. Publica solo si el usuario pide expresamente publicar en ese chat para esa ejecución; valida primero el fichero exacto con `product-forge-teams/scripts/publish.py chat --chat 48:notes --message-file <fichero> --html --dry-run`. No se hereda la autorización del informe independiente.
- Registra métricas agregadas por etapa con `scripts/daily_metrics.py` en `app-pacman/runtimes/products/.aicontext/deliverables/product-forge-daily-metrics.jsonl`. Parte de `--template` (esquema v3), conserva todos los pasos y marca como `skipped` los no ejecutados; completa `finished_at` antes de guardar. Para cada lote MCP/local, mide el wall del lote (no sumes llamadas paralelas). Para selección/correlación, clasificación y composición, registra spans secuenciales `agent_phase_wall` según `/product-forge-daily-report`: son pared de fase del agente, no cómputo puro del modelo. No los superpongas con spans MCP/local. El helper informa por separado MCP, scripts, dry-run, fases del agente, solape, cobertura y gaps vecinos; no infieras la causa de ningún tiempo no instrumentado. `barrido.py` emite llamadas, páginas correctas, reintentos y errores finales de GET, además de la duración auxiliar de omisiones: usa esos contadores, no abras JSON de canal para recuperarlos. No registres texto, títulos, claves, URLs, nombres ni informes. Si falla una fuente, registra el error como contador/outcome sin volcar su mensaje ni contenido; si falla el registro, informa la limitación y continúa con el informe.
- No programes jobs ni cambies `docs/scheduled-jobs` durante el piloto manual.

## Parámetros

- **Rango temporal**: por defecto últimos **7 días** sobre la creación del hilo (post raíz); las respuestas se leen completas aunque sean posteriores. El usuario puede indicar otro rango.
- **Omisiones compartidas en GitHub:** el bloque JSON del cuerpo de la issue privada [inditex/mic-pacmanproducts#51080](https://github.com/inditex/mic-pacmanproducts/issues/51080) es la fuente de verdad. Se aplica tras el barrido y antes de generar `indice.txt`; si hay actividad posterior al corte registrado, el hilo vuelve a clasificarse normalmente. La lista y sus motivos no se publican en Teams. El job solo lee la issue.
- **Canales**: por defecto los **16**, todos equivalentes: 7 de incidencias del squad/área (1–7) y 9 externos con filtro reforzado (8 Q - Soporte API Storefront, 9–15 Imp. por cadena y 16 Storefront API, canal sobre todo de anuncios). Los lee el barrido único (ver «Lectura de Teams»). El usuario puede acotarlos o excluir los de implantación.
- **Scope de los canales**: `interno` = solo miembros de PACMAN (SQUAD Product Forge 🛠️, Incidencias 🐞, PACMAN Contributors); `externo` = abierto a toda la organización (B - Gestión incidencias Tecnología, P - Dudas técnicas, PRO Validación Pruebas, Incidencias Entornos Previos, Q - Soporte API Storefront e Imp. XXX). El scope **no** determina la relevancia: solo el contexto y el filtro de cada canal.
- **Filtro reforzado (solo Q - Soporte API Storefront, Imp. XXX y Storefront API)**: en esos 9 canales solo entran los hilos que mencionan **Storefront** (o una etiqueta del squad) **y** contienen una **URL de API de Producto** (segmento `/product`, `/products` o `/productsArray` en el path). Las dos condiciones son obligatorias. **Además se comprueba a quién se dirige el hilo** (`destinatario_canales_externos`): «Storefront» es también el nombre de la familia de APIs que consumen Grids y Navigation y forma parte del nombre de otro equipo («Storefront Parrillas»), así que un hilo dirigido a otro squad de PACMAN se omite aunque pase el filtro. Los demás canales externos (B, P, PRO Validación Pruebas, Entornos Previos) se filtran solo por mención al squad, como los internos.
- **Relevancia estricta en Incidencias 🐞 (canal 2)**: el barrido **no** aplica filtro en este canal, pero al clasificar solo se incluye un hilo si **menciona explícitamente al squad o a un miembro de ProductForge** (lista de `team.adoc`, más Elias Ferreiro Borreiros), en el raíz o en cualquier respuesta. La única excepción es un hilo abierto por **alguien de fuera** en el que un miembro del squad entra a responder. **Que el raíz lo escriba un miembro del squad no basta**: si además solo menciona a otros squads, es una reclamación a otro equipo y se omite como ✅ (el extractor lo marca con `reclama_a_otro`). Si no se cumple nada de lo anterior, el hilo se omite como ajeno, citando el squad propietario cuando se pueda identificar en `team.adoc`, y se cuenta en la línea de «Omitidos». Detalle en `clasificacion.md`.
- **Hilo sin respuestas: prohibido clasificar por el título.** Hay que leer el cuerpo del raíz (`texto_raiz`, visible en el índice y en la línea `RAÍZ:` de `detalle.py`). Si no está disponible, el hilo se marca «no verificable» en limitaciones, nunca 🫥 por defecto.
- **Dudas razonables: anótalas sin bloquear.** Si no puedes resolver una clasificación después de consultar las fuentes disponibles, no inventes ni la ocultes: añade una advertencia `⚠️ Clasificación no concluyente: …` en el bullet correspondiente, con el dato que falta y el enlace. Si no hay un bloque defendible para ese elemento, anótalo al final en «Clasificación no concluyente / pendientes de verificar», también con enlace. Solo pregunta al usuario con `question` si el prompt pide expresamente modo interactivo o preguntas. Detalle en `clasificacion.md`.
- **PRs cerradas**: si incluir hilos con PR cerradas (por defecto no; ver clasificación).
- **Publicar**: por defecto **sí**, al completar el informe y validar el mensaje, incluso si la petición solo pide «temas pendientes» o un escaneo. La autorización recurrente del usuario cubre este flujo. No publiques si el prompt pide explícitamente preview o no publicar, o si falla una fuente crítica/autenticación/validación segura; en esos casos entrega el borrador y explica el motivo.
- **Destino** (solo si publica):
  - **Por defecto:** chat de grupo **[INCIDENCIAS] Product Forge 🛠️**, `19:c464808cd0a54e2ba8ee742d995f2341@thread.v2` (HTML directo). Publica ahí automáticamente.
  - **Destino alternativo:** si el usuario indica otro destino en el prompt, úsalo para esa ejecución. Si pide preview, no publiques.
  - El hilo de la daily en «SQUAD Product Forge 🛠️» y el chat privado (`48:notes`) se usan solo si el usuario los especifica.

Comandos, identificadores y cautelas de publicación están en la skill `/product-forge-teams`.

### Omisiones compartidas en GitHub

La fuente de verdad es el bloque JSON entre marcadores en el cuerpo de la issue privada [inditex/mic-pacmanproducts#51080](https://github.com/inditex/mic-pacmanproducts/issues/51080). El script `hilos_omitidos.py` lee y actualiza ese bloque; no crea comentarios ni copia el contenido de mensajes. Guarda solo la identidad del hilo, el enlace, el instante de actividad al omitirlo y un motivo breve. La issue se puede leer y editar aunque esté cerrada; se recomienda mantenerla abierta para que no parezca una tarea terminada.

- **Añadir:** desde el runtime `products`, ejecuta el `hilos_omitidos.py` del checkout fuente `product-forge-ai`: `python3 <ruta-a-product-forge-ai>/aicontext/skills/product-forge-incidencias/scripts/hilos_omitidos.py add "<url_del_hilo>" --reason "resuelto fuera del hilo"`. El comando consulta la actividad actual del hilo y actualiza la issue; si no puede leer todas las respuestas, aborta sin modificarla.
- **Consultar:** el mismo script fuente con `list`.
- **Retirar:** el mismo script fuente con `remove "<url_del_hilo>"`.
- La condición es exacta: `team_id + channel_id + root_id`. Se omite mientras la última publicación (raíz o respuesta) sea anterior o igual a `activity_at_ignore`; una respuesta nueva lo reactiva. Ediciones y reacciones no cuentan como actividad.
- **Auditoría antes de publicar:** compara la identidad exacta `team_id + channel_id + root_id` de todos los enlaces Teams del borrador con la lista vigente (`hilos_omitidos.py list`). Si aparece un root omitido sin reactivación, bloquea el envío y corrige el borrador; si cambió la lista después del barrido, vuelve a aplicar el filtro o repite el barrido. Comprueba también referencias explícitas entre hilos: la omisión no se hereda automáticamente a otro rootId. Si un hilo visible es una continuación directa del asunto omitido, no lo listes como tema independiente sin resolver la relación; no suprimas por parecido de título únicamente. Añadir el root relacionado a la memoria requiere autorización explícita.
- `barrido.py` conserva el hilo en los JSON brutos con `omision_local.aplicada`, pero lo excluye de `indice.txt`, `detalle.py`, `prs.py` e `itsmecom.py`. `detalle.py --incluir-omitidos` queda solo para auditoría.
- `detalle.py --incluir-omitidos` solo vuelve a incluir hilos suprimidos por la memoria compartida; no recupera los hilos del array `excluidos` por los filtros de relevancia. No pasar esos IDs a `detalle.py`: usar los metadatos de `excluidos` y conservar la clasificación dudosa según esta skill.
- Jira sigue siendo independiente: omitir un hilo no oculta por sí solo un ITSMECOM que aparezca en la búsqueda principal de tickets.
- Si `gh` no está autenticado, la issue no se puede leer o su bloque JSON está mal formado, el barrido aborta antes de consultar Teams. No se publica un informe con la memoria compartida parcialmente aplicada.
- El job programado solo lee la issue; `add` y `remove` actualizan el cuerpo sin alterar su estado ni añadir comentarios.

## Lectura de Teams

Esta sección es la **fuente única** de cómo se leen los canales. Ni el subagente ni ninguna otra skill deben repetirla.

### Barrido único (vía normal)

```bash
python3 .opencode/skills/product-forge-incidencias/scripts/barrido.py \
  "<desde_iso>" "<dir_salida>" [--canales 1,2,4] [--workers-canal 16]
```

Recorre todos los canales en paralelo dentro de una sola invocación y deja un JSON por canal **y `indice.txt`**. Última medición disponible en este workspace: 16 canales, barrido del 18/10 al 17/12/2026, 23,6 s de pared. La medición histórica de 15 canales (~75 s) corresponde a otra ejecución/versión; estos tiempos son observaciones, no un SLO. Los hilos abiertos antes del rango que siguen vivos se incluyen **por defecto** (`--sin-ultima-actividad` lo desactiva).

**De dónde salió la mejora (no la deshagas).** El barrido pedía siempre 8 páginas por canal. Medido con `PF_TEAMS_VERBOSE_PAGINAS=1`: de las 8 páginas del canal 2 solo la primera tenía mensajes en rango, y las 7 restantes costaban 42 de los 52 s del canal (paginación profunda de Graph, hasta 16 s por página) sin devolver ni un mensaje útil. Ahora se para tras 2 páginas consecutivas sin nada en rango cuya página más antigua ya quede fuera del rango. Verificado contra el barrido completo: **0 hilos perdidos y `indice.txt` idéntico byte a byte**. No bajes esa ventana a 1 página: el orden de raíces no es estrictamente cronológico (la primera página del canal 1 mezcla 2025-07 con 2026-11). `$filter` por fecha y `$top=200` devuelven 400 en Graph beta.

### Lectura en una sola pasada (obligatorio)

El JSON por canal son ~430 KB y **el 83 % de su texto se descarta al clasificar** (medido en el informe del 18/10–04/11: 130.529 de 157.594 caracteres). No abras los `canal_NN.json` para clasificar. El flujo es:

1. **Lee `indice.txt`** (~28 KB, una línea por hilo): `id | fecha | autor | respuestas y respuestas del squad | última actividad y si el último es del squad | urls de Producto y marcas de relevancia | título | último mensaje o, si no hay respuestas, el texto del raíz (300 caracteres)`.
2. **Decide los candidatos** con esa línea: un hilo con `squad=0` o cuyo `ult` no sea del squad (`-`) es candidato a 🫥; si el último mensaje es del squad (`S`), probablemente esté resuelto. Las marcas `[raizAUTOR, otro=Grids, RECLAMA_A_OTRO]` indican que el hilo lo abrió un miembro del squad para reclamar a otro equipo: esos se omiten como ✅, no son pendientes.
3. **Pide el texto íntegro de TODOS los candidatos en UNA sola invocación**, sin volver a llamar a Teams:

```bash
python3 .opencode/skills/product-forge-incidencias/scripts/detalle.py "<dir_salida>" <id> [<id> ...]
# opciones: --canal N · --max-resp N (solo las N más recientes) · --chars N · --listar · --completas
```

**Una sola llamada, no cuatro.** Decide todos los candidatos con el índice y pásalos de golpe; en el informe del 18/10–04/11 se hicieron 4 tandas (14 KB + 88 KB + 7 KB + 16 KB) porque se iban descubriendo sobre la marcha, y eso son 3 vueltas de modelo de más para el mismo dato. Los ids se aceptan separados por espacios, comas o dentro de un argumento entrecomillado: antes, un argumento con varios ids se tomaba como un id único, no se encontraba y el comando salía con **0 bytes**, indistinguible de «no hay nada que leer» y con riesgo de clasificar a ciegas.

**Hilos largos: recorte automático.** Por encima de **20 respuestas** `detalle.py` muestra solo las **12 más recientes** y avisa por pantalla. Medido: 5 hilos concentraban 130 KB de los 430 KB del JSON, y los 3 que se abrieron completos (67 KB) se resolvían igual con las 12 últimas respuestas (**8,7 KB, −87 %**). El estado de un hilo lo decide su cola, no su cabecera. Usa `--completas` (o `--max-resp N`) solo cuando el arranque del hilo sea material.

El índice da la señal de triage; `detalle.py` da el texto completo de lo que de verdad hay que clasificar. **No generes un `digest.txt` intermedio ni vuelvas a leer los JSON completos**: eso es releer tres veces el mismo dato y es lo que hacía tardar el informe.

Si un hilo necesita más contexto del que da el índice, se pide con `detalle.py`, no releyendo el canal.

### Canales y filtros

| # | Canal | Scope | Team | Channel ID | Filtro aplicado por el barrido |
|---|-------|-------|------|------------|-------------------------------|
| 1 | SQUAD Product Forge 🛠️ | interno | `1301738f-827e-48ec-8770-3f0922c1c295` | `19:c2d93e0c05834c5f885f7ebbb2a82da8@thread.tacv2` | sin filtro de mención (excepción) |
| 2 | Incidencias 🐞 | interno | `1301738f-827e-48ec-8770-3f0922c1c295` | `19:d311bbd5ba844456a3f88ca0f8fcc1ec@thread.tacv2` | **mención estricta**: al squad o a un miembro, o participación de un miembro |
| 3 | PACMAN Contributors | interno | `1301738f-827e-48ec-8770-3f0922c1c295` | `19:TFiV3Qv4kALmUMHeZJxzjdivoSYvaQ64PtQ0hPlG0tM1@thread.tacv2` | sin filtro: el canal implica al squad |
| 4 | B - Gestión incidencias Tecnología | externo | `fc58da2f-67b0-49ab-a3df-d2b84d676f26` | `19:38382f0598414c04b7a4354ea823f795@thread.tacv2` | mención al squad |
| 5 | P - Dudas técnicas | externo | `fc58da2f-67b0-49ab-a3df-d2b84d676f26` | `19:d63e20f255304e7ea5c97cd0a6ba760c@thread.tacv2` | mención al squad |
| 6 | PRO Validación Pruebas | externo | `2f537452-376a-4f33-9599-064664d6bdd9` | `19:c3089f466c1d4bdc92182b223200430a@thread.skype` | mención al squad |
| 7 | Incidencias Entornos Previos | externo | `f74cb4b3-da66-493b-9d82-73c24b3cdfc7` | `19:d89dd36e316e46579af64fabe29a63a4@thread.tacv2` | mención al squad |
| 8 | Q - Soporte API Storefront | externo | `fc58da2f-67b0-49ab-a3df-d2b84d676f26` | `19:da2d4f13877c45639e78b833a4140a45@thread.tacv2` | Storefront + URL de Producto |
| 9 | Imp. Bershka | externo | `1301738f-827e-48ec-8770-3f0922c1c295` | `19:4OYdxDq5c2-ke6zi6Yv-GbI6lTOCls0NHQeDZuWmddg1@thread.tacv2` | Storefront + URL de Producto |
| 10 | Imp. Lefties | externo | `1301738f-827e-48ec-8770-3f0922c1c295` | `19:gxYlnS2grspTncMANce2vqY_c9ixe_nHqlLwrRyRGrk1@thread.tacv2` | Storefront + URL de Producto |
| 11 | Imp. Massimo Dutti | externo | `1301738f-827e-48ec-8770-3f0922c1c295` | `19:XH0mKWw2z0beuHP819Yt6YCY9myrNTu3Jr-ZBUlfIqQ1@thread.tacv2` | Storefront + URL de Producto |
| 12 | Imp. Oysho | externo | `1301738f-827e-48ec-8770-3f0922c1c295` | `19:uQnRglYGNy-yYOzMaEFgy5EP9jO8I9z7Z4QSHNKLBTE1@thread.tacv2` | Storefront + URL de Producto |
| 13 | Imp. Pull and Bear | externo | `1301738f-827e-48ec-8770-3f0922c1c295` | `19:tCR1SuX9xZZEImROkyJ5n4AxUX1fSprq3-55DLtazQI1@thread.tacv2` | Storefront + URL de Producto |
| 14 | Imp. Stradivarius | externo | `1301738f-827e-48ec-8770-3f0922c1c295` | `19:mF1UCTeEURR_4mSSlGqMq58IJ_XOaLJqLkEem7e6Mas1@thread.tacv2` | Storefront + URL de Producto |
| 15 | Imp. Zara Home | externo | `1301738f-827e-48ec-8770-3f0922c1c295` | `19:7_n40ZpehZYr-aOqZZ8W1PTa10wZ-o5JCjk6QFpFEr81@thread.tacv2` | Storefront + URL de Producto |
| 16 | Storefront API (canal de anuncios) | externo | `84b73c44-5251-4874-ab8b-c38f48ea64f4` | `19:94d12a174f634914a552731714e61cac@thread.tacv2` | Storefront + URL de Producto |

- **Mención al squad (4–7):** etiqueta o texto `ProductForge`, `Store Front Producto`, `ComercialProducto`, `ComercialProductoStore`, `Pacman Contributors`, `Pacman Products`, o mención a un **miembro** del squad (`mentions[].mentionText`). Los nombres de personas se buscan solo en `mentions`, para no confundir una respuesta escrita por un miembro con una mención a ese miembro.
- **Filtro reforzado (8–16), dos condiciones obligatorias** sobre el hilo completo (raíz o respuestas): (1) mención a **Storefront** o a una etiqueta del squad en el **texto o las etiquetas**, no vale solo dentro de la URL; (2) al menos una **URL de API de Producto**, con `/product`, `/products` o `/productsArray` como segmento del path. No cuentan `/stores/{id}/menu`, `/tags`, `/grids`, `/checkout` ni pantallas del frontal de Pacman. Las URLs se extraen de los `href`, porque Teams trunca el texto visible con «…»; si la única evidencia está en una imagen adjunta, no cuenta.
- **Destinatario (8–16), tercera comprobación**: que el hilo mencione «Storefront» no implica que sea nuestro, porque esa palabra es el nombre genérico de la familia de APIs que también consumen Grids y Navigation y forma parte del nombre de otro equipo («Storefront Parrillas»). El extractor decide en tres estados —`mantener` si hay mención al squad o participación de un miembro, `excluir` si el raíz se dirige a otro squad de PACMAN, `preguntar` si no hay señal—. En modo no interactivo, los `preguntar` que llegan en `excluidos` con `dudoso: true` no se descartan ni se resuelven por intuición: se anotan como no concluyentes en el informe con su enlace. Si el usuario pide modo interactivo, se le consulta. Detalle e impacto medido en [clasificacion.md](clasificacion.md), «Destinatario del hilo en los canales 8-16».

Cada hilo del JSON sale con `menciones_squad`, y cada respuesta con sus `menciones`, `texto` y `fecha` en `Europe/Madrid`.

### Qué hace el script y qué no hay que repetir

`extract_channel.py` pagina las respuestas completas (el CLI corta en 50), corta por fecha, trae las respuestas incrustadas en la página de raíces (`$expand=replies`) y detecta los hilos antiguos con actividad. Por eso:

- **No reejecutes el script por canal ni lo verifiques con el CLI.** Relanzarlo con `--sin-filtro`, con otros `--workers` o barriendo respuestas a mano con `xargs` duplica el tiempo sin cambiar el resultado.
- **No montes extractores propios con `jq`/`xargs`.**
- **No reescribas el índice con un script propio ni vuelques los JSON a un fichero intermedio.** `barrido.py` ya deja `indice.txt` y `detalle.py` ya saca el texto íntegro de un id.
- Si un hilo concreto necesita más contexto, se lee ese hilo con `detalle.py <dir> <id>`, no el canal entero.

### Respaldo: CLI de Teams

Solo si el script falla (Graph no disponible, cambio de contrato del paquete compartido). En ese caso, y solo entonces: lista los raíces y filtra por fecha en local, lee las respuestas de todos los hilos del rango con concurrencia acotada a **8 procesos** (`xargs -P 8`), procesa los JSON en una sola pasada y **relanza solo** los que tengan `.err` no vacío, con `-P 2`. Un `.err` no vacío significa «respuestas no leídas», nunca «sin respuestas». Aplica el criterio de parada de `/product-forge-teams` (raíces consecutivos anteriores al inicio del rango, ignorando outliers) e itera `--pages 4`, `8`… sin ampliar páginas «por verificar». Si se usa esta vía, hay que decirlo en el bloque de limitaciones: puede haber hilos truncados a 50 respuestas.

## Procedimiento

1. **Alcance**: resuelve los parámetros anteriores y la **lista de miembros de ProductForge** (de `team.adoc`, según tus reglas comunes).
2. **Obtención en un único barrido** (solo lectura). El trabajo de red lo hace **un proceso**, no 15 subagentes: lanza **tú** `scripts/barrido.py`, que recorre todos los canales del alcance en paralelo dentro de una sola invocación y deja un JSON por canal **y el `indice.txt`**. El procedimiento y los detalles de lectura están en **«Lectura de Teams»**, más arriba:

   ```bash
   python3 .opencode/skills/product-forge-incidencias/scripts/barrido.py \
     "<desde_iso>" "<dir_salida>" [--canales 1,2,4] [--workers-canal 16]
   ```

   Los hilos antiguos con actividad en el rango se buscan **por defecto** (no hay que pasar nada); `--sin-ultima-actividad` lo desactiva. Última medición disponible: **23,6 s para 16 canales** con `--workers-canal 16`, en la ventana 18/10–17/12/2026. Revalida el dato si cambia el extractor o el runtime; no lo presentes como garantía.

   Si un canal sale con `error`, indícalo como limitación del canal. Si el usuario acota canales, pásalos en `--canales`; si pide excluir los de implantación, no incluyas los 9–15 e indícalo en el alcance del informe. Si ya hay datos recientes de esta sesión con el mismo alcance, reutilízalos.

   **Omisiones compartidas.** `barrido.py` lee el bloque JSON de la issue #51080 al inicio. Mantiene los hilos originales en el JSON del barrido con la marca `omision_local`, pero los omite del índice de clasificación y de las consultas auxiliares de PR/ITSMECOM. No abras el JSON bruto para volver a incluirlos. Si `gh` no puede leer la issue o su bloque no se puede validar, el barrido aborta antes de leer Teams: no continúes ni publiques con una política desconocida. Las omisiones no se cuentan como «resueltos», «ajenos» ni otros omitidos de clasificación; se resumen solo en la salida local del barrido.

    **Hilos excluidos por relevancia.** Cada `canal_NN.json` trae ahora un array `excluidos` con los hilos que no pasaron el filtro de mención (canal 2), el reforzado (canales 8-16) o la comprobación de destinatario, cada uno con `motivo`, `webUrl`, `texto_raiz`, `autor_raiz_es_squad` y `menciones_otras`. Léelo al clasificar: los de motivo `causa fuera de Pacman, reclamada por el squad` y `destinatario ajeno: …` se cuentan como omitidos; los de `sin mención ni participación del squad` cuyo asunto parezca de Producto/Storefront y los marcados `dudoso: true` (motivo `dudoso: sin mención ni destinatario claro`) no se omiten en silencio: en modo no interactivo, anota la incertidumbre al final con el enlace y no los cuentes como clasificados. Pregunta solo si el usuario pide modo interactivo (ver `clasificacion.md`).

   **Jira: en línea, sin subagente.** Obtén los ITSMECOM abiertos **tú**, con el MCP de Jira, en paralelo con el barrido. No delegues la consulta ni hagas una búsqueda por tipo: usa la consulta combinada y pagina solo si hace falta. Procedimiento:
   1. **Búsqueda: UNA sola llamada con los dos tipos**, no una por tipo. Medido sobre el mismo alcance: dos búsquedas en paralelo tardan **909 ms** y una combinada **384 ms**, con idéntica cobertura (los mismos 8 tickets):
      - `project = ITSMECOM AND status not in (Resolved, Cerrado, Cancelado) AND labels = C-PacmanProduct AND "Equipo Asignado" in (jsdsoportepacman) AND (created >= <desde> OR updated >= <desde>) AND issuetype in (Incidente, "Solicitud de servicio") ORDER BY created ASC`
      Comprueba `total` y pagina con `start_at` hasta cubrirlo: devuelve 10 por página. El tipo de cada ticket viene en `issuetype`, así que se separan incidentes y consultas al clasificar, sin volver a consultar. **La JQL ya limita a `jsdsoportepacman`**: cualquier ticket que aparezca ahí es nuestro. Los ITSMECOM que estén en otra cola no se piden, no se clasifican y no se listan.
   2. **Comentarios**: `jira_get_issue_comments` con `max_results: 3` de todos los tickets **en paralelo** (`Promise.allSettled`). No pidas el histórico completo: el resto se consulta después solo del ticket que lo necesite. Ojo: `jira_search` y `jira_get_issue` no traen comentarios; hay que pedirlos aparte. No bajes de 3: medido, bajar a 2 ahorra un 29 % pero en ITSMECOM-5850604 el comentario que decide el diagnóstico era el 4º.
   3. Anota el campo `assignee` de la búsqueda: distingue «En curso, asignado a <nombre>» de «En cartera, sin asignar» en el informe.

   **PR enlazadas: estado en lote, obligatorio.** Antes de clasificar, resuelve el estado de las PR que los hilos enlazan. Sin esto la regla «hilo de externo con todas las PR aprobadas ⇒ ✅» y «hilo interno con todas las PR cerradas ⇒ omitir» **no se aplicaba nunca**, y en el informe del 18/10–04/11 se publicó como 🟠 🫥 un hilo cuya única petición era aprobar una PR que ya estaba `MERGED` y `APPROVED` (`app-ecommhub#1108`).

   ```bash
   python3 .opencode/skills/product-forge-incidencias/scripts/prs.py "<dir_salida>" [--json] [--hilos <id> ...]
   ```

   - Lee los JSON del barrido (no llama a Teams ni a Jira) y resuelve todas las PR en **una llamada GraphQL en lote** (~1,7 s para 40 PRs, frente a un proceso `gh pr view` por PR). Cada hilo trae ya su campo `prs`, extraído de los `href`.
   - Si una PR no existe o su repo no es accesible, GraphQL falla el lote entero; el script lo **parte en dos y reintenta**, así una PR borrada cuesta unos reintentos y no pierde el estado de las demás.
   - Una PR que no se pudo resolver sale como `DESCONOCIDO`: **no apliques la regla de PR cerrada/aprobada** sobre ella y decláralo en limitaciones.

   El `teams-extractor` **solo** hace falta para algo que el barrido no da: los **informes previos** de los últimos 7 días cuando se va a publicar, o una duda material sobre un hilo concreto (pásale el `rootId` y dile que **no relea el canal**).

   **ITSMECOM citados en los hilos: verificación en lote, obligatoria.** Un hilo puede quedarse sin feedback aunque su caso se haya cerrado en Jira, y un ticket puede haberse reasignado fuera de Pacman. Antes de clasificar, resuelve el estado de los ITSMECOM que citan los hilos y **omite los que estén cerrados o ya no estén asignados al squad**:

   ```bash
   python3 .opencode/skills/product-forge-incidencias/scripts/itsmecom.py "<dir_salida>"
   ```

   - Extrae las claves del título, del cuerpo raíz y de todas las respuestas de cada hilo (no llama a Teams) y emite una JQL `key in (...)` lista para pegar, troceada cada 40 claves.
    - Con esas claves, **una sola llamada** a `jira_search` con `fields=status,customfield_18260` (`Equipo Asignado`): la decisión de mantener u omitir el hilo depende solo del estado y del equipo asignado. No pidas descripción, labels ni `*all`. Lee comentarios solo de los tickets abiertos que sigan siendo candidatos y cuando aporten contexto necesario. Marca los hilos cuyo único ITSMECOM viene en un resumen del bot (varios tickets en un mensaje de reunión): esos no son hilos de incidencia.
   - **La decisión se toma SOLO por estado y `Equipo Asignado`.** Las etiquetas (`C-PacmanProduct`, `C-StoreFront`, `ASIGNACION_INCORRECTA`…) **no se usan**, ni a favor ni en contra. Regla completa en [clasificacion.md](clasificacion.md).
   - La cola válida es `jsdsoportepacman` («N2 Pacman»), la misma que filtra la consulta principal. Otros equipos —incluido `jsddesarrollopacmanproduct` («N3 Pacman»), que es desarrollo, no soporte— cuentan como fuera de Pacman y el hilo se omite citando el equipo real.
   - Ojo: la cola `Equipo Asignado = jsdsoportepacman` es **compartida por todos los squads del área**. Esta verificación es solo para los tickets **citados en hilos**; la consulta principal de abiertos mantiene su filtro, porque sin él la misma ventana pasa de 8 a 62 tickets de Imagen, Assets, Grids, Menú y Tags.

3. **Clasificación y cotejo (tuyos), en una sola pasada de lectura:**
   1. Lee **`indice.txt`** (~28 KB) y haz el triage de los hilos con esa línea.
   2. Pide el texto íntegro de **todos** los candidatos en **una sola invocación** de `detalle.py` (ver «Lectura en una sola pasada»). No abras los `canal_NN.json` para clasificar ni generes ficheros intermedios.
   3. Clasifica cada hilo y ticket aplicando [clasificacion.md](clasificacion.md) sobre los datos **íntegros** de los candidatos (sin resumir ni recortar), y aplica las reglas de PR con el estado que devolvió `prs.py` y las de ITSMECOM con el estado y el equipo que devolvió Jira.
   3-bis. **Cierres declarados en el chat de Incidencias (obligatorio, siempre, antes del informe).** Un hilo puede resolverse **fuera de su propio hilo** —en una reunión, por chat o tras un despliegue— y **no quedar constancia dentro**; el squad comenta esos cierres en el chat de Incidencias en lugar de responder en cada hilo, para no hacer ruido. Por eso, **antes de cerrar la clasificación**:
      - Lee el chat de Incidencias (`19:c464808cd0a54e2ba8ee742d995f2341@thread.v2`, el mismo destino donde se publica) con `python3 -m teams chat messages --chat "19:c464808cd0a54e2ba8ee742d995f2341@thread.v2" --top 60 --json` y `PYTHONPATH="$PWD/.opencode/skills/_shared/scripts"`. **Ese chat no solo contiene informes: también hay conversación de trabajo**, y de ahí salen decisiones que afectan a la clasificación (p. ej. un «no se puede configurar, necesita desarrollo»).
      - Cruza cada cierre anunciado con los pendientes: **un hilo marcado como resuelto en el chat deja de ser pendiente** y sale de los bloques 1-4, aunque dentro del hilo no haya ninguna respuesta que lo cierre y aunque la última actividad siga siendo del solicitante.
      - Para el 5º bloque aplica «Informes previos»: si el hilo **ya se publicó como resuelto** en un informe anterior, se omite; si **nunca se publicó como resuelto**, entra en «Hilos externos resueltos» con el resumen del cierre.
      - **Cierres intermitentes:** si un hilo se publicó como resuelto, después volvió a figurar como pendiente en informes posteriores y hoy se vuelve a marcar como resuelto, aplica la regla de informes previos y omítelo. Si la evidencia no permite decidir, anota la duda en el bullet o en «Clasificación no concluyente / pendientes de verificar»; no la resuelvas por intuición.
      - Si el chat no se puede leer (autenticación, `az login` caducado), **dilo como limitación** y no apliques la regla en ese informe: no supongas cierres ni los inventes.
   3-ter. **Triaje de escalado de los ITSMECOM (obligatorio).** Antes de cerrar la clasificación, recorre los ITSMECOM pendientes y decide si alguno es de Tags, Grids, Imagen o Insights, o si conviene devolverlo al origen. Criterios y formato en [triaje-escalado.md](triaje-escalado.md). Con los últimos comentarios de cada ticket ya leídos para clasificar, esto no necesita llamadas nuevas.
   4. **Revisión de incertidumbres (obligatoria, no interactiva por defecto):** revisa todos los elementos y aplica «Dudas no resueltas» de [clasificacion.md](clasificacion.md). No uses `question` ni bloquees el informe por dudas: conserva cada elemento en su bullet con `⚠️ Clasificación no concluyente: …` o, si no hay una clasificación defendible, añádelo al final en «Clasificación no concluyente / pendientes de verificar», con enlace y el dato que falta. Si no hay dudas, no es necesario añadir un aviso. Solo usa `question` si el usuario ha pedido expresamente modo interactivo o que le consultes las dudas.
   5. Antes de presentar nada, revisa el conjunto:
      - Coherencia con clasificaciones previas de la sesión para el mismo hilo o ticket.
      - Que todo hilo que cita un ITSMECOM se ha cruzado contra Jira por estado y equipo, sin decidir por etiquetas.
      - Que los hilos cuya causa se ha ubicado fuera de Pacman/Storefront y **no tienen ninguna petición viva hacia el squad** están marcados ✅ y no como pendientes, y que los que sí reclaman algo a Pacman/Storefront siguen pendientes.
      - Las limitaciones y la cobertura de los extractores (rango cubierto, canales inaccesibles, miembros no verificados, lecturas fallidas) se muestran al usuario.
4. **Presentación (informe mínimo)**: compón el informe según «Formato del informe» y muéstralo. Ampliar contexto solo si el usuario lo pide (vuelve a delegar el hilo/ticket concreto).
5. **Si el prompt pide preview o no publicar**: muestra el borrador exacto y el destino previsto, sin enviarlo. Si no lo pide, continúa con la publicación automática.
6. **Si se publica** (acción que modifica estado):
    1. Con los informes previos devueltos por `teams-extractor`, aplica las reglas de «Informes previos» y compón el **borrador** según «Mensaje de publicación». Indica al usuario cuántos resueltos se han omitido.
    2. Comprueba que las advertencias de incertidumbre están visibles en **todo** lo que entra en el mensaje (también hilos que solo entran en la publicación, como resueltos o internos). Resuelve el destino: chat de grupo por defecto o el destino indicado en el prompt. En modo normal no muestres una preview previa ni solicites confirmación: usa la autorización recurrente descrita arriba. Si el usuario pide preview, detente antes del envío y muestra el texto exacto y el destino. Si solicita modo interactivo, sigue sus instrucciones explícitas.
    3. Publica automáticamente el texto exacto en el destino elegido (skill `/product-forge-teams`), tras repetir la comprobación previa. No permitas que el texto cambie entre borrador y envío.
   4. Informa del resultado. Recuerda que los mensajes enviados no se pueden editar ni borrar.

## Formato del informe (escaneo)

**Por defecto el informe es mínimo.** El contexto se da solo si el usuario lo pide. No muestres preview largo ni explicaciones no solicitadas.

Cada hilo o ticket lleva **dos emojis**, siempre **los primeros tras el número de cada línea** y en este orden: 1º criticidad, 2º atendido (significado en [clasificacion.md](clasificacion.md)). El segundo emoji es **uno solo** de 🫥, 🏃‍♂️‍➡️, 📅, ⛔ o ✅: ese campo resume el frente, así que ⛔ no se añade al lado de otro, lo sustituye. En ITSMECOM no se usa ⛔ nunca: si el ticket no está en `jsdsoportepacman` no se lista ni se clasifica, y si está en la cola del squad, nunca es «pendiente de terceros».

1. Una línea de alcance: canales, rango, zona horaria (`Europe/Madrid`) y nº de hilos relevantes. Indica que Q - Soporte API Storefront y los Imp. XXX se han filtrado por mención a Storefront + URL de API de Producto, y que los hilos que citan un ITSMECOM se han verificado contra Jira por estado y equipo asignado.
2. Tabla resumen por canal **solo sobre pendientes** (🫥, 🏃‍♂️‍➡️, 📅 y ⛔): nº de pendientes y su desglose por criticidad 🔴 🟠 🟡 ⚪ y por atención 🫥 🏃‍♂️‍➡️ 📅 ⛔, solo con los canales que tengan pendientes. En la fila ITSMECOM el ⛔ es siempre 0. Los recuentos se obtienen contando tu clasificación, no se estiman. Incluye ITSMECOM como una fila más.
3. **Pendientes (🫥, 🏃‍♂️‍➡️, 📅 y ⛔)**, ordenados según «Orden», **una sola línea por elemento**: criticidad + atendido · fecha · antigüedad · canal · autor · tema en pocas palabras · URL completa en texto visible · **nombre en negrita de la persona del squad que lo lleva**. Marca con «(PR abierta)» los hilos del equipo. Separa hilos de Teams, incidencias ITSMECOM y consultas ITSMECOM. **Un hilo y su ITSMECOM son un único bullet** (ver «Duplicados hilo ↔ ITSMECOM»).
4. **Triaje de escalado (obligatorio cuando hay alguno).** Al cerrar el bloque ITSMECOM, si algún ticket parece de otro squad, añade una línea final «**Posible mal escalado:** N tickets. ITSMECOM-XXXX → C-PacmanTags (motivo). …». El procedimiento y los criterios están en [triaje-escalado.md](triaje-escalado.md). **Es solo una recomendación**: no se cambian etiquetas ni se saca el ticket del listado hasta que el usuario lo pida. Si no hay ninguno, la línea no aparece.
5. No listes por defecto resueltos (✅), informativos, motivos ni observaciones. Añade una única línea final «Omitidos: N resueltos, N informativos, N PR cerradas, N por ITSMECOM cerrado o fuera de Pacman, N ajenos al squad». Los ITSMECOM fuera de `jsdsoportepacman` se descartan al leerlos y solo se cuentan en esa cifra, nunca se clasifican. Los recuentos se obtienen de la clasificación, no se estiman. Añade «Clasificación no concluyente / pendientes de verificar» al final cuando haya elementos que no se puedan asignar con rigor a un bloque. Avisa de las limitaciones que afecten al resultado (canal inaccesible, miembros no verificados, truncado, ticket no consultable). El recuento «ajenos al squad» incluye los hilos de Incidencias 🐞 sin mención ni participación del squad.
   Los hilos de la lista compartida no se muestran ni se suman a esos recuentos: no son una conclusión de clasificación, sino una instrucción persistente explícita.

**Orden dentro de cada bloque** (informe y mensaje): primero por criticidad (🔴, 🟠, 🟡, ⚪) y, dentro de la misma, por atendido (🫥, ⛔, 📅, 🏃‍♂️‍➡️, ✅). A igualdad de ambos, del más antiguo al más reciente.

### Duplicados hilo ↔ ITSMECOM

Un mismo asunto llega a menudo **por dos vías**: el hilo de Teams y el ticket ITSMECOM que se abrió desde él (el bot `srvcsopcomerciax` responde «🔵 Se ha creado el ticket ITSMECOM-N para tu consulta») o que trata el mismo caso. **No son dos elementos: son uno.** Reglas:

- **Un solo bullet point.** Cuando detectes que un hilo y un ITSMECOM son el mismo asunto, **no los listes por separado**: publica **una única línea** con **los dos enlaces**, y **el del hilo primero**. Formato: `<criticidad> <atendido> [<título del hilo>](<webUrl del hilo>) e [ITSMECOM-N](https://jira.inditex.com/jira/browse/ITSMECOM-N) · dd/mm — <resumen>`. El bullet va en el bloque que corresponda según el estado final (si queda pendiente, en «Hilos abiertos por personas externas»; si queda resuelto, en «Hilos externos resueltos»), **no en los dos bloques**.
- **Cómo detectarlo:** (1) el hilo cita la clave en el raíz o en cualquier respuesta; (2) el bot la creó desde el hilo; (3) mismo título o mismo síntoma y mismo producto/tienda. Ojo: el extractor puede recortar las respuestas de los hilos largos, así que un ticket citado solo al principio puede escaparse; si sospechas, compruébalo con `detalle.py --completas`.
- **Estado: manda el cambio más reciente de los dos.** Para decidir criticidad y atendido, **cruza hilo y ticket y quédate con la información más actual** —el último comentario del ticket, su cambio de estado o su reasignación frente al último mensaje del hilo, y viceversa—. No vale aplicar solo la regla del hilo ni solo la del ticket:
  - Si el **ticket va por delante** (p. ej. ya tiene diagnóstico y está escalado a otro equipo) aunque el hilo se quedara en «lo reviso», el estado es el del ticket.
  - Si el **hilo va por delante** (el squad ya respondió y el ticket sigue sin tocar), el estado es el del hilo.
  - **Un ticket que sale de la cola `jsdsoportepacman`** (a otro equipo) **no se clasifica ni se lista**: deja de interesarnos y el bullet se resuelve con el hilo. Si el hilo sigue con petición viva hacia el squad, manda el hilo y el bullet sigue pendiente; si no aporta nada nuevo, el bullet pasa a resueltos citando el equipo real. El ticket en sí no aparece como pendiente ni como bloqueado.
- **Regresión, no duplicado nuevo:** si el ticket nuevo repite el título y el síntoma de otro **ya cerrado**, descríbelo como **regresión** del anterior y cita la clave vieja en el resumen, en lugar de presentarlo como un caso independiente.
- El resumen del bullet debe reflejar **la conclusión más reciente de las dos vías**, no una mezcla de ambas.

## Mensaje de publicación (borrador y envío)

- **Título**: primera línea del mensaje (el aviso de IA obligatorio va al final, skill `/product-forge-teams`): `**Temas pendientes entre dd/mm/aaaa y dd/mm/aaaa**` (inicio y fin del informe), seguida de línea en blanco. Es la única línea que no es un elemento numerado ni cabecera de bloque.
- Mensaje **conciso**, **un tema por línea en una lista numerada** (`1. `, `2. `…), con las particularidades de formato de `/product-forge-teams`. Sin línea de «Urgente» ni texto adicional.
- **Numeración continua en todo el mensaje:** los elementos se numeran `1.`, `2.`… sin reiniciar entre bloques (el primer número de cada bloque fija el inicio de su lista), para poder referirse a cada tema por su número. Las líneas de ejemplo de este documento usan `- ` solo por brevedad: en el mensaje real llevan número.
- **Cinco bloques**, en este orden, cada uno ordenado según «Orden» y omitido si está vacío: 1º «Hilos abiertos por personas externas» (🫥/🏃‍♂️‍➡️/📅 de Teams); 2º «Incidencias ITSMECOM»; 3º «Consultas ITSMECOM»; 4º «Hilos internos» (hilos del equipo con PR abierta); 5º «Hilos externos resueltos» (✅ iniciados por personas externas). Los bloques 1 a 4 llevan solo pendientes; los ✅ van solo en el 5º. En el bloque 4 no se usa 📅: su desarrollo es la propia PR.
- **Invariantes por bloque (obligatorios, se comprueban antes de enviar)**:
  - **Bloque 1**: el raíz lo ha escrito alguien **que no es miembro de ProductForge** y el hilo tiene petición viva hacia el squad. Un hilo abierto por un miembro del squad **nunca** va aquí.
  - **Bloque 4**: solo hilos con **al menos una PR en estado `OPEN`**. Un hilo del equipo sin PR abierta no entra (si su causa está fuera, es ✅ omitido; si es una petición interna sin PR, va al informe, no al mensaje). El texto del enlace es **el título de la PR**, sin prefijo de canal.
  - **Bloque 5**: ✅ iniciados por personas externas. Los ✅ de hilos internos no se publican.
  - **Canal**: en los bloques 1 y 5 el texto del enlace lleva el canal real del hilo. Si un hilo está en Incidencias 🐞, se pone «Incidencias 🐞», no el canal donde se cree que debería estar.
- **Hilos de Teams**: `N. <criticidad> <atendido> [título](webUrl) · **<Nombre>** · dd/mm`. En el 1er bloque el texto del enlace empieza por el nombre completo del canal (`[<Canal>: <título>]`, sin sufijo «Canal …»). En hilos del equipo, el texto es el título de la PR (`gh pr view`), la principal si hay varias.
- **Hilo con ITSMECOM (duplicado)**: una sola línea con **los dos enlaces y el del hilo primero**: `N. <criticidad> <atendido> [<título del hilo>](<webUrl>) e [ITSMECOM-N](https://jira.inditex.com/jira/browse/ITSMECOM-N) · **<Nombre>** · dd/mm — <resumen>`. No se duplica el elemento en dos bloques ni en dos líneas. Detalle en «Duplicados hilo ↔ ITSMECOM».
- **Líneas ITSMECOM**: `N. <criticidad> <atendido> [ITSMECOM-N](https://jira.inditex.com/jira/browse/ITSMECOM-N): <título> · **<Nombre>** · dd/mm — <estado>. <descripción>`. El enlace va **solo sobre el ID**; la fecha es la de creación. El estado es «En curso, asignado a <nombre>» o «En cartera, sin asignar». La descripción (ver clasificación) es obligatoria. Aquí ⛔ no aparece nunca: los tickets de otra cola no se listan y los de la nuestra nunca están bloqueados por terceros.
- **Persona de contacto, en negrita, tras el enlace**: va **justo después del enlace** al hilo o al Jira y **antes de la fecha**, como `· **Nombre** ·`. Sirve para saber a quién preguntar por el estado, así que tiene que ser **una persona del squad**, no el solicitante ni el equipo de Jira.
  - **ITSMECOM:** el `assignee` del ticket si es una persona del squad. Si está en «Usuario Genérico Soporte» o sin asignar, **no se pone nombre** (no hay a quién preguntar) y la línea sigue sin ese campo.
  - **Hilos de Teams:** el **último miembro de ProductForge** que intervino en el hilo, sea quien lo está revisando o quien ya respondió. Si el hilo no tiene ninguna intervención del squad (🫥 sin respuesta), **no se pone nombre**.
  - **Hilo con su ITSMECOM:** manda el del ticket si tiene asignado a una persona del squad; si no, el del hilo.
  - **Solo el nombre de pila** (p. ej. `Angel`, `Elias`, `Adrián`), sin apellidos, sin cargo y sin correo. Si en el squad hay **dos personas con el mismo nombre de pila**, se usa **nombre + primer apellido** solo para esas dos, y solo para distinguirlas (p. ej. `Jose Baz` y `Jose Neto`, `Adrián Rábade` y `Adrián Touza`). Con un único tocayo en el squad, el nombre de pila basta aunque fuera del squad haya más gente llamada igual. Si en la línea ya aparece ese nombre como autor del último mensaje, no se duplica.
  - La lista de miembros y sus nombres sale de `team.adoc` (más Elias Ferreiro Borreiros); la ambigüedad se resuelve ahí, no por lo que parezca el nombre completo de Jira o Teams.
  - Un hilo o ticket sin persona del squad **no lleva el campo**: no se inventa, no se pone «—» ni el nombre del solicitante.
- **Resumen de estado**: en TODOS los hilos 🏃‍♂️‍➡️, 📅 y ✅ añade tras la fecha ` — <resumen breve>` (ver clasificación). Los 🫥 no llevan resumen. En los 📅 el resumen cita la clave PACMAN del desarrollo.
- **Texto limpio**: cada hilo o ticket aparece una sola vez; sin corchetes (quítalos de títulos y resúmenes) ni textos truncados; mantén una única fuente del texto.
- **Comprobación previa al envío**: valida con regex que cada línea numerada cumple el formato anterior. Para las líneas con duplicado hilo + ITSMECOM el patrón admite el segundo enlace: `^\d+\. (🔴|🟠|🟡|⚪) (🏃‍♂️‍➡️|📅|⛔|🫥|✅) \[[^\[\]]+\]\(https://[^)\s]+\)( e \[[^\[\]]+\]\(https://[^)\s]+\))?(: [^\[\]]+?)?( · \*\*[^*]+\*\*)? · \d\d/\d\d( — [^\[\]]+)?$`. No envíes si alguna falla.
- Avisa de que los mensajes enviados no se pueden editar ni borrar.

### Informes previos

Con los informes `Temas pendientes entre …` de los últimos 7 días que devuelve `teams-extractor`, **omite del 5º bloque los ✅ que ya aparezcan como resueltos** en alguno (identifícalos por `webUrl`/clave). Los hilos todavía abiertos (🫥/🏃‍♂️‍➡️, incluidos ITSMECOM) **se incluyen siempre**, y un hilo que antes estaba pendiente y ahora está resuelto se incluye como resuelto. Si el 5º bloque queda vacío, omítelo. Informa al usuario de cuántos se han omitido y de qué mensaje(s), o de que no había informe previo. Si `teams` no pudo leer el hilo, indícalo como limitación y no omitas nada.

Esta regla se aplica **también a los cierres declarados en el chat de Incidencias** (ver «Cierres declarados en el chat de Incidencias»). Caso real (23/11/2026): el hilo «GridSF calienta el render del siguiente milestone» se publicó como resuelto el 13/11, volvió a figurar como pendiente en los informes del 16, 17, 18 y 20/11 y ese día se volvió a marcar como resuelto en el chat; al haberse republicado como pendiente después, omitirlo puede parecer que sigue abierto, así que la decisión se consultó con el usuario y se optó por omitirlo por informe previo.

## Reglas

Aplican además tus reglas comunes (castellano, horas en `Europe/Madrid`, no inventar, mostrar limitaciones, confirmación explícita).

- Pasa a los extractores la norma de castellano y la de horas.
- Los extractores son de solo lectura; clasificar y publicar lo haces tú. No uses `question` por defecto. En este flujo, publica automáticamente con la autorización recurrente descrita al inicio; si el prompt cambia el destino y pide publicar, considéralo autorización explícita para ese destino en esa ejecución. Respeta siempre las peticiones de preview o de no publicar. Usa preguntas y confirmación interactiva únicamente si el prompt solicita expresamente ese modo.
- **Eficiencia de lectura (obligatorio):** ejecuta un solo barrido para todos los canales, consulta Jira en paralelo y evita fan-out por canal y consultas Jira repetidas. La última medición disponible del barrido fue 23,6 s/16 canales; el tiempo restante depende del juicio de clasificación, no de releer transcripciones completas. Lee `indice.txt` una vez, pide el detalle de todos los candidatos en **una sola invocación** de `detalle.py` y no abras JSON completos ni hagas rondas por canal. Medido en el informe del 18/10–04/11: sin este flujo se leyeron 550 KB para clasificar 26 KB útiles (el 83 % del texto descartado).
- **Triaje de escalado: se propone, no se ejecuta.** Cada ITSMECOM de la cola se revisa para ver si está mal escalado a Products. La propuesta (squad destino y motivo) va en una línea al final del bloque ITSMECOM y **el ticket sigue en el listado como pendiente**. Reasignar etiquetas exige que el usuario lo pida y lo confirme; nunca se hace por iniciativa propia. La causa se busca en los **últimos comentarios**, no en el título ni en la etiqueta actual. Si el diagnóstico no es claro, la propuesta es devolverlo al equipo de origen, no a otro squad.
- **ITSMECOM citados: nunca a ojo.** Todo hilo que cite un ticket se cruza contra Jira por **estado** y **`Equipo Asignado`**; las etiquetas no se usan. Un hilo cuyo ticket está en la categoría Done o ya no está en `jsdsoportepacman` **no se lista como pendiente**. Y el ticket en sí, si no está en la cola del squad, **no se clasifica**: ni pendiente, ni bloqueado, ni ⛔. Si no se pudo consultar el ticket, dilo como limitación y no apliques la regla.
- **PR de un hilo interno: estado de hoy, no del informe anterior.** Antes de listar un hilo del bloque «Hilos internos (PR abierta)», comprueba en el `prs.json` de **este** escaneo que su PR sigue `OPEN`. Si está `MERGED` o `CLOSED`, el hilo se omite por «PR cerradas». Copiar el estado del informe de ayer es el fallo que publicó cuatro hilos internos con la PR ya mergeada el 08/12/2026.
- **Desarrollo planificado ⇒ 📅, nunca a ojo.** Un elemento que se clasificaría como atendido en curso y tiene una tarea PACMAN de desarrollo enlazada se marca 📅 en lugar de 🏃‍♂️‍➡️, con el resumen citando la clave. Los 🫥 siguen siendo 🫥 y los hilos internos del bloque 4 no lo usan. Se comprueba con `jira_get_issue_links` en lote, no por lo que parezca el texto. Detalle en `clasificacion.md`, «Estado de atención».
- **La persona de contacto es del squad, nunca del solicitante.** Tras el enlace va en negrita quien lleva el caso: el `assignee` del ITSMECOM si es una persona del squad, o el último miembro de ProductForge que intervino en el hilo. Se escribe **solo el nombre de pila**; **nombre + primer apellido solo si en el squad hay dos personas con el mismo nombre**. Sin persona del squad, el campo no se pone. Se toma de los datos, no se deduce del contenido.
- **⛔ es un estado del campo de atención, no un adorno.** Se usa cuando el **hilo** espera a otro equipo con dueño identificable o dependencia explícita, y el resumen dice de quién se espera. Sustituye a 🏃‍♂️‍➡️ o 📅, no se suma a ellos: un bloqueado lleva `🟠 ⛔`. **En ITSMECOM no se usa nunca**: si el ticket está fuera de `jsdsoportepacman` no se clasifica ni se lista, y si está en la cola del squad la pelota es nuestra, aunque se pida ayuda a otro equipo. Esperar un dato o una confirmación del solicitante tampoco es bloqueo. Detalle en `clasificacion.md`, «⛔ Bloqueado o pendiente de terceros».
- **Respuesta del squad que contesta la consulta ⇒ ✅, sin preguntar.** Si el último mensaje de un miembro del squad da el dato que se pedía o explica cómo hacerlo, el hilo es ✅ aunque el solicitante no haya confirmado. No se pasa por el control de dudas ni se marca ⛔. Solo reabre una petición expresa nueva o una contradicción del solicitante.
- **Hilo sin respuestas: lee el raíz antes de clasificar.** Con `n_respuestas = 0` el raíz es el único contenido; decidir por el título es un error. Si el cuerpo no está disponible, marca el hilo «no verificable», nunca 🫥 por defecto.
- **Cierre del squad sin réplica ⇒ ✅.** Si el último mensaje es de un miembro del squad con una acción terminada (desplegado, corregido, mergeado, hecho) y nadie escribe después, el hilo está resuelto aunque el solicitante no haya confirmado. No aplica si el último mensaje del squad deja algo abierto o pregunta algo.
- **Dudas: no bloquean el modo predeterminado.** Ante diagnósticos sin acción terminada («no se reproduce»), reglas en conflicto, reaperturas ambiguas, causa en otro equipo sin ubicar o cualquier resumen no concluyente, no inventes una resolución ni detengas el informe. Si hay un bullet defendible, añade `⚠️ Clasificación no concluyente: …` con la duda concreta y el dato que falta; si no lo hay, añade el elemento al final en «Clasificación no concluyente / pendientes de verificar», con enlace. Usa `question` solo si el prompt pide expresamente preguntas o modo interactivo.
- **Modo interactivo opcional:** cuando el usuario lo solicite, consulta las dudas materiales con enlaces completos en línea propia y opciones claras. En modo predeterminado no hagas preguntas de clasificación.
- **Causa fuera de Pacman/Storefront ⇒ resuelto.** Si el squad ubica la causa en otro sistema (Core/Product Core, Adapter, Imagen, Navigation, Grids, Menú, Tags, Search, frontales o infraestructura) y el hilo se escala a ese equipo **sin ninguna petición viva hacia Pacman/Storefront**, el hilo es ✅ y no pendiente, aunque la conversación siga con otros equipos. Solo vuelve a pendiente si alguien reclama explícitamente algo nuestro. Una mera sospecha o un «lo revisamos con ellos» no cierra el hilo. Detalle y ejemplo en [clasificacion.md](clasificacion.md).
- **Hilo del squad que reclama revisión a otro squad ⇒ ✅ omitido.** Si el raíz lo escribe un miembro de ProductForge para pedir a otro equipo que revise lo suyo (jobs en KO por DataGravity o XMedia, datos que llegan mal desde Core…), el hilo no es una petición hacia Producto/Storefront: es trabajo ajeno y **nunca** se lista como pendiente ni como hilo interno. Una nota posterior del propio squad («quedan KOs que limpiar») **no** lo reabre; solo lo reabre una petición al squad desde otro autor.
- **Incidencias 🐞 solo con mención o participación del squad.** En el canal 2 la relevancia es estricta: mención al squad o a un miembro de ProductForge, o participación de un miembro. Sin ninguna de las dos, el hilo es ajeno y se omite citando el squad propietario. Ver [clasificacion.md](clasificacion.md).
- **Acuses ajenos no reabren.** Tras una respuesta concreta de cierre del squad, un «gracias», «lo tenemos en cuenta» o «lo probamos en la próxima ronda» de alguien ajeno **no** devuelve el hilo a pendiente. Solo lo reabre un mensaje que vuelva a reportar el problema, pida algo al squad o contradiga el diagnóstico.
- **Cierres declarados en el chat de Incidencias: se leen SIEMPRE antes de cerrar el informe.** Un hilo puede resolverse fuera de su propio hilo —en una reunión, por chat o tras un despliegue— y no quedar constancia dentro; el squad comenta esos cierres en el chat de Incidencias (el mismo destino donde se publica) en lugar de responder en cada hilo, para no hacer ruido. Por eso, antes de presentar o publicar nada, se lee ese chat (`python3 -m teams chat messages --chat "19:c464808cd0a54e2ba8ee742d995f2341@thread.v2" --top 60 --json` con `PYTHONPATH="$PWD/.opencode/skills/_shared/scripts"`), se cruzan los cierres con los pendientes y **un hilo marcado como resuelto en el chat deja de ser pendiente**, aunque dentro del hilo no haya ninguna respuesta que lo cierre. El 5º bloque se decide con «Informes previos»: si ya se publicó como resuelto, se omite; si nunca se publicó, entra como resuelto. **Cierres intermitentes** (publicado como resuelto, luego pendiente, hoy resuelto otra vez): aplica la regla de informes previos y omítelo; si la evidencia sigue siendo dudosa, anota la incertidumbre en el informe en vez de preguntar, salvo que el usuario haya pedido modo interactivo. Si el chat no se puede leer, dilo como limitación y no supongas cierres. **Ese chat no solo contiene informes: también hay conversación de trabajo**, y de ahí salen decisiones que afectan a la clasificación.

### Presupuesto medido del informe

De dónde se recortó:

| Consumo | Antes | Ahora |
|---|---|---|
| `indice.txt` | 28 KB | 28 KB |
| Detalle de candidatos | 116 KB en **4 llamadas** | ~68 KB en **1 llamada** |
| Hilos de más de 20 respuestas | 67 KB (3 completos) | 8,7 KB (−87 %) |
| Jira (búsqueda + comentarios) | 25 KB en 2 búsquedas | 25 KB en 1 búsqueda |
| Resolución de PR | no se hacía | ~1 KB, 1 llamada |
| Verificación de ITSMECOM citados | no se hacía | ~1 KB, 1 llamada |

No merece la pena, y está medido para que no se reintente: recomprimir los JSON (`indent=1` → plano, 430 → 358 KB) no ahorra nada porque el agente no los lee; recortar el cuerpo del índice a 150 caracteres solo baja un 6 %; y bajar los comentarios de Jira a 2 pierde diagnósticos completos.
