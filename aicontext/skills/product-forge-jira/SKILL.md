---
name: product-forge-jira
description: Cómo interactuar con Jira (jira.inditex.com) para el squad Product Forge (Pacman Products) mediante el MCP de Jira o, como alternativa, el CLI. Incluye búsqueda con JQL y paginación, lectura de tickets y comentarios, formato de enlaces y reglas para operaciones que modifican estado. Úsala en cualquier flujo que consulte o actualice tickets de Jira.
---

# Product Forge: interacción con Jira

Referencia técnica reutilizable para consultar Jira. No contiene criterios de negocio (qué tickets interesan, qué JQL usar, cómo se presentan en un informe): eso es de cada flujo que la use. Las skills base `/jira-pacman` y `/jira-cli` aportan el contexto y el CLI; esta skill recoge los detalles técnicos del squad.

## Herramientas

- **Preferente: MCP de Jira.**
  - `jira_search`: búsqueda con JQL.
  - `jira_get_issue`: detalle de un ticket (sin comentarios ni changelog; para los comentarios usa `jira_get_issue_comments`).
- **Alternativa:** si el MCP falla, usa el CLI (skill `/jira-cli`) con la misma consulta.
- Si falla la autenticación o la herramienta no está disponible, indícalo como limitación en lugar de inventar datos.
- El MCP puede devolver campos adicionales aunque se pase `fields`. **Aplicar siempre `Proyección compacta` dentro de `execute` antes de devolver cualquier respuesta Jira al contexto**; no retornar `response`, `response.result` ni páginas crudas.

## Búsqueda (`jira_search`)

- Devuelve **10 resultados por página por defecto**; si la herramienta admite `limit`, pedir hasta 100 y comprobar siempre `total`, paginando con `start_at` solo si hace falta. No des por completa una búsqueda que solo trae una página.
- Para repartir resultados por tipo de ticket, lanza la consulta una vez por tipo añadiendo `AND issuetype = <tipo>` (los nombres con espacios van entrecomillados, p. ej. `"Solicitud de servicio"`) en lugar de filtrar a posteriori.
- Las consultas independientes pueden lanzarse en paralelo.

## Proyección compacta de respuestas MCP

La proyección es una **regla única para todos los flujos Jira**. La skill de negocio decide qué campos necesita; esta referencia define qué devolver. Preservar el orden de Jira y solo la paginación necesaria (`start_at`, `max_results`, `total`, `is_last`). Mantener los valores `null` de los campos seleccionados cuando indiquen que el dato falta; descartar todo campo no seleccionado.

- **Página de `jira_search`/`jira_get_project_issues`:** proyectar solo `key` y los campos requeridos por el flujo. Para la búsqueda combinada de incidencias Product Forge, solicitar `summary,status,issuetype,assignee,created,updated,priority,customfield_18260`; devolver `summary`, `status.name/category`, `issue_type.name/subtask`, `assignee.display_name`, fechas, `priority.name` y `custom_fields.customfield_18260.name`. Para verificación de ITSMECOM citado, solicitar solo `status,customfield_18260` y devolver `key,status.name,custom_fields.customfield_18260.name`. Pedir hasta 100 resultados por página si la herramienta lo admite y paginar hasta `total`. No propagar `id`, URL REST, descripción, reporter, project, labels, componentes, versiones, enlaces, comentarios vacíos, worklogs, perfiles/avatares ni otros datos auxiliares.
- **Resolución de sprint:** en `jira_get_sprints_from_board`, solicitar estado/paginación requeridos y proyectar solo `id,name,state,start_date,end_date` y paginación; descartar objetivo y demás metadatos si el flujo solo necesita elegir el sprint.
- **Issues de sprint:** en `jira_get_sprint_issues`, solicitar `summary,status,issuetype,parent,priority,assignee` y pedir hasta 100 resultados por página si se admite. Proyectar `key,summary,status.name/category,issue_type.name/subtask,parent.key,priority.name,assignee.display_name`, orden recibido y paginación. No incluir descripciones, fechas, labels, comentarios, worklogs ni enlaces.
- **Comentarios:** primer request con `max_results=1` para obtener solo `total` (descartar su cuerpo dentro de `execute`); segundo request con `start_at=max(0,total - 3), max_results=3`. Devolver `total` y solo `created`, el nombre de autor (`displayName` o `name`) y `body` de esos tres comentarios. Si `total=0`, no hacer el segundo request. No incluir IDs internos, avatares, `renderedBody` duplicado ni el resto de la página.
- **Detalle (`jira_get_issue`):** no solicitarlo si búsqueda/comentarios bastan; si falta un dato esencial, pasar `fields` explícitos y proyectar solo esos campos. No pedir `*all` ni `changelog` por defecto.

