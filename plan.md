# Tech Plan: Guion conjunto de daily de Product Forge

**Date**: 2026-12-21

**Requirement Source**: https://github.com/angelnt-zara/product-forge-ai/issues/1, refinado por la conversación con el usuario.

**Source type**: GitHub issue
**Repositories**: `product-forge-ai` (repo de trabajo y fuente de las skills y del agente Scrum Master); `app-pacman` solo como workspace consumidor/runtime.

## Technical Summary

Actualizar el flujo existente de incidencias en `product-forge-ai` y la orquestación del agente Product Forge Scrum Master para generar un único guion manual de daily: incidencias priorizadas primero y el estado del sprint después. Reutilizar los recolectores y criterios actuales, ampliando la evidencia de Jira/Teams para detectar recurrencias del mes natural, y adaptar el formato del sprint para integrarlo sin duplicar su procedimiento.

La fase inicial será manual, con destino de pruebas `48:notes`; no se configurará cron ni publicación desatendida. No se editarán las copias materializadas bajo `app-pacman/runtimes/products/.aicontext/packages/` ni los enlaces de `app-pacman/runtimes/products/.opencode/`.

## Technical Commitments

| Commitment | Binding outcome | Source | Affected work |
|------------|-----------------|--------|---------------|
| Fuente editable | Modificar `aicontext/skills/` y `aicontext/agents/` en el checkout local de `product-forge-ai`; no editar el runtime instalado. El workspace consumidor identifica el paquete en `app-pacman/.aicontext/workspaces/products/manifest.yaml`. | Decisión del usuario; `app-pacman/.aicontext/workspaces/products/manifest.yaml` | Tasks 1–4 |
| Orquestación | El agente `product-forge-scrum-master` enruta la petición a `product-forge-daily-report`; la skill orquesta los flujos de incidencias y sprint sin duplicar extracciones ni delegar la clasificación. | `product-forge-ai`: `agents/product-forge-scrum-master.md`, `skills/product-forge-daily-report/SKILL.md` | Tasks 1, 3, 4 |
| Alcance temporal de recurrencia | Usar el mes natural actual en `Europe/Madrid` para buscar antecedentes, incluidos casos resueltos. Los antecedentes solo aportan evidencia de recurrencia; no se presentan como pendientes si están cerrados. Mantener el criterio existente para decidir qué elementos abiertos entran en el informe. | Decisión del usuario y ventana actual de `product-forge-incidencias` | Tasks 1–2 |
| Reglas de severidad | Mantener separada la criticidad nueva (cinco niveles) del estado de atención y de la prioridad Jira. Más de 100 productos es masivo; alcance dudoso se etiqueta como potencialmente masivo y se lleva a revisión prioritaria. Dos o más incidencias distintas por la misma causa en el mismo mes cuentan como recurrencia, aunque alguna esté resuelta. | Decisiones del usuario en esta conversación | Task 2 |
| Publicación piloto | Destino de pruebas `48:notes`. Mantener ejecución manual; validar el HTML con `publish.py --dry-run` y publicar solo cuando la petición manual autorice expresamente el envío. No reutilizar la autorización del chat de incidencias ni configurar autorización desatendida. | Decisión del usuario; reglas de publicación de `product-forge-sprint-status` | Task 4 |
| Consultas GitHub del sprint | Buscar cada Jira padre una sola vez; deduplicar las PR por `owner/repo/number`; reutilizar resultados y pedir solo el estado, checks o comentarios que falten para el siguiente paso. Devolver proyecciones compactas de esos campos, no payloads MCP completos. No cargar reviews/diffs para seguimiento. | Decisión del usuario tras revisar métricas del piloto (22/12/2026) | Task 3 |
| Medición desde el inicio de cada fase | Guardar spans con timestamps por lote MCP/script; medir lotes paralelos como un único intervalo, acumular lotes secuenciales y calcular la unión de intervalos para no contar paralelismo dos veces. Mostrar por separado pared total, tiempo instrumentado y huecos no atribuidos, sin adjudicarlos a una causa. Marcar `unavailable` si no hay medición fiable. | Decisión del usuario tras revisar métricas del piloto (22/12/2026) | Task 5 |
| Presupuesto de ejecución | Objetivo: preparar y validar la daily en 1–2 minutos. Compactar las respuestas MCP dentro de `execute` y no devolver payloads completos que no se usan. Medir tres ejecuciones antes de considerar cumplido el objetivo. | Decisión del usuario (22/12/2026) | Tasks 4–6 |
| Sin automatización programada | No crear ni modificar cron, scheduler, job ni permisos de ejecución desatendida en esta fase. | Decisión del usuario | All tasks |
| Solo lectura de fuentes | Jira, GitHub y Teams se consultan; no se actualizan tickets, PRs, asignaciones ni etiquetas. La única escritura posible en el piloto es el mensaje de Teams tras autorización manual. | Contratos de las dos skills existentes | Tasks 1, 3–4 |

