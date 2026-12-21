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

## Búsqueda (`jira_search`)

- Devuelve **10 resultados por página**. Comprueba siempre `total` y pagina con `start_at` hasta cubrirlo; no des por completo un resultado que solo trae la primera página.
- Para repartir resultados por tipo de ticket, lanza la consulta una vez por tipo añadiendo `AND issuetype = <tipo>` (los nombres con espacios van entrecomillados, p. ej. `"Solicitud de servicio"`) en lugar de filtrar a posteriori.
- Las consultas independientes pueden lanzarse en paralelo.

## Lectura de un ticket (`jira_get_issue`)

- **Lee SIEMPRE los comentarios** de cada ticket con `jira_get_issue_comments` (o el CLI), también si `jira_search` ya devuelve la descripción: ni la búsqueda ni `jira_get_issue` traen los comentarios (llegan vacíos). El `changelog` (histórico de estados/asignaciones) tampoco llega con `expand=changelog`: si hace falta, indícalo como limitación. Los **últimos comentarios** reflejan el estado real mejor que la descripción original (causa ya identificada, corrección aplicada, ticket pendiente solo de cierre) y deben condicionar la criticidad y la descripción de cada línea. Si no puedes leerlos, indícalo como limitación.
- Si hay muchos comentarios, pondera los que mencionan a Pacman, Products o Adapter. Sin comentarios, usa la descripción.
- Campos habituales: clave, título (`summary`), tipo, estado, asignado, fecha de creación. No inventes ninguno.
- Fechas en UTC: conviértelas a `Europe/Madrid` al mostrarlas.

## Enlaces

- URL de un ticket: `https://jira.inditex.com/jira/browse/<CLAVE>` (p. ej. `https://jira.inditex.com/jira/browse/ITSMECOM-123`).
- Si el ticket se enlaza dentro de un mensaje de Teams, sigue las reglas de formato de la skill `/product-forge-teams` (corchetes en títulos, etc.).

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

### Formato de la descripción al crear tickets

Al crear un ticket, estructura la descripción (Jira Wiki Markup) con **paneles**, no con encabezados:

- Cada sección (Contexto, Hipótesis, Objetivo, Criterios de finalización, etc.) va en su propio `{panel:title=Nombre de la sección}...{panel}`.
- **Sin color de fondo**: no uses `bgColor`, `titleBGColor` ni otros parámetros de color; solo `title`.
- No uses encabezados `h1.`–`h6.` para separar secciones.
- Deja una línea en blanco entre paneles.
- Dentro de cada panel puedes usar listas (`*`, `#`), `{{código}}` y enlaces con normalidad.

```text
{panel:title=Contexto}
Texto del contexto.
{panel}

{panel:title=Objetivo}
# Primer objetivo.
# Segundo objetivo.
{panel}
```
