---
name: product-forge-github
description: Cómo consultar GitHub (repos de inditex) con el CLI `gh` para el squad Product Forge (Pacman Products). Incluye la consulta del estado y las aprobaciones de las PR enlazadas en hilos y la lectura de la lista de miembros del squad desde `team.adoc`. Úsala en cualquier flujo que necesite el estado de una PR o los miembros del squad.
---

# Product Forge: interacción con GitHub

Referencia técnica reutilizable para consultar GitHub en solo lectura. No contiene criterios de negocio (cuándo una PR cuenta como «cerrada» o «resuelta»): eso es de cada flujo que la use.

## Estado de las PR enlazadas

Para seguimiento de estado, empieza por los campos mínimos de cada enlace `https://github.com/inditex/<repo>/pull/<n>`:

```bash
gh pr view <n> -R inditex/<repo> --json state,mergedAt,closedAt,title,url
```

- Normaliza y deduplica las PR por `owner/repo/number` antes de consultarlas; una PR ligada a varios Jira se lee una sola vez. Consulta las PR únicas en paralelo.
- Usa `state` (`OPEN`, `MERGED`, `CLOSED`), `mergedAt`/`closedAt` y `title` para el seguimiento. Añade `reviewDecision`/`reviews` solo si el flujo invocado requiere explícitamente conocer el estado de aprobación; el informe del sprint no es una revisión técnica.
- Para estado de CI, consulta los checks una vez por PR abierta. Lee comentarios solo cuando sean necesarios para aclarar la próxima acción; no recuperes diffs ni comentarios de revisión para el seguimiento normal.
- Si una PR no es accesible (repo sin permisos, error de `gh`), indícalo como limitación; no supongas su estado.

## Lectura de la lista de miembros del squad

Si no se te pasa ya resuelta:

```bash
gh api repos/inditex/doc-pacman/contents/docs/src/modules/equipo/pages/team.adoc -H "Accept: application/vnd.github.raw"
```

Usa la sección «ProductForge». No uses la etiqueta de Teams.
