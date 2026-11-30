---
name: product-forge-revision-prs
description: Flujo de revisión de PR para el squad Products Forge.
---

# Product Forge: revisión de PR

> **Invocación explícita obligatoria:** esta skill solo se ejecuta cuando el usuario la pide de forma explícita. No la cargues ni ejecutes por inferencia, por coincidencia con la descripción ni desde otra skill o subagente. Si dudas de que la petición sea explícita, pregunta antes con la herramienta `question`.

Flujo con dos modos que ejecuta el agente principal `product-forge-pana`. Son independientes y se pueden encadenar:

1. **Descubrir** los hilos de Teams que piden al squad la revisión de una PR (modo A).
2. **Revisar** una PR concreta: alcance del Jira, consistencia entre las tres APIs del servicio (Adapter Zara, Adapter Cadenas y StoreFront), alineamiento entre las operaciones de StoreFront que sirven el mismo DTO, rendimiento y regresión, además del cumplimiento de `AGENTS.md` y `copilot-instructions` del repo (modo B).

Es de **solo lectura**. No aprueba, no pide cambios ni comenta en GitHub, Jira o Teams salvo petición expresa y con confirmación (ver «Publicación»).

Skills de apoyo: `/product-forge-teams` (lectura de canales), `/product-forge-github` (`gh`, miembros del squad) y `/product-forge-jira` (MCP de Jira). No dupliques su contenido aquí.

## Disparadores típicos

- Modo A: "qué PR nos piden revisar", "hilos de revisión de PR", "PR pendientes de revisar", "revisiones pendientes en los canales".
- Modo B: "revisa esta PR", "revisa <URL de PR>", "análisis crítico de la PR", "¿cumple la PR el Jira?".
- Encadenado: "busca las PR que nos piden revisar y revísalas".

## Modo A: descubrir hilos que piden revisión

Un único comando, sin subagentes ni extractores a mano. Lee SOLO tres canales (SQUAD Product Forge, PRs y PACMAN Contributors) y aplica las reglas acordadas con el usuario:

```bash
python3 .opencode/skills/product-forge-revision-prs/scripts/hilos_pr.py <desde_iso> [--salida DIR] [--json]
```

Ejecútalo desde la raíz del workspace (como el resto de scripts de Teams) y con `az login` y `gh auth` activos. Si el usuario no da rango, usa **45 días** hacia atrás y dilo. Tarda ~20 s.

Un hilo entra en la lista si cumple las cinco condiciones:

1. **Mención:** menciona a ProductForge, SQUAD Product Forge o PACMAN Contributors, en el raíz o en un mensaje del propio autor del hilo. «PACMAN Contributors» cuenta aunque no pida la revisión de forma explícita.
2. **PR abierta:** enlaza al menos una PR de GitHub en estado `OPEN`.
3. **Autor externo:** el autor del hilo no es del squad. La lista sale de `team.adoc` (sección ProductForge) más Elias Ferreiro Borreiros; nunca de la etiqueta de Teams.
4. **PR aprobada:** si **todas** las PR abiertas del hilo están `APPROVED`, solo se incluye si **nadie del squad ha respondido** en el hilo (se evalúa sobre el hilo completo, no por PR). Los hilos descartados por esta regla salen aparte.
5. **Repo propio:** solo se consideran las PR de repos de los que el squad es responsable: `mic-productstorefront`, `app-ecommhub`, `app-pacman` y `mic-pacmanproducts` (constante `REPOS_PROPIOS` del script). Las PR de otros repos (p. ej. `mic-gridstorefront`) no son responsabilidad del squad y se ignoran; no las revises ni las ofrezcas. Para listarlas igualmente, usa `--todos-los-repos`.

Quedan fuera los hilos que piden revisión sin mencionar al squad (p. ej. un «CC: Grids»). Si el usuario los quiere ver, indícalo como «casi cumplen» con su motivo, sin incluirlos en la lista principal.

Presenta cada hilo con el canal, autor, fecha (Europe/Madrid), nº de respuestas, enlace al hilo y las PR abiertas con su `reviewDecision`. Los enlaces van como URL completa en su propia línea. Muestra las `limitaciones` que devuelva el script (canales o PR no leídos): un fallo de lectura nunca equivale a «sin hilos».

## Modo B: revisar una PR

### 1. Reunir el contexto

```bash
python3 .opencode/skills/product-forge-revision-prs/scripts/contexto_pr.py <url_pr> <dir_salida> [--sin-clon]
```

Deja `pr.json`, `pr.diff`, `instrucciones/` (`AGENTS.md`, `CLAUDE.md`, `.github/copilot-instructions.md`, `.github/instructions/*` y los `.md` que enlazan, como `CODING-CONVENTIONS.md` o `CONTRIBUTING.md`), un clon disperso del repo en `repo/` y un `resumen.txt` con las claves de Jira detectadas y lo que falta.

