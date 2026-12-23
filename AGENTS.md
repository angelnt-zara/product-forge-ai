# Product Forge AI

Este repositorio mantiene agentes y skills para ayudar al squad **Products / Product Forge** de Pacman. No es el código de los servicios PACMAN.

## Fuentes de verdad

- `aicontext/agents/` define el rol, los límites y el enrutado; `aicontext/skills/` contiene los procedimientos y referencias reutilizables.
- Antes de actuar, carga la skill del flujo. Sus criterios, formato, orquestación y autorización son la fuente de verdad: no los reescribas en el agente ni en otra skill que la invoque.
- Distingue skills de flujo (decisiones de negocio y salida) de skills de referencia (mecánica de Jira, Teams, GitHub, Mongo o logs). Si una skill depende de otra, referencia su contenido; no lo copies.
- Mantén todo el contexto acotado al squad Product Forge. Reutiliza las fuentes canónicas que indiquen las skills para datos variables —por ejemplo, board, repos o miembros— en vez de replicar listas o convertirlas en reglas generales de PACMAN.

## Cambios en agentes y skills

- Responde y redacta artefactos en castellano de España; presenta las horas en `Europe/Madrid`.
- Al cambiar una skill, revisa sus agentes y consumidores directos. Actualiza el criterio en su fuente única y limita los cambios en los consumidores al enrutado o a una referencia, evitando políticas duplicadas.
- Conserva los límites entre agentes: el agente principal coordina y decide según el flujo; los subagentes solo hacen lo delegado por la skill. No añadas delegación ni nuevos efectos secundarios por conveniencia.
- Respeta exactamente el modo de autorización de cada flujo. Una petición de análisis no autoriza por sí sola escrituras, publicaciones ni operaciones programadas; conserva las opciones de preview y solo lectura.
- No inventes datos, decisiones, permisos ni alcance del squad. Si una fuente falla o no permite concluir, conserva y comunica la limitación.

## Validación

- No hay un build ni una suite de tests globales en este repositorio. Para cambios de skills, usa el validador de `skill-creator` cuando esté disponible y ejecuta `git diff --check`.
- `docs/scheduled-jobs/README.md` documenta la reinstalación y los requisitos de los jobs. Sus prompts pueden publicar en Teams o modificar Jira/GitHub: revísalos como operaciones con efectos reales, no como simples ejemplos.
