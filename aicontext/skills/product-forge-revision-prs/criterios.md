# Criterios de revisión de PR (modo B)

Checklist que usa el agente al revisar. Se organiza en **dos grandes bloques**. La lista vigente de puntos aplicables y su orden se definen aquí; los flujos manuales y automatizados deben delegar en este fichero, sin mantener copias de la lista en sus prompts.

- **A. Criterios comunes** (aplican a cualquier repo): A1 Alcance funcional, A2 Respeto del contrato, A3 Regresión y A4 Revisión automática y comentarios pendientes.
- **B. Criterios específicos por repo**: solo se aplican los del repo de la PR (ver los apartados B1, B2…).

Además, **Instrucciones del repo** (`AGENTS.md`, `copilot-instructions`) se comprueba siempre. La profundidad de cada punto se ajusta al riesgo de la PR (PR de documentación o de tests: bastan A1 e Instrucciones del repo). Un punto sin hallazgos se resume en una línea («sin hallazgos») y no se desarrolla.

## Alcance del análisis

En cada revisión y re-revisión analiza **todos los criterios aplicables** de este fichero con la evidencia actual. La comparación con revisiones anteriores nunca reduce el análisis: solo determina qué parte de sus resultados se presenta al autor de la PR. La política de selección y presentación de ese delta está definida en la sección «Informe» de `SKILL.md`.

# A. Criterios comunes

## A1. Alcance funcional

**Qué aporta**
- ¿Qué problema resuelve, para quién y por qué se necesita? Resúmelo en una o dos frases.
- ¿Coincide con el objetivo del Jira o amplía el alcance?

**Claridad del alcance en el Jira**
- Objetivo, contexto y criterios de aceptación verificables.
- **Necesidad y trazabilidad (independiente del formato):** verifica que Jira y las fuentes disponibles expliquen por qué se necesita el cambio, a quién afecta y cómo la PR responde a ello. Acepta cualquier formato y distingue acuerdos de propuestas. Si falta o se contradice la evidencia, indícalo sin inferir; separa el hueco del Jira del defecto de la PR.
- Casos no definidos que la PR tiene que decidir (varias coincidencias, duplicados, errores del upstream, fallback). Si la PR los resuelve y el Jira no los recoge, es un hueco de definición del Jira, no de la PR.
- Cambios de la PR que el Jira no pide (p. ej. un ajuste lateral). No son errores: pide que se documenten en el Jira o en la descripción.
- Servicios, APIs o marcas afectadas que el Jira no menciona.
- Prioridad o tipo que no se corresponde con el riesgo real.

**Huecos funcionales (sé crítico)**

El Jira lo escribe el mismo equipo que lo implementa: no des por buena su definición ni la PR por cumplirla. Busca activamente lo que ni uno ni otra contemplan:
- Casos límite y estados no cubiertos: dato ausente o vacío, valores fuera de rango, varios elementos, duplicados, error o retraso del upstream, concurrencia, datos antiguos o ya existentes (migración, retrocompatibilidad con lo que hoy hay en producción).
- Tipos y variantes: producto, bundle, componente, perfumería, outfit y estilismo, marcas, mercados, idiomas; flujos que parecen distintos y comparten el cambio.
- Consumidores: ¿qué hace el que usa el dato nuevo (o el que ya existía) ante los casos anteriores? ¿Qué debe interpretar si el campo falta?
- Criterios que se cumplen «por construcción» pero cuyo comportamiento real no está demostrado, o que el propio Jira da por supuestos.
- Efectos laterales: otros endpoints, eventos, cachés, informes o procesos que leen el mismo dato.
- Si el Jira es ambiguo o contradice la PR, di cuál de los dos parece equivocado y por qué.
- **Conflicto con otro trabajo en curso:** busca otras PR y Jira abiertos del mismo repo, componente o clases que pidan un comportamiento opuesto o solapado. Un conflicto funcional sin resolver impide el veredicto «aprobable»; propón enlazar los dos Jira y aclara con el equipo cuál prevalece.
- **Alcance escrito:** si el Jira exige algo (p. ej. «se cumple también en la otra API») y la PR lo deja fuera por una decisión del equipo, esa decisión debe constar en el Jira; si no consta, señálalo para que se añada.
- **Desalineamiento previo o introducido:** si la diferencia entre APIs o variantes ya existía antes de la PR, no es culpa de la PR: déjalo como nota 🟢 para otro Jira. Si lo introduce la PR, debe ser una decisión consciente y estar anotada.

