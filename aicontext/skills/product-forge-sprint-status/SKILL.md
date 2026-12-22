---
name: product-forge-sprint-status
description: "Prepara un resumen muy breve de las tareas del sprint de Product Forge, sus PRs, hilos de Teams y lo que falta para completarlas. Úsala para revisar el sprint o preparar/publicar el repaso de la daily."
---

# Product Forge: daily

## Algoritmo

1. **Resolver el sprint** del board Product Forge `81970`: usar el activo; si no hay uno iniciado, el futuro que debería iniciarse durante la semana actual. En el MCP de Jira, pasar `board_id` (y `sprint_id`) como cadena, por ejemplo `"81970"`. Si no se puede elegir uno inequívocamente por fechas/nombre, aclararlo.
2. **Obtener las tareas padre** del sprint, paginando Jira. En `jira_get_sprint_issues`, solicitar solo `fields=summary,status,issuetype,parent,priority,assignee` (la clave y el orden del sprint los devuelve Jira aparte). Excluir subtareas (`parent` informado o tipo Sub-tarea) y terminales (`Cerrada`/`Closed`, `Accepted`, `Discarded`, `Deployed`). No pedir descripción, fechas, labels ni `*all`: no se usan para seleccionar ni presentar las tareas.
3. **Buscar y consolidar las PRs de cada Jira** en GitHub sin repetir consultas:
   - Antes de buscar, llama una sola vez a `github.get_me` para establecer el contexto de permisos. Ejecuta `search_pull_requests` una vez por Jira padre, en paralelo; comprueba `total_count` y pagina esa misma búsqueda solo si hace falta. No repitas la búsqueda para transformar, filtrar o resumir resultados.
   - Confirma la asociación por clave/título/cuerpo o enlace y descarta coincidencias incidentales. Normaliza y deduplica las PRs por `owner/repo/number`, conservando todas las claves Jira relacionadas, para no volver a leer una PR compartida.
   - Reutiliza el estado, título y URL de la búsqueda. Pide `pull_request_read(method="get")` solo si falta un dato necesario; consulta `get_check_runs` una vez por PR única que siga `OPEN`. Lee comentarios solo cuando Jira y Teams no basten para concretar el siguiente paso. Paraleliza las lecturas necesarias.
   - El seguimiento del sprint no es una revisión técnica: no pidas diff, ficheros, reviews ni review threads y no emitas veredictos de aprobación. Usa los checks y comentarios únicamente como contexto de estado.
4. **Buscar los hilos de Teams en una sola consulta** del último mes en «SQUAD Product Forge 🛠️», filtrar localmente con el script incluido y enlazar los hilos coincidentes. Para cada hilo encontrado, leer sus respuestas antes de resumirlo.
5. **Mantener el orden del sprint** tal como lo devuelve Jira (rank/posición en el sprint), sin reordenar por prioridad; agrupar las tareas sin empezar al final, preservando entre ellas el orden original.
6. **Redactar muy brevemente** el siguiente paso. Usar `⛔` solo para dependencias externas confirmadas con el roster `ProductForge` de `team.adoc` (Elias Ferreiro Borreiros también cuenta como miembro); si hay duda, no marcar bloqueo. Comentarios, revisiones y CI pendientes del equipo son trabajo pendiente, no bloqueos.

## Búsqueda de hilos

- Canal: team `1301738f-827e-48ec-8770-3f0922c1c295`, channel `19:c2d93e0c05834c5f885f7ebbb2a82da8@thread.tacv2`.
- Usar `scripts/filter_sprint_threads.py` para hacer **una consulta paginada** del canal (último mes; hasta 8 páginas) y cruzar sus mensajes raíz con las claves Jira y las URLs de PR confirmadas. Pasar una opción `--issue-key` por Jira padre y una `--pr JIRA=URL` por cada PR confirmada. El filtro sigue esta precedencia: (1) clave en el asunto, (2) clave en el cuerpo de apertura, (3) URL de una PR asociada.
- No limitarse a hilos abiertos hoy ni a la fecha de inicio del sprint: un hilo antiguo puede seguir activo. Buscar solo mensajes raíz no eliminados. No inferir relación por similitud temática.
- Leer en paralelo las respuestas de los hilos coincidentes. Si el script informa cobertura incompleta, no presentes la ausencia de coincidencias como certeza. En el formato compacto, omitir `Enlaces` si no hay enlaces confirmados, sin añadir «Sin hilo».
- No usar `--since` con `channel messages`; filtrar fechas localmente. Empezar con dos páginas y ampliar a cuatro y ocho solo si la salida incluye `coverage_complete: false`; ignorar fechas anómalas aisladas y comprobar la cobertura con raíces consecutivas anteriores al inicio del periodo. Si ocho páginas no cubren el periodo, no afirmar ausencia de hilos no encontrados. `source_truncated` por sí solo no implica incompletitud si la salida certifica dos raíces consecutivas anteriores al periodo.
- El roster no es un filtro de asociación: puede publicar o responder cualquier miembro del canal. Para decidir si una dependencia es externa, cotejar su responsable con la sección `ProductForge` de `team.adoc`; considerar también miembro a Elias Ferreiro Borreiros aunque no aparezca en el fichero.