---

## Implementation Plan

### Task 1: Preparar la skill de incidencias para el flujo conjunto

- **What**: Convertir el procedimiento existente de incidencias en la primera sección reutilizable del guion de daily, sin duplicar sus reglas de Teams, Jira, PRs, cierres y deduplicación.
- **Repo**: `product-forge-ai` (`github:angelnt-zara/product-forge-ai@main`)
- **Where**: `aicontext/skills/product-forge-incidencias/SKILL.md`; mantener `scripts/barrido.py`, `scripts/detalle.py`, `scripts/prs.py` y `scripts/itsmecom.py` como recolectores canónicos.
- **How**:
  - Ajustar la regla de invocación para permitir al agente Scrum Master cargar el flujo de incidencias cuando el usuario pide la daily; conservar la prohibición de ejecuciones por inferencia fuera de ese contexto.
  - Hacer que la búsqueda de Teams aporte evidencia del mes natural para recurrencia, en un solo barrido con los mismos filtros y reglas de omisión. Mantener la lectura eficiente mediante `indice.txt` y una sola llamada de detalle para todos los candidatos relevantes.
  - Ampliar la búsqueda combinada de Jira para incluir tickets cerrados creados en el mes como contexto de recurrencia, además de los abiertos que ya cubre la ventana del informe. Mantener una sola consulta paginada, los filtros de alcance Product Forge y la exclusión de tickets de otras colas.
  - Consultar comentarios históricos solo de los tickets que sean candidatos razonables a formar un grupo de causa común; no descargar históricos completos de todos los tickets por defecto.
- **Binding constraints**:
  - No abrir ni clasificar JSON brutos completos de Teams; no crear un extractor paralelo.
  - Los casos cerrados pueden elevar la recurrencia, pero no reaparecen como trabajo pendiente por ese solo hecho.
- **Depends on**: Ninguna; trabajar en este repositorio.
- **Exit Criteria**:
  - [ ] El flujo puede aportar antecedentes abiertos y resueltos del mes sin cambiar el criterio que determina qué casos siguen abiertos.
  - [ ] Las instrucciones dejan claro cómo se determina la cobertura del periodo y qué limitaciones se deben informar.

---

### Task 2: Definir la clasificación de cinco niveles y recurrencia

- **What**: Añadir una clasificación orientada a priorizar conversación, sin sustituir el estado de atención existente.
- **Repo**: `product-forge-ai`
- **Where**: `aicontext/skills/product-forge-incidencias/clasificacion.md`; el `SKILL.md` enlaza a esta fuente única.
- **How**:
  - Definir los niveles `Muy grave`, `Grave`, `Importante`, `Normal` y `Poco prioritaria`, con reglas de precedencia para entorno, afectación a venta, contenido editorial, alcance y recurrencia.
  - Aplicar las señales acordadas: web pública de Irlanda, afectación confirmada a la venta o más de 100 productos elevan a muy grave; Stage establece gravedad; PREINT aislado tiende a poco prioritario; afectación editorial significativa es grave.
  - Clasificar como `potencialmente masivo` y mantenerlo en revisión prioritaria si no se puede descartar razonablemente que supere los 100 productos. No convertir una incertidumbre en un alcance confirmado.
  - Contar como recurrencia dos o más casos distintos con la misma causa dentro del mes natural, incluidos los resueltos. Un hilo y su ITSMECOM duplicado, o nuevas respuestas del mismo caso, cuentan una sola vez. No agrupar solo por títulos parecidos: exigir evidencia de causa común.
  - Elevar un nivel por recurrencia, con tope en `Muy grave`, según la propuesta aceptada en la conversación.