Los huecos son preguntas o riesgos con el caso concreto, no listas genéricas. Si no encuentras ninguno, dilo y di qué has probado.

**Cumplimiento**
- Tabla criterio de aceptación → resultado (✅ / 🟡 / ❌ / ❓) → evidencia (clase, test o diff).
- Un ✅ exige un test o un fragmento de código que lo demuestre. Sin evidencia, es ❓.
- Comprueba también lo contrario: comportamiento nuevo en el código que ningún criterio ni test cubre.

## A2. Respeto del contrato

Aplica a **cualquier contrato API first** (OpenAPI, AsyncAPI, gRPC): `app-ecommhub`, `app-pacman` (`apis/rest/<servicio>/`, `apis/event/<servicio>/`, `apis/grpc/`) y repos similares. Se aplica cuando la PR añade, cambia o hace depender de un campo de un DTO, evento o respuesta de API (también los que se rellenan en un mapper).

- Localiza el contrato: en `app-ecommhub`, `apis/schema-sets/<dominio>/schemas.yml` (p. ej. `apis/schema-sets/product/schemas.yml`); en `app-pacman`, `apis/rest|event|grpc/<servicio>/`; en otros repos, donde declare el `pom.xml` o el README la dependencia del contrato. Léelo con `gh api repos/inditex/<repo>/contents/<ruta> -H "Accept: application/vnd.github.raw"`. Comprueba que la versión del contrato que usa la PR (propiedad `*.version` del `pom.xml` u homólogo) es la que contiene el campo; si no puedes confirmar la versión, dilo.
- **Obligatoriedad:** ¿el campo está en `required` del schema? ¿es `nullable`? ¿tiene `default`? Contrasta con lo que hace el código cuando el dato no existe (se omite, `null`, vacío, valor por defecto). Un campo opcional que el código omite es válido; un campo `required` que puede salir ausente es un incumplimiento.
- **Valores y formato:** enumeraciones, patrones, `minItems`/`minimum`, unidades. Contrasta los valores que emite el mapper con los del schema.
- **Campos anidados:** si el objeto anidado (`State`, `Pricing`...) tiene propios `required`, comprueba que se cumplen cuando se informa.
- **Cambios en el contrato:** ¿es retrocompatible (campo opcional nuevo) o rompe consumidores (campo nuevo `required`, tipo o valor cambiado)? ¿Hay ejemplos actualizados?
- Si el contrato no está accesible o la versión no se puede confirmar, formula la conclusión como pregunta o riesgo, no como defecto.

## A3. Regresión

Marca un cambio como **sensible** cuando toca una ruta caliente (PDP, parrillas), un servicio compartido por varias APIs, la fuente de datos de una respuesta, un contrato, una caché o configuración que activa comportamiento.

Para cada cambio sensible, revisa si existe y si es necesario:
- Test unitario del escenario nuevo **y** de los límites: vacío, duplicados, varios candidatos, orden, upstream con error, flag apagado.
- Test de integración (IT) de cada punto de entrada afectado (API, evento, job) y de cada variante que sirva el mismo resultado, con sus fixtures o datos de prueba actualizados.
- Caso «el dato que antes se obtenía por otra vía ya no llega» cuando cambia la fuente de datos (pérdida silenciosa de resultados).
- Test que demuestre la regresión (falla sin el cambio y pasa con él), como declara la PR.
- Fixtures y datos de prueba modificados a mano: que cuadren con los tests y estén explicados.
- Validación fuera del CI pendiente (Stage, PREINT, caso real): señálala y di quién y cuándo debe hacerla.
- Cobertura o mutación no ejecutadas (p. ej. PIT omitido): decláralo.

**Re-revisión:** comprueba siempre en el código del último commit que lo corregido está realmente corregido (diff desde tu revisión anterior) y revisa lo que el cambio pueda haber afectado. Cierra explícitamente los comentarios atendidos. La presentación de los cambios y resoluciones sigue la regla de delta de `SKILL.md`.