## Presupuesto de consultas GitHub

- Mantener una única búsqueda por Jira padre y un único registro en memoria de resultados; no repetir una búsqueda ya completada.
- Deduplicar las PRs por `owner/repo/number` antes de consultar estado, checks o comentarios. Una PR enlazada a varios Jiras se lee una sola vez.
- Usar los campos de la búsqueda para la asociación y el estado básico. Consultar checks solo para PRs abiertas; pedir comentarios únicamente si cambian la acción pendiente. No recuperar reviews, review threads ni diffs para el informe del sprint.
- Registrar en métricas las llamadas y los resultados de GitHub; los reintentos solo se cuentan cuando una consulta falla y se vuelve a ejecutar.
- En la daily combinada, registrar un span temporal por lote de búsquedas/checks. Proyectar el resultado dentro de `execute` a los campos usados por el informe (asociación, estado, URL y solo checks no omitidos): no devolver respuestas GitHub completas al contexto. Mantener el presupuesto de una búsqueda por Jira y una lectura de checks por PR abierta única.

## Salida

Cuando se use la skill de forma independiente, usar solo este formato, sin introducción ni notas adicionales. En el guion combinado, incluir este bloque como segunda sección después de incidencias, sin exigir que sea la única salida total:

```text
Sprint Status <NOMBRE DEL SPRINT>, <DÍA>

1. 🟥 [PACMAN-NNN](enlace Jira) Título
   - Estado: ⚠️ Persona asignada — siguiente pendiente concreto.
   - Enlaces: [Teams](enlace), [repo#123](enlace PR)
2. 🟨 [PACMAN-MMM](enlace Jira) Título
   - Estado: 🕘 Persona asignada — espera revisión del equipo.
   - Enlaces: [repo#456](enlace PR)
3. Sin empezar
   - ⬜ [PACMAN-XXX](enlace Jira) Título
   - 🟨 [PACMAN-YYY](enlace Jira) Título
```

- Mantener el orden Jira para tareas iniciadas/en curso; mover las no empezadas a un último grupo `Sin empezar`, conservando su orden. Enlazar cada clave Jira y mostrar prioridad: A++/A+ 🟥, A 🟧, B 🟨, C/D ⬜.
- `Estado`: `🕘` si el autor espera una acción del equipo (p. ej., revisión de PR); `⚠️` si el asignado tiene que actuar; `🏃‍♂️‍➡️` en progreso; `🫥` sin empezar; `✅` verificado sin pendiente; `⛔` solo bloqueo externo confirmado. Añadir persona asignada (o `Sin asignar`) y un pendiente concreto.
- Agrupar las tareas sin empezar en el último ítem numerado, con un subbullet por tarea (prioridad, clave Jira y título; sin Estado ni Enlaces). En las demás, incluir `Enlaces` solo si hay hilos o PRs confirmados, separados por comas; rotular PRs `repo#n`. Si Teams no está cubierto, no afirmar que no exista hilo.
- Cargar `product-forge-jira`, `product-forge-github` y `product-forge-teams` según corresponda. En Teams, usar HTML `<ol>`/`<ul>` anidados, fichero de mensaje y `publish.py --html --dry-run`; respetar autorización/confirmación, destino `48:notes` y cerrar con `<p>🤖 <i>Mensaje generado con IA</i></p>`.
- Para Teams, escribir el mensaje como HTML con `<ol>` y `<ul>` anidados: el conversor Markdown de `publish.py` aplana las listas anidadas. Escribirlo en un fichero, respetar la política vigente de autorización y confirmación y el destino inicial `48:notes`, terminar con `<p>🤖 <i>Mensaje generado con IA</i></p>` y validar la salida con `publish.py chat --chat 48:notes --message-file <fichero> --html --dry-run`.

En la daily combinada, `48:notes` es solo el destino piloto. La generación del borrador y el `--dry-run` no autorizan un envío; exigir petición explícita de publicación para esa ejecución.

Todas las horas se presentan en `Europe/Madrid`. No modificar Jira ni GitHub como parte de este informe; publicar en Teams solo con la autorización y confirmación que correspondan.
