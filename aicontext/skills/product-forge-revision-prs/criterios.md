# Criterios de revisión de PR (modo B)

Checklist que usa el agente al revisar. Los puntos 1 a 4 son los críticos acordados con el equipo (por este orden de prioridad: alcance, consistencia, rendimiento y regresión); el 5 comprueba el cumplimiento de las instrucciones del repo. La profundidad de cada punto se ajusta al riesgo de la PR (PR de documentación o de tests: bastan los puntos 1 y 5).

## 1. Alcance funcional

**Qué aporta**
- ¿Qué problema resuelve y para quién? Resúmelo en una o dos frases.
- ¿Coincide con el objetivo del Jira o amplía el alcance?

**Claridad del alcance en el Jira**
- Objetivo, contexto y criterios de aceptación verificables.
- Casos no definidos que la PR tiene que decidir (varias coincidencias, duplicados, errores del upstream, fallback). Si la PR los resuelve y el Jira no los recoge, es un hueco de definición del Jira, no de la PR.
- Cambios de la PR que el Jira no pide (p. ej. un ajuste lateral). No son errores: pide que se documenten en el Jira o en la descripción.
- Servicios, APIs o marcas afectadas que el Jira no menciona.
- Prioridad o tipo que no se corresponde con el riesgo real.

**Cumplimiento**
- Tabla criterio de aceptación → resultado (✅ / 🟡 / ❌ / ❓) → evidencia (clase, test o diff).
- Un ✅ exige un test o un fragmento de código que lo demuestre. Sin evidencia, es ❓.
- Comprueba también lo contrario: comportamiento nuevo en el código que ningún criterio ni test cubre.

## 2. Consistencia entre las tres APIs (Product StoreFront)

Aplica a `mic-productstorefront` y a los repos que tengan el mismo patrón. Las tres entradas son `zara-rest` (itxrest), `brands-rest` (Cadenas) y `storefront-rest` (API unificada). Son en gran medida independientes: no asumas que la lógica o la configuración ya están compartidas.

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
- Si la PR añade, cambia o elimina una propiedad: ¿está declarada en la clave tipada del servicio (`ProductsfKey` u homólogo) y se lee con `ConfigRepository`?
- ¿Se usa en las tres APIs con el mismo significado? Busca claves duplicadas o distintas que controlen la misma regla; compara valores por defecto, ámbitos y overrides.
- **Dónde vive la configuración:** el valor por defecto debe estar en el ConfigMap general (`paas/config_paas/configmap.yml`), con overrides por cadena, entorno o slot **solo donde difiera**, sin repetir el valor mayoritario. ConfigNow se usa para sobrescribir en caliente, no para sustituir al ConfigMap. Comprueba que la clave aparece en `paas/`. Si solo se resuelve por ConfigNow, señálalo.
- Una diferencia entre APIs puede ser intencional: pide que esté justificada, no que se copie la misma clave.
- Si la PR no añade configuración pero **reutiliza** una clave, verifica igualmente su ámbito (tienda, cadena) y dónde está definida.
- Si no puedes ver los valores efectivos de ConfigNow, dilo y plantéalo como pregunta.

## 3. Rendimiento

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

## 4. Regresión

Marca un cambio como **sensible** cuando toca una ruta caliente (PDP, parrillas), un servicio compartido por varias APIs, la fuente de datos de una respuesta, un contrato, una caché o configuración que activa comportamiento.

Para cada cambio sensible, revisa si existe y si es necesario:
- Test unitario del escenario nuevo **y** de los límites: vacío, duplicados, varios candidatos, orden, upstream con error, flag apagado.
- IT por cada API afectada (Adapter Zara, Adapter Cadenas, StoreFront) y por cada operación de StoreFront que sirva el mismo DTO (p. ej. `getProductById` **y** `getProductsByReference`). Las ITs de StoreFront usan fixtures separadas para Zara y Cadenas: actualiza y verifica ambas.
- Caso «el dato que antes se obtenía por otra vía ya no llega» cuando cambia la fuente de datos (pérdida silenciosa de resultados).
- Test que demuestre la regresión (falla sin el cambio y pasa con él), como declara la PR.
- Fixtures y datos de prueba modificados a mano: que cuadren con los tests y estén explicados.
- Validación fuera del CI pendiente (Stage, PREINT, caso real): señálala y di quién y cuándo debe hacerla.
- Cobertura o mutación no ejecutadas (p. ej. PIT omitido): decláralo.

Propón tests concretos, con el escenario y la API en que faltan, ordenados por prioridad. No los escribas salvo petición.

## 5. Instrucciones del repo (`AGENTS.md`, `copilot-instructions`)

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
