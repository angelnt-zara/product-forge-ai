# Ejemplos de referencia: refinamiento del 23/12/2026

Estos ejemplos muestran cómo convertir acuerdos del refinamiento en una definición funcional.
No reutilizar claves, estimaciones, épicas o alcance en otras tareas sin comprobar el Jira y la
fuente actuales.

## PACMAN-41534 — Historia: looks sin prendas asociadas

**Título funcional:** «Evitar que se muestren looks sin prendas asociadas en Other Looks».

- **Contexto:** un look sin prendas no permite al cliente explorar ni valorar una combinación;
  puede llegar vacío desde PACMAN o quedarse vacío tras los filtros de visibilidad y disponibilidad.
- **Objetivo:** impedir que se muestren looks sin prendas asociadas.
- **Criterios:** no exportar un look vacío desde PACMAN; excluir en Storefront el look que quede sin
  prendas tras filtrar; conservar los que mantengan prendas elegibles; comprobar los casos vacíos y válidos.
- **Alcance adicional:** se acordó un único resultado end to end en PACMAN y Storefront. Los dos
  controles son complementarios. Los 3 puntos corresponden al total, no a cada artefacto.
- **Aprendizaje:** no convertir cada microservicio en una Historia independiente si la petición
  de negocio es un único resultado integrado.

## PACMAN-41536 — Historia: looks de influencer sin shooting

**Título funcional:** «Mantener visibles los looks de influencer aunque no tengan datos de shooting».

- **Contexto:** parte del contenido UGC se carga fuera de la suite y no tiene metadatos de shooting;
  descartarlo hace que la marca pierda contenido que desea mostrar.
- **Objetivo:** conservar los looks sin shooting y deduplicar los que sí tienen esa información.
- **Criterios:** con la deduplicación activada, deduplicar candidatos con shooting y conservar los
  que carecen de ese dato; mantener la conducta actual cuando la configuración está desactivada;
  no añadir una configuración nueva.
- **Aprendizaje:** el título explica qué contenido se preserva y por qué; el detalle de la condición
  sobre shooting queda en los criterios y en la sección adicional de implementación.

## PACMAN-41538 — Bug: combinaciones de prendas duplicadas

**Título funcional:** «Evitar que Other Looks muestre dos veces la misma combinación de prendas».

- **Contexto:** seguían apareciendo propuestas con el mismo conjunto de producto/color aunque
  tuvieran estilismos distintos o componentes en orden diferente; la implementación previa
  PACMAN-33166 no cubrió por completo el comportamiento acordado.
- **Objetivo:** que el cliente vea una sola propuesta por combinación equivalente.
- **Criterios:** comparar los conjuntos sin depender del orden; conservar un representante por
  conjunto; mantener conjuntos realmente distintos; elegir el representante de forma determinista.
- **Clasificación:** Incidencia/Bug, porque el comportamiento acordado no estaba implementado por
  completo. El ticket nuevo se relaciona con PACMAN-33166; no se reabrió el ticket cerrado.
- **Aprendizaje:** una corrección de un incumplimiento de comportamiento existente es Bug; un cambio
  funcional nuevo solicitado por negocio sería Historia.