**Análisis de riesgo (lo hace el revisor, no el autor):** no traslades al autor lo que puedes averiguar leyendo el diff y el clon. Si dudas de si un cambio en una clase es intencionado, haz el análisis de impacto extremo a extremo (todos sus llamadores y consumidores hasta la respuesta final, qué cambia y para quién) y presenta el resultado; pregunta solo lo que ese análisis no pueda responder. Busca activamente qué comportamiento existente cambia:
- Se elimina, renombra o modifica una respuesta, un campo, un valor, un código de error o un evento que ya existe, o cambia su obligatoriedad o semántica.
- Cambia el comportamiento de un endpoint, caso de uso o proceso existente (también por un manejador de excepciones o configuración compartida).
- Cambia la versión de una dependencia o de un contrato: ¿arrastra otros cambios además del de la PR? ¿Es estable (no `SNAPSHOT` ni `unstable`) para poder mergear?
- Un endpoint o campo **nuevo** y aditivo no es un riesgo por sí mismo. Solo lo es si un consumidor se engancha a él y, ante un rollback, dejaría de funcionar.

Si tras el análisis no hay riesgo, dilo y di qué has comprobado (p. ej. «el diff solo añade; las únicas líneas eliminadas son …»). Reserva las preguntas al autor para lo que no se pueda deducir del código.

Propón tests concretos, con el escenario y la API en que faltan, ordenados por prioridad. No los escribas salvo petición.

## A4. Revisión automática y comentarios pendientes

- Comprueba el número de archivos modificados. Con **menos de 10**, indica si se solicitó Copilot, sin exigir review enviada ni marcar su ausencia como warning. Con **10 o más**, exige review enviada e indica si falta. Si no puedes verificar el recuento, indícalo sin warning.
- Comprueba los hilos de comentarios de revisión de la PR y señala cuáles siguen sin resolver, indicando autor y resumen/enlace del comentario cuando esté disponible. Distingue comentarios obsoletos o ya resueltos de los que siguen abiertos.
- En PR de 10 o más archivos, la review pendiente no es defecto funcional. Los comentarios sin resolver se reportan; solo son hallazgos si verificas el defecto en código.

# B. Criterios específicos por repo

## B1. `mic-productstorefront`

Aplica solo a PR de `mic-productstorefront` y de repos con el mismo patrón.

### B1.1 Alineamiento entre APIs

Las tres entradas son `zara-rest` (itxrest), `brands-rest` (Cadenas) y `storefront-rest` (API unificada). Son en gran medida independientes: no asumas que la lógica o la configuración ya están compartidas.

**Sinónimos:** coloquialmente `zara-rest` se llama «REST Zara» o «Adapter Zara», y `brands-rest` «REST Brands», «REST Cadenas» o «Adapter Cadenas». Son lo mismo; el usuario puede usar cualquiera y en el informe debes usar el nombre que él use.

**Doble verificación de alineamiento (obligatoria)**

El alineamiento se comprueba en dos ejes, y ambos deben quedar explícitos en el informe:

1. **Entre APIs:** Adapter Zara, Adapter Cadenas y StoreFront (`storefront-rest`).
2. **Dentro de StoreFront:** todas las operaciones de `storefront-rest` que sirven el mismo DTO o la misma capacidad, no solo la que menciona el Jira. Por ejemplo, `getProductById` y `getProductsByReference` devuelven ambos `SimplifiedCommercialComponentDTO`; un cambio de mapeo debe verificarse en las dos. Lo mismo para `getProductExtraDetailById` / `getProductExtraDetailByReference`, `getProductFeatureByReference`, `getProductRelatedLooks` u otras que compartan DTO.
   - Parte del DTO o mapper cambiado y lista **todos los endpoints** de `ProductController` (y otros controladores) que lo devuelven, directa o indirectamente.
   - Para cada uno, rastrea el camino completo hasta el DTO: caso de uso, mapper raíz (`StorefrontRestMapper`, `ProductMapper`, `BundleMapper`, `ExtraDetail*Mapper`, `RelatedLooksMapper`, `Customization*Mapper`…) y el sub-mapper que aplica el cambio. Distingue los que reutilizan el mismo mapper (alineados por construcción) de los que tienen mapper propio (hay que verificar el cambio).
   - Considera también las variantes de tipo (p. ej. `PRODUCT` y `BUNDLE`, componentes de bundle, perfumería especial) y los orígenes del dato (gRPC Zara, gRPC Brands, xmedia-rest).
   - Si algún endpoint por referencia o por ID no recibe el cambio, repórtalo como hueco de alineamiento.