- **Binding constraints**:
  - Mantener independientes severidad, estado de atención y prioridad/orden del sprint.
  - Si entorno, impacto, alcance o causa común no están acreditados, mostrar la incertidumbre y el dato que falta.
- **Depends on**: Task 1.
- **Exit Criteria**:
  - [ ] La matriz cubre combinaciones de entorno, venta, editorial, cantidad y recurrencia sin depender de la prioridad del canal.
  - [ ] Incluye casos frontera de 100/101 productos, alcance desconocido, caso repetido con uno resuelto y duplicado Teams/Jira.

---

### Task 3: Hacer componible la salida de sprint

- **What**: Mantener intacta la obtención y el contenido del estado del sprint, permitiendo insertarlo como segunda sección del informe de daily.
- **Repo**: `product-forge-ai`
- **Where**: `aicontext/skills/product-forge-sprint-status/SKILL.md`
- **How**:
  - Conservar board, selección del sprint, orden Jira, datos de PR y correlación con hilos tal como están.
  - Reducir llamadas GitHub: una búsqueda por Jira, deduplicación de PR, reutilización de resultados y lecturas mínimas, en paralelo, solo para PRs únicas.
  - Distinguir salida independiente de salida integrada: en la daily, devolver el bloque `Sprint Status` sin imponer que sea la única salida total; conservar su formato compacto y las listas HTML anidadas al publicarlo en Teams.
  - Mantener la consulta de Teams del sprint como está durante el piloto, aunque el barrido de incidencias ya haya leído ese canal. Registrar ambas etapas por separado; consolidarlas solo después de medir.
- **Binding constraints**:
  - Antes de evaluar métricas manuales, no crear ni cambiar scripts de adquisición. Después de la primera revisión, permitir cambios solo de telemetría (llamadas/páginas/reintentos); no alterar consultas, filtros, paginación ni conjuntos de datos.
  - No reordenar tareas por prioridad ni inferir bloqueos externos.
- **Depends on**: Ninguna; trabajar en este repositorio.
- **Exit Criteria**:
  - [ ] La skill se puede usar sola con su salida actual y dentro del guion combinado como sección 2.
  - [ ] El formato conserva enlaces, prioridad, asignado, pendiente concreto y grupo `Sin empezar`.
  - [ ] La búsqueda de cada Jira padre se hace una vez; las lecturas posteriores deduplican PRs por `owner/repo/number` y no recuperan reviews/diffs para seguimiento.

---

### Task 4: Orquestar la daily desde una skill dedicada

- **What**: Mover la secuencia operativa de la daily combinada a una skill de orquestación invocada por el Scrum Master. Mantener el agente como router y responsable de la respuesta, con ejecución manual y destino de pruebas.
- **Repo**: `product-forge-ai`
- **Where**: `aicontext/agents/product-forge-scrum-master.md`; nueva `aicontext/skills/product-forge-daily-report/SKILL.md`; métricas/publicación en skills de incidencias y Teams.
- **How**:
  - Enrutamiento inequívoco para peticiones explícitas de daily; consultas aisladas de sprint o incidencias conservan sus flujos propios durante el piloto.
  - La skill dedicada referencia las skills fuente y especifica orden, spans por etapa, compactación de resultados, foco de cinco niveles, salida HTML y autorización manual. No vuelve a definir extracción ni clasificación.
  - Mantener el chat de Incidencias como fuente de cierres; `48:notes` es destino de borrador, no sustituye esa fuente.
  - Declarar límites de cobertura y clasificación; ante fallo de una fuente crítica, dejar borrador sin publicar.
- **Binding constraints**:
  - No crear cron ni autorización persistente desatendida en esta fase.
  - No heredar la autorización recurrente del informe anterior, cuyo destino es otro chat.
  - Los mensajes enviados a Teams no se pueden editar ni borrar; conservar preview si se solicita.
- **Depends on**: Tasks 1–3.
- **Exit Criteria**:
  - [ ] Una petición manual de daily carga una skill de orquestación dedicada y produce un único guion con incidencias y sprint, redactado en castellano y fechas `Europe/Madrid`.
  - [ ] No se envía nada con una mera petición de generar/preview; el envío requiere autorización manual y su destino es `48:notes`.
  - [ ] No hay instrucciones ni artefactos de scheduler/cron añadidos.