- El clon (~1 min) es necesario para rastrear usos entre módulos; `gh search code` no basta para el punto de consistencia. Usa `--sin-clon` solo para PR triviales.
- Si la PR ya está mergeada, el clon ya contiene el cambio: usa el diff para el estado previo.
- Si no existe `AGENTS.md` ni `copilot-instructions.md`, dilo en el informe y revisa solo con las convenciones que encuentres en `CODING-CONVENTIONS.md` o `CONTRIBUTING.md`.
- Si el `.md` de una instrucción enlaza a una decisión (`docs/decisions/`, `docs/GH-*.md`) relevante para el cambio, léela.

### 2. Leer el Jira

Con el MCP de Jira (skill `/product-forge-jira`): `jira_get_issue` **y** `jira_get_issue_comments` de la clave del título o de la rama. Sin clave, o con la clave sin acceso, dilo como limitación y revisa el alcance solo contra la descripción de la PR. No inventes criterios de aceptación.

### 3. Revisar

Aplica los criterios de [criterios.md](criterios.md): alcance funcional, consistencia entre las tres APIs (Adapter Zara, Adapter Cadenas y StoreFront) y entre todas las operaciones de StoreFront que sirven el mismo DTO (p. ej. `getProductById` y `getProductsByReference`), rendimiento (llamadas externas en bucles, incremento de llamadas sin caché y nuevas integraciones), regresión y cumplimiento de las instrucciones del repo. Reglas generales:

- Basa cada hallazgo en el diff, el código del clon, los contratos, las pruebas o la configuración. Cita fichero o clase.
- Si no se puede confirmar la intención del autor, formula **pregunta o riesgo potencial**, no defecto demostrado. Es lo que piden las `copilot-instructions` del repo.
- Prioriza los incumplimientos de arquitectura y de `AGENTS.md`. Los de estilo, solo si tienen impacto.
- Si una PR ya mergeada incumple o una conclusión depende de algo que no has podido leer (valores de ConfigNow, Jira sin acceso, CI), dilo expresamente.
- Distingue lo que has verificado leyendo código de lo que supones. No ejecutes build ni tests salvo petición expresa; si no lo haces, indícalo.

### 4. Informe

Formato fijo, en castellano:

1. **Resumen:** PR, autor, estado, Jira, qué aporta y veredicto (aprobable / aprobable con comentarios / cambios necesarios).
2. **Alcance funcional:** claridad del Jira y tabla criterio de aceptación → resultado con su evidencia.
3. **Consistencia entre las 3 APIs y dentro de StoreFront:** tabla Adapter Zara (REST Zara) / Adapter Cadenas (REST Brands) / StoreFront con casos de uso afectados y conclusión; segunda tabla con todas las operaciones de StoreFront que sirven el mismo DTO (p. ej. `getProductById` y `getProductsByReference`), su camino de mapeo y si reciben el cambio; estado de la configuración.
4. **Rendimiento:** llamadas a servicios externos en bucles, incremento del número de llamadas (especialmente sin caché) y nuevas integraciones, con el peor caso estimado.
5. **Regresión:** tests que faltan o conviene confirmar, ordenados por prioridad.
6. **Cumplimiento de AGENTS.md y copilot-instructions:** lo que cumple y lo que no.
7. **Riesgos y preguntas al autor**, con severidad 🔴 bloqueante, 🟡 a resolver, 🟢 menor.
8. **Limitaciones** de la revisión.

Los enlaces van como URL completa visible. Conviértelas fechas y horas a `Europe/Madrid`.

## Publicación

Por defecto el informe solo se muestra al usuario. Si pide publicar un comentario en la PR, un comentario en Jira o una respuesta en el hilo de Teams: redacta el texto, muestra el borrador exacto y el destino, y pide confirmación con `question` justo antes de enviar (regla de `external-comment-confirmation`). Cada destino y cada versión requieren su propia confirmación. En Teams, sigue las reglas de `/product-forge-teams` (aviso de IA en cursiva al principio y `publish.py`). En GitHub y Jira, el comentario debe indicar que lo ha generado un agente.

No apruebes, rechaces ni solicites cambios en la PR mediante la API de reviews: solo comentarios, y solo con confirmación.

## Orquestación

No se usan subagentes: el modo A es un script y el modo B necesita juicio sobre el código y el Jira, que es tarea del agente principal. Si el usuario pide revisar varias PR, hazlo en serie: cada una requiere su propio clon y su propia lectura, y mezclar contextos degrada la revisión. Lanza en paralelo, en el mismo bloque de llamadas, solo el `contexto_pr.py` de cada PR y la lectura de Jira.