**Identificar los flujos afectados**
- Parte del servicio, caso de uso o mapper cambiado y busca **todos sus llamadores** en el clon (`grep -rn` por clase y método), no solo los ficheros del diff. Un cambio en `domain/` afecta a todo el que lo invoque.
- Anota para cada API: caso de uso, controlador o servicio que lo usa y si pasa por el código cambiado.
- Un cambio en un Adapter (`zara-rest`, `brands-rest`): ¿existe la capacidad en StoreFront? Si falta y el requisito es común, señala la brecha. Si es de compatibilidad o específico de marca, comprueba que la razón esté clara.
- Un cambio exclusivo de StoreFront: no exijas trasladarlo a los Adapters salvo que el requisito pida compatibilidad.
- Compara el **comportamiento**, no solo nombres de claves o formas de contrato.
- Cuidado con los flujos que parecen distintos y no lo son (p. ej. la marca de «componente de bundle» puede estar aplicada en una API y no en otra, o resolverse en rutas distintas).

**Configuración**
- Para cada propiedad nueva, modificada o reutilizada, comprueba que está tipada en `ProductsfKey` y se lee mediante `ConfigRepository`; compara defaults, ámbitos y overrides de las APIs afectadas. Justifica diferencias intencionales.
- **Fuente y readiness:** preferir `paas/config_paas/configmap.yml` para el valor común y `configmap_*.yml` para overrides. ConfigNow también vale si la publicación está activa y su valor efectivo cubre el destino; comprueba que no contradice/sobrescribe lo esperado del repo.
- Verifica la configuración efectiva en PRE/PREINT (validación) y PRO (rollout), para las coordenadas aplicables: supraentorno, entorno, tenant, tienda, plataforma y slot. Comprueba que expresiones y overrides cubren el alcance previsto, respetando rollouts graduales; incluye el ConfigMap que se desplegaría en la misma entrega.
- Si falta la configuración necesaria, no des por validado el flujo ni por mergeable el rollout PRO. Si no puedes comprobarla, marca ❓ no verificado —no ausente— y mantén el gate hasta obtener evidencia o documentar en Jira el despliegue posterior y su responsable.
- **Sugerencia (🟢, no bloquea):** si una configuración estática solo vive en ConfigNow, proponer trasladarla al ConfigMap; si ConfigNow sobrescribe al repo, indicar cuál es el valor efectivo.

**Claves L10N nuevas o consumidas (solo StoreFront)**
- Si la PR introduce o consume claves, rastrea su mapper, `L10nKey` y `L10nBundleCode`; verifica manualmente bundle, claves y locales publicados en PRE/PREINT y PRO. Adjunta evidencia (entorno, bundle, clave, locale y texto efectivo); código, fixtures u otros entornos no bastan. No automatizar MICPCOM sin una fuente validada.
- Si no se puede verificar, marcar ❓ no verificado —no ausente— y mantener el gate hasta recibir evidencia o documentar en Jira el rollout posterior y su responsable. El copy de negocio/regulatorio debe estar aprobado por su propietario.

### B1.2 Regresión específica de StoreFront

Complementa A3:
- IT por cada API afectada (Adapter Zara, Adapter Cadenas, StoreFront) y por cada operación de StoreFront que sirva el mismo DTO (p. ej. `getProductById` **y** `getProductsByReference`).
- Las ITs de StoreFront usan fixtures separadas para Zara y Cadenas: actualiza y verifica ambas.

### B1.3 Rendimiento

Aplica a las PR que afectan a StoreFront (`storefront-rest` y los casos de uso, servicios y repositorios que usa) y a los Adapters. Es el tercer criterio prioritario: un cambio correcto que multiplica las llamadas a un servicio externo puede degradar la PDP o las parrillas aunque pase todos los tests.

