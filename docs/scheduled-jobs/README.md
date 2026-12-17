# Jobs programados de Product Forge

Documentación para reinstalar en otro equipo los jobs programados que ejecuta el agente `product-forge-pana`.

Los jobs los gestiona el plugin de scheduler de OpenCode (launchd en Mac, systemd en Linux, cron como alternativa). Todos son **no interactivos**: llevan `autoApprove` y sus prompts incluyen autorizaciones recurrentes del usuario para publicar en Teams/GitHub y editar Jira.

> ⚠️ **Estos jobs publican y modifican cosas de verdad** (reviews en GitHub, mensajes en Teams, descripciones y estados en Jira). Quien los reinstale debe ser consciente de que las autorizaciones de los prompts pasan a ser suyas. Revisa los prompts antes de activarlos.

## Contenido

| Fichero | Para qué sirve |
|---------|----------------|
| `jobs.json` | Parámetros de cada job (cron, agente, modelo, timeout, flags) |
| `jobs/<slug>/prompt.md` | Prompt íntegro de cada job, listo para copiar |

## Jobs

| # | Job | Cron | Qué hace |
|---|-----|------|----------|
| 1 | `temas-pendientes-product-forge` | `30 7 * * *` (diario 07:30) | Genera el informe de temas pendientes (flujo `product-forge-incidencias`) y lo publica en el chat de notas `48:notes`. |
| 2 | `res-menes-de-refinamientos-product-forge` | `*/15 * * * *` | Entre 10:00 y 13:45 (Europe/Madrid) busca la transcripción de los refis `Refi - Product & SF` y `Refi - Product Experience`, actualiza los Jira y publica el resumen en el hilo (flujo `product-forge-refinement`). Fuera de ventana termina como `skipped`. |
| 3 | `revisi-n-autom-tica-pr-internas-product-forge` | `*/10 8-18 * * 1-5` | Descubre en Teams las PR internas, las revisa (modo B de `product-forge-revision-prs`), publica la review en GitHub, responde en el hilo de Teams y avisa en `48:notes`. Solo actúa hasta las 18:00. |

### Notas

- **Estado en el equipo origen:** en el equipo original existía además un job `product-forge-refinement-auto` con un prompt casi idéntico al del job 2. Era un duplicado (sin modelo ni `--standalone`) y fallaba con `exit code 2`; ya se ha eliminado. **No se debe instalar**: compartiría estado con el job 2 en `outputs/refinamientos/` y duplicaría efectos sobre Jira/Teams.
- **Ventanas horarias:** el cron del job 2 se dispara las 24 h y es el prompt el que descarta las ejecuciones fuera de ventana. El del job 3 se limita a 08–18 h y L-V por cron; las ejecuciones de 18:10–18:50 también se descartan en el prompt.
- **Fecha del job 1:** el alcance temporal está fijado en el prompt («desde el 18/10/2026 inclusive»). Ajústalo en `jobs/temas-pendientes-product-forge/prompt.md` según el periodo que quieras cubrir.
- **Modelo:** los jobs 1 y 2 usan `github-copilot/gpt-6-luna`. Si en el nuevo equipo no está disponible, cámbialo o elimina `model` para usar el predeterminado.
- **Destino `48:notes`:** es el chat de notas personales del propio usuario de Teams, por lo que cada persona publica en el suyo.

## Requisitos previos en el equipo nuevo

1. **OpenCode** instalado, con el plugin de scheduler (el que aporta las herramientas `schedule_job`, `list_jobs`, etc.). La versión del equipo origen era `ivm-opencode 2.1.2` (asdf).
2. **Workspace de AI Context `products`** (`app-pacman/runtimes/products`), instalado con `aicontext install --no-check-update`. Ahí es donde se ejecutan los jobs (`workdir`) y de donde salen las skills y los agentes (`product-forge-pana`, `product-forge-*`). Las definiciones fuente de estos agentes y skills están en este repo, en [`aicontext/`](../../aicontext).
3. **Autenticación** (los jobs no pueden hacer login interactivo):
   - `az login` y sesión válida del CLI `teams` (lectura/publicación en Teams; ver skills `product-forge-teams` y `teams-setup`).
   - `gh auth login` con acceso a la organización `inditex`.
   - Acceso a Jira (MCP de Jira con PAT, o CLI), con `$itxUser` / `$itxPass` si se usa el CLI.
4. **Repos locales y herramientas** que usan los scripts: `python3`, `git`, `gh`. El job 3 hace `git fetch`/`checkout` de las PR en los repos `mic-productstorefront`, `app-ecommhub`, `app-pacman` y `mic-pacmanproducts` dentro de `repos/`.
5. **Zona horaria del sistema `Europe/Madrid`.** El cron se evalúa en la zona del sistema y el job 3 lo asume expresamente.
6. **El equipo debe estar encendido y con sesión activa** a las horas de ejecución (launchd/cron no ejecutan en un equipo apagado).