Ejemplo para una página de búsqueda; adaptar el mapa al conjunto mínimo del flujo, no copiar todos los campos del ejemplo a otras consultas:

```js
const response = await tools.jira.jira_search({ jql, fields, start_at, limit: 100 });
const page = response.result ?? response;
return {
  total: page.total,
  start_at: page.start_at,
  max_results: page.max_results,
  issues: page.issues.map((issue) => ({
    key: issue.key,
    summary: issue.summary,
    status: { name: issue.status?.name, category: issue.status?.category },
    issue_type: { name: issue.issue_type?.name, subtask: issue.issue_type?.subtask },
    assignee: issue.assignee?.display_name ?? null,
    created: issue.created,
    updated: issue.updated,
    priority: issue.priority?.name ?? null,
    assigned_team: issue.custom_fields?.customfield_18260?.name ?? null,
  })),
};
```

## Lectura de un ticket (`jira_get_issue`)

- **Lee comentarios solo dentro del alcance del flujo que consulta Jira.** `jira_get_issue_comments` es necesario cuando el flujo clasifica el estado real de un ticket; no amplíes la lectura a todos los resultados de una búsqueda ni a tickets cerrados o fuera de la cola si el flujo solo necesita verificar estado/equipo. En la daily, sigue `/product-forge-daily-report` y `/product-forge-incidencias`: comentarios solo de tickets abiertos pertinentes y aplica la sección `Proyección compacta` para obtener los recientes. El `changelog` (histórico de estados/asignaciones) tampoco llega con `expand=changelog`; si hace falta y no está disponible, indícalo como limitación.
- Si hay muchos comentarios, pondera los que mencionan a Pacman, Products o Adapter. Sin comentarios, usa la descripción.
- Campos habituales: clave, título (`summary`), tipo, estado, asignado, fecha de creación. No inventes ninguno.
- Fechas en UTC: conviértelas a `Europe/Madrid` al mostrarlas.

## Convención de cierre en informes Product Forge

- Al informar de trabajo abierto, pendiente o activo, considerar `Cerrada`, `To deploy` y `Discarded` como cerradas: excluirlas de las listas y recuentos de trabajo vigente.
- Es una convención de presentación, no cambia el estado real de Jira ni equipara sus transiciones. Si un flujo exige señalar las `Discarded`, mencionarlas aparte como descartadas, sin contarlas como trabajo activo.

## Enlaces

- URL de un ticket: `https://jira.inditex.com/jira/browse/<CLAVE>` (p. ej. `https://jira.inditex.com/jira/browse/ITSMECOM-123`).
- Si el ticket se enlaza dentro de un mensaje de Teams, sigue las reglas de formato de la skill `/product-forge-teams` (corchetes en títulos, etc.).

## Indicador de impedimento

El indicador amarillo **Impedimento** del menú contextual corresponde a `customfield_11764`, opción `14069`. No es un estado ni una label. Aplicarlo con `jira_update_issue` y verificar la persistencia.

## Operaciones que modifican estado

Crear, comentar, transicionar o asignar tickets **modifica estado**. En modo interactivo, hazlo solo tras una petición explícita y confirmación del usuario, salvo que el flujo ya tenga autorización recurrente. En modo no interactivo/desatendido, si el paso de escritura está definido por el flujo invocado, ejecútalo sin pedir confirmación ni exigir autorización repetida por ejecución, limitado a los tickets, campos y cambios previstos. No conviertas una tarea de lectura en una escritura ni inventes cambios que el flujo no contempla; si la correlación o la decisión es dudosa, no escribas y registra la limitación sin preguntar. Por defecto, todo uso de Jira es de solo lectura. Usa para ello las skills `/jira-pacman`/`/jira-cli`.

### Comentarios internos en ITSMECOM (Jira Service Management)