**Llamadas a servicios externos en bucles**
- Busca llamadas a puertos externos (Product Reader, Product Core, xmedia, DataGravity, pricing, configuración remota, Mongo, HTTP/gRPC) dentro de `for`, `forEach`, `stream().map(...)`, `flatMap` o recursión: por componente, por color, por talla, por SKU, por CC o por referencia.
- Si el bucle existe, comprueba si el dato se puede obtener en una sola llamada por lote o ya está disponible en el objeto de dominio cargado. Cuantifica el peor caso (p. ej. un bundle con N componentes y M colores).
- Una lectura de configuración en memoria (`ConfigRepository`) no cuenta como llamada externa: no la señales como problema de rendimiento.

**Incremento del número de llamadas externas**
- Compara el número de llamadas por petición antes y después. Un incremento relevante, o un crecimiento proporcional al tamaño de la respuesta (colores, tallas, componentes), es un hallazgo.
- Señala especialmente las llamadas **sin caché** y las que se repiten con los mismos argumentos dentro de la misma petición. Comprueba si existe caché reutilizable (`DataGravityServiceCache` u homólogas), su clave, su TTL y si el nuevo uso la respeta.
- Revisa el efecto sobre las dos operaciones que comparten el flujo (p. ej. `getProductById` y `getProductsByReference`, que en la segunda repite el caso de uso por cada color resuelto) y sobre el tamaño de la respuesta.
- Revisa también los reintentos, los timeouts y las llamadas dentro de caminos calientes (PDP, parrillas).

**Nuevas integraciones**
- Si la PR añade un cliente, puerto o adaptador hacia un servicio nuevo, o empieza a usar uno existente en un flujo nuevo, señala el impacto potencial: volumen esperado, latencia, qué ocurre si falla o tarda (degradación, fallback, timeout, circuit breaker) y quién es el propietario del servicio.
- Pide evidencia de capacidad o de medición si el servicio es compartido o sensible. Si no hay datos, plantéalo como pregunta o riesgo potencial.

Basa el hallazgo en el código y el flujo reales, no en suposiciones. Si no puedes medir el efecto (no ejecutas build ni tests), formula el peor caso como riesgo y pide al autor la comparativa de llamadas, latencia o tamaño de respuesta.

## B2. `mic-pacmanproducts`

Aplica a PR de `mic-pacmanproducts`, la herramienta de gestión de datos de producto. Lo crítico es el volumen y la corrección del dato, no la latencia.

### B2.1 Arquitectura

Solo se analiza en PR que introducen mucho código nuevo o tocan la estructura del servicio (módulos, capas, paquetes, conectores).
- Respeta la arquitectura hexagonal y el *vertical slicing* de `AGENTS.md` (`com.inditex.micpcprods.<capa>.<dominio>.<propósito>`), con el mismo dominio funcional en `domain`, `application` e `infrastructure`.
- No se crean paquetes deprecados (`adapter`, `port`, `motor`, `rest`, `mothers` globales, `scripts`); los adaptadores van en `infrastructure.<dominio>.components.<sistema-o-tecnologia>`.
- Los conectores nuevos cumplen los puntos de ensamblado de `AGENTS.md` («Añadir un conector»).

### B2.2 Independencia de tenant

- Evita caminos que solo funcionen para un tenant o marca, o que se bifurquen por ellos (filtros, ids, datasets o comprobaciones fijos en el código).
- Si la diferencia es necesaria, debe ser **configurable por ConfigMap** (`paas/config_paas/configmap_*.yml`: valor por defecto en el común y override por tenant, entorno o slot solo donde difiera), no hardcodeada ni solo en `application-*.yml`.
- Un comportamiento acoplado a un tenant o marca es 🔴 aunque el Jira o la PR lo indiquen o lo acepten: no se justifica por alcance funcional. Debe resolverse con configuración o eliminarse.

### B2.3 Resiliencia

- **Idempotencia:** ¿qué ocurre si un job o evento se ejecuta dos veces? Duplicados, escrituras parciales o estado incoherente en Mongo.
- **Reintentos:** qué errores son reintentables y cuáles deben terminar en KO. Evita bucles de reintento sobre un dato corrupto. Qué queda si el proceso se interrumpe a mitad.
- Fallo o lentitud de un sistema externo: timeout, degradación y efecto en el resto del lote.
- Concurrencia en escrituras (p. ej. control de versión o revisión) y arranque correcto con la configuración real: propiedades sin valor por defecto, tareas programadas sin cron o puertos sin implementación.