## Reinstalación

### Opción A: pedírselo al agente (recomendada)

Desde el workspace `runtimes/products` del equipo nuevo, abre OpenCode con el agente `product-forge-pana` y pide:

```text
Lee docs/scheduled-jobs/jobs.json y los prompts de docs/scheduled-jobs/jobs/*/prompt.md
del repo product-forge-ai, y crea los 3 jobs con schedule_job usando exactamente esos
parámetros y el contenido íntegro de cada prompt. Usa como workdir el directorio actual.
Antes de crear nada, comprueba con list_jobs que no existan ya y no dupliques.
```

### Opción B: manual con `schedule_job`

Para cada entrada de `jobs.json`, llama a `schedule_job` con:

- `name`, `schedule`, `agent`, `model` (si lo hay), `title`, `runFormat`, `autoApprove`, `standalone` y `timeoutSeconds` tal cual figuran en el JSON.
- `prompt`: contenido completo del `promptFile` (incluida la primera línea `@scheduled-job-best-practices`).
- `workdir`: ruta absoluta del runtime `products` en ese equipo, p. ej. `<ruta>/app-pacman/runtimes/products`.

## Verificación tras instalar

1. `list_jobs` debe mostrar los 3 jobs con las frecuencias de la tabla.
2. Prueba el job 1 con `run_job` sin esperar al cron. Es el más inocuo, ya que solo publica en tu propio `48:notes`.
3. Revisa `job_logs` y confirma que no hay errores de autenticación (Teams, GitHub, Jira).
4. Los jobs 2 y 3 comprueban su ventana horaria al inicio, así que fuera de ella devolverán `skipped`. Eso es normal.

## Artefactos de ejecución

Se escriben bajo el `workdir` (no se versionan, y no deben contener credenciales):

- `outputs/refinamientos/`: estado por `eventId`/`transcriptId` y registro por sesión (idempotencia del job 2).
- `outputs/revisiones-pr/`: `state.json`, lock anti-solapamiento, borradores e informes (job 3).

## Memoria compartida de hilos omitidos

La fuente de verdad es el bloque JSON del cuerpo de la issue privada [inditex/mic-pacmanproducts#51080](https://github.com/inditex/mic-pacmanproducts/issues/51080). Al añadir un hilo se registra su última publicación; se omite solo hasta que aparezca una respuesta o publicación posterior. Ediciones y reacciones no reactivan el hilo. El job lee la issue, pero nunca la modifica.

Ejecuta `add` desde el runtime `runtimes/products` para que el script encuentre el cliente compartido de Teams. Sustituye `<ruta-a-product-forge-ai>` por el checkout de este repositorio:

```bash
python3 <ruta-a-product-forge-ai>/aicontext/skills/product-forge-incidencias/scripts/hilos_omitidos.py add "<url-de-Teams>" --reason "resuelto fuera del hilo"
python3 <ruta-a-product-forge-ai>/aicontext/skills/product-forge-incidencias/scripts/hilos_omitidos.py list
python3 <ruta-a-product-forge-ai>/aicontext/skills/product-forge-incidencias/scripts/hilos_omitidos.py remove "<url-de-Teams>"
```

El comando `add` necesita acceso de lectura a Teams; todos los comandos necesitan `gh` autenticado con acceso al repositorio privado. Si no puede consultar el hilo completo, `add` aborta sin editar la issue. `gh issue edit` puede actualizar su cuerpo aunque esté cerrada, sin añadir comentarios ni cambiar su estado.

**Límite de integración actual:** el manifest de `app-pacman` resuelve la skill desde `github:inditex/cac-pacmanaicontext@main`, no directamente desde este repositorio. Por tanto, este cambio local en `product-forge-ai` aún no afecta al job instalado. Antes de activar la memoria en producción hay que sincronizar estos cambios con el paquete que consume el runtime o cambiar de forma deliberada esa integración. No basta con ejecutar `aicontext install` mientras el manifest siga apuntando al paquete anterior.

En un equipo nuevo este estado empieza vacío. Es importante saber que:

- El job 3 no depende solo del estado local: antes de publicar comprueba en GitHub/Teams si el agente ya ha revisado esa PR (para ese `headRefOid`), así que un equipo nuevo con el estado vacío no repite reviews. Solo podría duplicarse si dos equipos empezaran la revisión de la misma PR exactamente a la vez.
- Aun así, no mantengas los jobs activos en dos equipos a la vez: **elimina los del equipo anterior** al migrar (`delete_job`).

## Cambios futuros

Si se modifica un job (prompt, cron, modelo…), actualiza aquí `jobs.json` y el `prompt.md` correspondiente para que esta carpeta siga siendo la fuente de verdad.