---

### Task 5: Medir las etapas de cada ejecución manual

- **What**: Recoger métricas comparables por etapa para decidir después si conviene automatizar la adquisición, delegar trabajo independiente o mantenerlo en el Scrum Master.
- **Repo**: `product-forge-ai` para las instrucciones; el registro de ejecuciones vive en el workspace consumidor, fuera del repositorio de skills.
- **Where**: `aicontext/agents/product-forge-scrum-master.md`; instrucciones de medición en `aicontext/skills/product-forge-incidencias/SKILL.md`; telemetría del barrido en `aicontext/skills/product-forge-incidencias/scripts/{barrido.py,extract_channel.py}`; helper y tests en `aicontext/skills/product-forge-incidencias/scripts/{daily_metrics.py,test_daily_metrics.py,test_humo.py}`; JSONL en `app-pacman/runtimes/products/.aicontext/deliverables/product-forge-daily-metrics.jsonl`.
- **How**:
  - Registrar por ejecución las doce etapas ya definidas y un span por lote MCP o script local, con tipo de operación, timestamps ISO-8601 y duración; no guardar argumentos ni resultados del lote.
  - Medir cada lote paralelo con un único intervalo de pared y acumular solo lotes secuenciales por etapa. Derivar la unión de spans para obtener tiempo instrumentado sin doble contar concurrencia y registrar los huecos de pared no cubiertos como `unattributed`, con inicio/fin y etapas vecinas, sin inferir su causa.
  - Inicializar el registro junto con la plantilla; no envolver deliberación del agente en un span. Mantener `duration_quality=unavailable` en clasificación/redacción cuando no haya una operación instrumental que medir, aunque el tiempo total de pared siga mostrando esa fase dentro de la ejecución.
  - Añadir al barrido canónico contadores de GET de Graph, páginas correctas y reintentos, sin cambiar número de páginas, criterio de parada ni filtros. Contar aparte la única lectura auxiliar de la issue de omisiones.
  - Por etapa guardar duración observada o `unavailable`, spans medidos, número de llamadas/páginas, elementos candidatos/procesados, reintentos, errores/limitaciones e incertidumbres o correcciones detectadas en la revisión manual.
  - Reducir el coste de contexto devolviendo desde `execute` solo proyecciones de los campos requeridos; no imprimir respuestas MCP completas si el flujo utiliza solo un subconjunto.
  - Implementar el helper como escritor/validador local del esquema y append JSONL; no le dará acceso a Teams, Jira o GitHub ni automatizará la obtención de datos.
  - Guardar un objeto JSON por ejecución en JSONL, con un resumen total y los pasos individuales. Mostrar también al final de la ejecución un resumen breve de métricas para que el usuario pueda revisar el piloto.
  - Registrar solo agregados y metadatos: no guardar títulos, cuerpos, nombres, claves Jira, URLs, contenido de mensajes ni el informe completo. No inventar tiempos: si no se midieron, marcar el dato como no disponible o estimado.
- **Binding constraints**:
  - El log está en `deliverables/`, fuera del repositorio de skills, y no se incorpora a commits.
  - La instrumentación no debe añadir consultas a Teams, Jira o GitHub ni cambiar el alcance de lectura.
  - No configurar cron ni ejecución desatendida.
- **Depends on**: Task 4.
- **Exit Criteria**:
  - [ ] Cada ejecución manual produce un registro v2 estructurado, sin datos de contenido ni identificadores de tickets/personas.
  - [ ] Los pasos sin medición fiable quedan explícitamente como no medidos, no como duraciones inventadas; el informe distingue pared total, unión instrumentada y huecos no atribuidos.
  - [ ] Cada lote MCP/local queda en un span observado; los lotes paralelos usan tiempo de pared y se calcula su unión sin doble conteo.
  - [ ] El barrido informa llamadas de Graph, páginas correctas y reintentos; la suite humo confirma que el conteo no altera la consulta ni el resultado.
  - [ ] El resumen permite comparar duración, llamadas, volumen, reintentos, errores, cobertura temporal e incertidumbres entre etapas.
  - [ ] Optimizar hasta el objetivo de 1–2 minutos y evaluar el resultado con tres ejecuciones medidas; no declarar el objetivo cumplido con una sola ejecución.
  - [ ] El helper rechaza campos de contenido no permitidos y añade registros sin sobrescribir ejecuciones anteriores.