### B2.4 Rendimiento

El rendimiento importa por el **volumen**, no por la latencia.
- Los casos de uso expuestos al frontal (API REST) deben ser ligeros. Los procesos pesados (masivos, por lotes, con muchas llamadas externas o a Mongo) se delegan en procesos asíncronos (jobs).
- Antes de calificar un camino de «pesado», averigua **de dónde salen los datos y cuánto volumen** manejan. Si son de Mongo local y la volumetría no es alta, es aceptable. Es relevante cuando el volumen es grande o crece sin límite, o cuando hay muchas llamadas a sistemas externos (no de simples lecturas locales). Si no puedes estimar el volumen, di que es un riesgo condicionado a él, no un hallazgo.
- Busca consultas o llamadas externas dentro de bucles en jobs y migraciones, y revisa paginación, tamaño de lote y consultas sin límite.
- En endpoints REST, señala un trabajo pesado ejecutado en la petición o un N+1 evidente. No pidas mediciones.

### B2.5 Regresión específica

Complementa A3:
- **Retrocompatibilidad:** con los documentos y datos que ya existen en PRO (migraciones, campos nuevos ausentes en datos antiguos, índices) y con los scripts versionados de `infrastructure.database`.
- **Rollback:** si hay que revertir el despliegue, ¿la versión anterior sigue funcionando con los datos que ha escrito la nueva (campos o valores nuevos, migraciones ya ejecutadas, índices, eventos publicados)? Si la migración no es reversible, debe haber una estrategia explícita (migración compatible en dos pasos, flag apagable por ConfigMap o limpieza de datos). Un tipo de job nuevo que la versión anterior no soporta queda en KO sin hacer nada: no es un riesgo.
- **Impacto en terceros:** consumidores del dato, eventos o contrato (Core, Grids, Tags, SmartGroups, Storefront y otros squads). ¿Cambia algo que consumen? ¿Se les ha avisado?
- Cambios en `themis/` (versión de `dbmodel.yml` e índices) y en `pipe/` (topics) coherentes con el código.
- **IT:** Products tiene pocas y no se ejecutan en la CI de PR. No se exigen IT nuevas; solo comprueba si la PR toca un camino cubierto por una IT existente, y en ese caso que se haya actualizado o ejecutado (indica quién y dónde).

## Instrucciones del repo (`AGENTS.md`, `copilot-instructions`)

- Lee las instrucciones completas y los documentos que enlazan. Aplica sus reglas de revisión tal cual (p. ej. «priorizar arquitectura sobre estilo», «formular como pregunta si no se confirma la intención»).
- Arquitectura: la lógica de negocio en el dominio, los controladores solo traducen y delegan, los sistemas externos detrás de puertos y adaptadores, y las restricciones de solo lectura o de capas que declare el repo.
- Pruebas: convenciones del repo (JUnit/AssertJ, `@Nested`, builders frente a mothers, mappers reales, Fakes frente a mocks). Señala solo las desviaciones con impacto; las demás, como observaciones menores.
- Contratos API-first: ¿cambia el contrato publicado? ¿Está alineado con la especificación del repo de APIs?
- Precauciones operativas y ADR aplicables al área tocada.
- Proceso (`CONTRIBUTING.md`): título, rama, Jira, checks. No pidas lo que Sherpa o el CI ya validan.

## Severidad

- 🔴 **Bloqueante:** incumple el requisito o una regla de arquitectura de forma demostrada, o rompe un contrato o un flujo.
- 🟡 **A resolver:** riesgo plausible, hueco de consistencia o de pruebas, o pregunta al autor cuya respuesta puede cambiar el veredicto.
- 🟢 **Menor:** mejora, convención o aclaración documental.
- ❓ **Sin evidencia:** no se ha podido comprobar (indica qué falta).

Un 🟡 o 🔴 exige haberlo comprobado; si lo has deducido solo leyendo código, dilo («por lectura de código»). Lo que dependa de algo externo al diff se investiga antes de publicar; si no se puede comprobar, va como pregunta o ❓. Un check de CI en rojo (lint, PaaS, verificación) es 🔴 por sí mismo.
