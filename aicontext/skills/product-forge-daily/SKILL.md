---
name: product-forge-daily
description: "Prepara un resumen muy breve de las tareas del sprint de Product Forge, sus PRs, hilos de Teams y lo que falta para completarlas. Úsala para revisar el sprint o preparar/publicar el repaso de la daily."
---

# Product Forge: daily

## Algoritmo

1. **Resolver el sprint** del board Product Forge `81970`: usar el activo; si no hay uno iniciado, el futuro que debería iniciarse durante la semana actual. Si no se puede elegir uno inequívocamente por fechas/nombre, aclararlo.
2. **Obtener las tareas padre** del sprint, paginando Jira. Excluir subtareas (campo `parent` informado o tipo Sub-tarea) y terminales (`Cerrada`/`Closed`, `Accepted`, `Discarded`, `Deployed`). Para las demás, recoger clave, título, estado y prioridad.
3. **Buscar PRs de cada Jira** en GitHub. Confirmar la asociación mediante clave/título/cuerpo o enlace; descartar coincidencias incidentales. Registrar estado actual y revisar comentarios/threads para resumir solo qué falta: cambios, revisión/aprobación, CI, pruebas, despliegue o dependencia externa.
4. **Buscar los hilos de Teams en una sola consulta** del último mes en «SQUAD Product Forge 🛠️», filtrar localmente con el script incluido y enlazar los hilos coincidentes. Para cada hilo encontrado, leer sus respuestas antes de resumirlo.
5. **Mantener el orden del sprint** tal como lo devuelve Jira (rank/posición en el sprint); no reordenar las tareas por prioridad.
6. **Redactar en español de España, muy resumido**, centrado en el pendiente concreto de cada tarea. No inventar bloqueos ni declarar completado algo solo porque una PR se fusionó.

## Búsqueda de hilos

- Canal: team `1301738f-827e-48ec-8770-3f0922c1c295`, channel `19:c2d93e0c05834c5f885f7ebbb2a82da8@thread.tacv2`.
- Usar `scripts/filter_sprint_threads.py` para hacer **una consulta paginada** del canal (último mes; hasta 8 páginas) y cruzar sus mensajes raíz con las claves Jira y las URLs de PR confirmadas. Pasar una opción `--issue-key` por Jira padre y una `--pr JIRA=URL` por cada PR confirmada. El filtro sigue esta precedencia: (1) clave en el asunto, (2) clave en el cuerpo de apertura, (3) URL de una PR asociada.
- No limitarse a hilos abiertos hoy ni a la fecha de inicio del sprint: un hilo antiguo puede seguir activo. Buscar solo mensajes raíz no eliminados. No inferir relación por similitud temática.
- Leer en paralelo las respuestas de los hilos coincidentes. Si el script informa cobertura incompleta, indícalo; no presentes «sin hilo» como certeza. Si no hay coincidencia dentro del mes, escribir «Sin hilo en el último mes».
- No usar `--since` con `channel messages`; filtrar fechas localmente. Empezar con dos páginas y ampliar a cuatro y ocho según haga falta; ignorar fechas anómalas aisladas y comprobar la cobertura con raíces consecutivas anteriores al inicio del periodo. Si ocho páginas no cubren el periodo, informar la limitación.
- El roster no es un filtro de asociación: puede publicar o responder cualquier miembro del canal. Si se afirma quién pertenece al squad, cotejarlo con `team.adoc`.

## Salida

Usar una tabla breve en el orden del sprint: **Tarea (Jira) | Prioridad Jira | Estado Jira | PRs y estado | Hilo Teams | Pendiente para completar**. Mostrar la prioridad aunque no determine el orden. Incluir todas las tareas padre abiertas, enlaces Jira/GitHub/Teams y solo el siguiente paso relevante.

Para Teams, convertir la tabla en lista numerada porque `publish.py` no soporta tablas. Cargar `product-forge-jira`, `product-forge-github` y `product-forge-teams` según corresponda. Aplicar siempre la política vigente de autorización antes de publicar; el destino inicial es `48:notes`. Añadir `🤖 *Mensaje generado con IA*` como última línea y validar con `publish.py --dry-run`.

Todas las horas se presentan en `Europe/Madrid`. No modificar Jira, GitHub ni Teams como parte de este informe.