---

### Task 6: Validar y operar el piloto manual

- **What**: Verificar los cambios con regresiones locales y ejecuciones manuales antes de retirar el informe largo de incidencias.
- **Repo**: `product-forge-ai`
- **Where**: tests existentes de ambas skills, escenarios de validación de clasificación/salida y registro de métricas del workspace.
- **How**:
  - Mantener las comprobaciones actuales de extracción de incidencias y filtrado de hilos de sprint.
  - Probar al menos: nivel muy grave por venta; Stage; PREINT; editorial; 100 frente a 101 productos; alcance potencialmente masivo; repetición dentro del mismo mes con caso previo resuelto; no recurrencia cuando solo hay duplicado/actualizaciones; fallback cuando no hay casos muy graves/graves.
  - Ejecutar una daily manual de prueba, revisar el borrador y la validación `--dry-run`; solo enviar a `48:notes` si se autoriza expresamente en esa ejecución.
  - Tras acumular evidencia de ejecuciones manuales, comparar etapas por duración, llamadas/páginas, errores, volumen y correcciones. Proponer scripting cuando el paso sea repetitivo/determinista; valorar subagentes cuando haya tareas independientes con entradas/salidas claras; mantener en el Scrum Master las decisiones transversales o ambiguas.
  - Mantener el informe completo anterior disponible durante el piloto; una vez que el usuario valide el resultado manual, hacer que el informe conjunto sea el sustituto por defecto. No automatizar esa transición mediante cron.
- **Depends on**: Tasks 4–5.
- **Exit Criteria**:
  - [ ] `python3 scripts/test_humo.py` pasa para la skill de incidencias.
  - [ ] `python3 -m unittest discover -s tests -v` pasa para `product-forge-sprint-status`.
  - [ ] Las skills pasan la validación de frontmatter y sus referencias relativas resuelven desde el paquete fuente.
  - [ ] La ejecución manual demuestra los escenarios de severidad, recurrencia, fallback y publicación controlada sin escribir en Jira/GitHub.
  - [ ] Las métricas se pueden leer y comparar entre ejecuciones sin exponer contenido de incidencias.

---

## Test Strategy

| Important scenario or boundary | Lowest effective test level | Needed data / environment | Expected proof |
|-------------------------------|-----------------------------|---------------------------|----------------|
| Regresión de scripts existentes de incidencias | Unitario/humo | Fixtures locales, sin Teams ni Jira | `scripts/test_humo.py` pasa; filtros, deduplicación y omisiones existentes siguen intactos. |
| Regresión de asociación Jira/PR ↔ hilos del sprint | Unitario | Fixtures locales de `filter_sprint_threads.py` | Suite `tests/` pasa y la salida conserva cobertura y precedencia existentes. |
| Matriz de severidad y recurrencia mensual | Manual con casos de prueba documentados; automatizar solo si la clasificación se convierte en código determinista | Casos sintéticos: contexto, recuento, causa, estado y fechas | Cada caso obtiene nivel esperado; antecedentes resueltos elevan recurrencia pero no aparecen como pendientes. |
| Registro por etapas | Unitario sobre `daily_metrics.py` y revisión de una ejecución manual | JSONL en `deliverables/`, sin datos de contenido | Cada ejecución queda parseable; los campos sin evidencia se marcan no medidos; el helper rechaza claves, textos, nombres y URLs y no trunca registros previos. |
| Integración de los dos bloques en el agente Scrum Master | Exploratorio manual | MCP Jira/GitHub/Teams autenticados y sprint activo; informe inspeccionado antes de publicar | Un informe único y coherente; llamadas separadas de incidencias y sprint reflejadas en métricas; limitaciones visibles. |
| Salida Teams al chat de pruebas | Dry-run y envío manual autorizado | `48:notes`; HTML del mensaje y `publish.py` | `--dry-run` valida el mensaje; solo un envío autorizado llega al chat de pruebas. |

---

## Verification Gates

### Gate: `product-forge-ai` (after Tasks 1–6)

