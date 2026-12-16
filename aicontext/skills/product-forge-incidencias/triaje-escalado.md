# Triaje de escalado (temas pendientes)

> Documento de apoyo de la skill `product-forge-incidencias`, hermano de `clasificacion.md`.
>
> **Reparto de responsabilidades: no es clasificación.** `clasificacion.md` decide **cuánto urge un ticket y si está atendido** (criticidad y estado de atención). Este documento decide **de quién es el ticket** (a qué squad corresponde). Son dos preguntas distintas, con criterios distintos y efectos distintos: la primera no toca nada en Jira, la segunda propone mover una etiqueta y, por tanto, una cartera. Se mantienen separadas a propósito: quien busca aplicar criterios de criticidad no debe tropezarse con un mapa de propiedad de squads.
>
> Lo aplica el agente principal (`product-forge-pana`) como paso propio del flujo, **después de clasificar y antes de cerrar el informe**. No lo aplica ningún subagente.

## Por qué existe

Product Forge y Tags son los dos squads «de producto» del área, así que muchas incidencias que en realidad son de Tags, Grids, Imagen o Insights llegan escaladas a Products por defecto. El triaje detecta esas y propone el destino correcto.

**Antes de cerrar el informe**, cada ITSMECOM de la cola pasa por este triaje: se decide si está bien asignado al squad o si debería estar en otro.

**Esto es una recomendación, no una reasignación.** En el informe se marca la sospecha y a quién crees que corresponde; **no se tocan las etiquetas de Jira** hasta que el usuario lo pida expresamente. Primero revisa él.

### De quién es cada cosa

**De Product Forge (se queda aquí):**
- Estructura de producto.
- Campañas.
- Visibilidad: publicación, activación, bloqueos, coming soon, alta demanda, últimas unidades.
- Edited (customización).
- Otros looks (ojo: «otros looks», no «looks» a secas).
- Cualquier dato de producto servido por StoreFront o Adapter que no caiga en los puntos de abajo.

**De C-PacmanTags:**
- **Tags**, salvo que se hable de **tags de estilismo**, que son nuestros.
- **Looks** a secas.
- **Cuadrados de color** de la ficha de producto: la selección de colores que se pinta, el orden y su configuración. Incluye los errores al cambiarlos o configurarlos desde Pacman. Ojo: que un color no aparezca por visibilidad, campaña o publicación sigue siendo nuestro.

**De C-PacmanGrids:**
- **Producto que no aparece en un grid** cuando la causa no apunta a visibilidad, campaña o estructura. Ojo: si es por visibilidad, campaña o publicación, es nuestro y el ticket está bien escalado. Si es por definición del grid, es de Grids.

**De C-Imagen:**
- Cualquier queja sobre la **configuración de la imagen** de un estilismo, bundle o banner: qué foto se ve, qué location se usa, recortes, assets mal puestos.

**De C-PacmanInsights:**
- **Tiendas**: alta y baja de tiendas. Es transversal; solo es nuestro si piden una configuración específica al squad.

**De los equipos de origen (no reasignar a otro squad de producto):**
- Cuando el diagnóstico **no es claro**. Antes de mover un ticket de squad, exige que los últimos comentarios apunten a una causa concreta. Si nadie ha diagnosticado nada, la recomendación es devolverlo al equipo de origen, no pasarlo a otro squad a ciegas.

### Cómo se decide

1. **Lee los últimos comentarios**, no el título. El título suele describir el síntoma («no se ve el producto», «faltan colores»), y el síntoma no dice de quién es la causa. La etiqueta actual y la descripción inicial **no** deciden nada.
2. **Busca la causa**, no el ámbito aparente. «Producto no visible» puede ser nuestro (no está publicado) o de Grids (el grid no lo incluye). Solo el último diagnóstico lo aclara.
3. **Si el diagnóstico apunta a nuestro ámbito, es legítimo** aunque el asunto suene a otro squad. No propongas mover un ticket que ya tiene un diagnóstico nuestro.
4. **Si hay duda razonable, no lo muevas de squad**: márcalo como «diagnóstico no concluyente» y recomienda devolverlo al origen solo si la evidencia lo respalda. En el modo predeterminado no interactivo, deja la duda y el dato que falta en el bullet o en la sección final de elementos no concluyentes; pregunta al usuario únicamente si el prompt solicita expresamente modo interactivo.

### Cómo se muestra

En el informe, y **solo si hay alguno**, una línea al final del bloque ITSMECOM:

> **Posible mal escalado:** N tickets. ITSMECOM-XXXX → C-PacmanTags (motivo en una línea). ITSMECOM-YYYY → C-Imagen (motivo). …

Reglas de esa línea:
- Una entrada por ticket, con la clave, el squad propuesto y **el motivo en una frase** que cite el comentario que lo sostiene.
- Si el diagnóstico no es concluyente: `→ devolver al equipo de origen`, no a otro squad.
- **No se marca el ticket en su propia línea** del listado con ningún emoji nuevo: el bullet sigue igual. La propuesta va solo en esta línea agregada, para que el usuario pueda revisarla de un vistazo.
- Los tickets propuestos para mover **siguen contando como pendientes** hasta que se reasignen de verdad. No se quitan del listado ni se bajan de criticidad.
- Si no hay ninguno, la línea no aparece.

### Si el usuario pide reasignar

Solo entonces se tocan las etiquetas, y **nunca sin confirmación explícita**, ticket por ticket o con la lista exacta a la vista. Reasignar es **quitar `C-PacmanProduct` y poner la etiqueta del squad destino** (`C-PacmanTags`, `C-PacmanGrids`, `C-Imagen`, `C-PacmanInsights`). Si el ticket está asignado a una persona del squad, hay que decírselo al usuario antes de moverlo, porque deja de estar en su cartera.
