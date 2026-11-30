# Criterios de revisión de PR (modo B)

Checklist que usa el agente al revisar. Los puntos 1 a 3 son los críticos acordados con el equipo; el 4 comprueba el cumplimiento de las instrucciones del repo. La profundidad de cada punto se ajusta al riesgo de la PR (PR de documentación o de tests: bastan los puntos 1 y 4).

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

## 3. Regresión

Marca un cambio como **sensible** cuando toca una ruta caliente (PDP, parrillas), un servicio compartido por varias APIs, la fuente de datos de una respuesta, un contrato, una caché o configuración que activa comportamiento.

Para cada cambio sensible, revisa si existe y si es necesario:
- Test unitario del escenario nuevo **y** de los límites: vacío, duplicados, varios candidatos, orden, upstream con error, flag apagado.
- IT por cada API afectada (Zara, Brands, StoreFront). Las ITs de StoreFront usan fixtures separadas para Zara y Cadenas: actualiza y verifica ambas.
- Caso «el dato que antes se obtenía por otra vía ya no llega» cuando cambia la fuente de datos (pérdida silenciosa de resultados).
- Test que demuestre la regresión (falla sin el cambio y pasa con él), como declara la PR.
- Fixtures y datos de prueba modificados a mano: que cuadren con los tests y estén explicados.
- Validación fuera del CI pendiente (Stage, PREINT, caso real): señálala y di quién y cuándo debe hacerla.
- Cobertura o mutación no ejecutadas (p. ej. PIT omitido): decláralo.

Propón tests concretos, con el escenario y la API en que faltan, ordenados por prioridad. No los escribas salvo petición.

## 4. Instrucciones del repo (`AGENTS.md`, `copilot-instructions`)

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