**Technical checks:**
- [ ] `python3 scripts/test_humo.py` desde `aicontext/skills/product-forge-incidencias/` → cubre helpers existentes de barrido, detalle, PRs, ITSMECOM y omisiones; todas las comprobaciones pasan.
- [ ] `python3 scripts/test_daily_metrics.py` desde `aicontext/skills/product-forge-incidencias/` → valida el esquema del registro, el append y el rechazo de contenido.
- [ ] `python3 -m unittest discover -s tests -v` desde `aicontext/skills/product-forge-sprint-status/` → cubre el filtrado de hilos; todos los tests pasan.
- [ ] Validar frontmatter y metadatos de cada skill modificada con `quick_validate.py` de la skill instalada `skill-creator` → todas pasan.
- [ ] Revisión de referencias relativas, orden y ejemplos de salida → no hay rutas que dependan de editar el runtime generado.
- [ ] Revisar el JSONL del piloto → una fila por ejecución, campos de métricas válidos, sin contenido de incidencias ni identificadores.
- [ ] Escenario manual de Teams con `--dry-run`; el envío real solo se hace tras autorización explícita a `48:notes`.

---

## Execution Order

| Phase | Tasks | Notes |
|-------|-------|-------|
| 1 | Task 1 | Ampliar la evidencia de incidencias sin duplicar la extracción. |
| 2 | Tasks 2–3 | Definir prioridad y hacer componible la salida de sprint; estas tareas pueden avanzar en paralelo. |
| 3 | Task 4 | Integrar ambos resultados y publicación manual al chat de pruebas. |
| 4 | Task 5 | Registrar métricas desde el primer piloto manual; sin llamadas de red adicionales. |
| 5 | Task 6 | Validación y evaluación del piloto; el informe anterior se retira solo tras aceptación del usuario. |

**Critical path**: Task 1 → Task 2 → Task 4 → Task 5 → Task 6.

**Parallelizable**: Task 3 puede prepararse en paralelo con Task 2.

---

## Follow-up de rendimiento tras la primera daily medida

**Issue**: https://github.com/angelnt-zara/product-forge-ai/issues/5

**Decisión**: aplicar compactación del snapshot, síntesis en una pasada e instrumentación más útil por subfase. Se excluye expresamente cambiar la secuencia/lotes de adquisición de fuentes.

### Alcance

- Proyectar los resultados ya obtenidos de Teams, Jira y GitHub a un snapshot compacto, preservando evidencia, cobertura e incertidumbres; no cambiar filtros, consultas, paginación ni número de lecturas de fuentes.
- Determinar antes de leer detalles la unión de incidencias candidatas y raíces del sprint; usar una única invocación local de `detalle.py` para esa unión.
- Entregar el snapshot a una única pasada de clasificación y composición. Mantener la validación `publish.py --dry-run` y la política de publicación manual.
- Automatizar el ensamblado/validación del registro v4 a partir de spans ya medidos, sin guardar contenido, nombres, claves Jira, URLs ni comandos.
- Registrar subfases de orquestación como tiempo de pared, dejando claro que no representan cómputo puro ni atribuyen la demora a una operación concreta. Mantener `unavailable` cuando no exista una medición fiable.

### Fuera de alcance

- No reagrupar ni reordenar las llamadas a las fuentes (propuesta 1 descartada por el usuario).
- No automatizar la clasificación semántica, cambiar reglas de negocio, crear jobs/cron, publicar sin autorización ni escribir en Jira o GitHub.

### Criterios de aceptación

- La salida compacta contiene solo los campos requeridos para clasificar y redactar, limita el volumen de hilos largos y hace visible cualquier truncamiento relevante.
- La unión de candidatos incluye las incidencias y raíces del sprint antes de invocar `detalle.py`; no se necesita una segunda invocación para completar la unión.
- La daily mantiene orden, cobertura, enlaces, incertidumbres, aviso de IA y dry-run actual.
- El registro v4 conserva `STEP_NAMES`, proyecciones permitidas y cálculo de unión/solape; la preparación no reconstruye spans a mano.
- Las pruebas existentes y las nuevas pruebas offline pasan. Tres ejecuciones completas siguen siendo necesarias antes de evaluar el objetivo de 1–2 minutos.