Solo aplica al proyecto **ITSMECOM**. Un comentario «interno» **no** es una restricción de visibilidad por rol/grupo: el campo `visibility` queda en `null` y es la propiedad de comentario `sd.public.comment = {"internal": true}` la que lo marca. Verificado el 09/12/2026 en ITSMECOM-5972280 (comentario ya marcado a mano en la UI).

- `jira_add_comment` (MCP) solo admite `visibility_type`/`visibility_value` (rol o grupo). Con `role`/`Developers` falló (`commentLevel`: el usuario no es miembro del rol) y no sirve para esto: **no lo uses para comentarios internos**.
- **Crear ya interno (vía preferente):** API de Service Desk, `POST https://jira.inditex.com/jira/rest/servicedeskapi/request/{CLAVE}/comment` con `{"body": "...", "public": false}` (el cuerpo es texto plano/wiki; autenticación básica con `$itxUser`/`$itxPass`). No probado todavía en escritura.
- **Alternativa:** publicar con el MCP y marcarlo después con `PUT https://jira.inditex.com/jira/rest/api/2/comment/{ID}/properties/sd.public.comment` y cuerpo `{"internal": true}`. No probado todavía.
- **Verificar (solo lectura):** `GET .../rest/api/2/issue/{CLAVE}/comment/{ID}?expand=properties` (debe mostrar la propiedad) o `GET .../rest/servicedeskapi/request/{CLAVE}/comment` (campo `public: false`).
- Es una escritura: en modo interactivo, pide confirmación con la vista previa del texto. En modo no interactivo/desatendido, publícalo sin confirmación solo si el flujo invocado incluye expresamente ese comentario y su destino. Si el usuario no pide expresamente «interno», no lo marques por tu cuenta, y si lo pide, no publiques uno público «para que lo pase él» sin avisarle.
- Si alguna de las dos rutas de escritura falla o se confirma otra distinta, corrige esta sección.

### Label del squad al crear tickets

El label del squad Product Forge es siempre `sq#product`. No uses `sq#productforge`, `sq#productForge` ni variantes similares, aunque otras skills (p. ej. `/jira-pacman`) lo mencionen para flujos de roadmap.

### Título (`summary`) al crear tickets

No antepongas el nombre del squad al título: ni `[Products]`, ni `[ProductForge]`, ni variantes. El label `sq#product` ya identifica al squad, así que el título solo lleva la descripción del trabajo (p. ej. `Sustituir la consulta DB2 de descubrimiento de MOCAs por la versión en 2 fases`).

Si luego abres una PR, el título de la PR es `[PACMAN-NNN] <summary exacto del ticket>`: al no llevar prefijo el summary, tampoco lo lleva la PR. Si cambias el summary de un ticket que ya tiene PR, actualiza también el título de la PR para que coincida.

### Formato de las descripciones Jira

Al crear o actualizar la descripción de un ticket, estructura el cuerpo (Jira Wiki Markup) con **paneles**, no con encabezados:

- Cada sección (Contexto, Hipótesis, Objetivo, Criterios de finalización, etc.) va en su propio `{panel:title=Nombre de la sección}...{panel}`.
- **Sin color de fondo**: no uses `bgColor`, `titleBGColor` ni otros parámetros de color; solo `title`.
- No uses encabezados Markdown (`#`, `##`, etc.) ni Jira Wiki Markup (`h1.`–`h6.`) para separar secciones, aunque el conversor o Jira los acepte.
- Deja una línea en blanco entre paneles.
- Dentro de cada panel puedes usar listas (`*`, `#`), `{{código}}` y enlaces con normalidad.
- En las rutas de endpoints incluidas en la descripción, representa los parámetros del path con nombres en mayúsculas y guiones bajos, sin llaves: `{{storeId}}` → `STORE_ID`, por ejemplo `/api/storefront/1/stores/STORE_ID/products/REFERENCE`. Jira puede interpretar las llaves como formato o macros y romper la ruta. Esta regla afecta a placeholders dentro de URLs, no al formato `{{código}}` usado para código inline.

```text
{panel:title=Contexto}
Texto del contexto.
{panel}

{panel:title=Objetivo}
# Primer objetivo.
# Segundo objetivo.
{panel}
```
