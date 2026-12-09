# Triaje de escalado (temas pendientes)

> Documento de apoyo de la skill `product-forge-incidencias`, hermano de `clasificacion.md`.
>
> **Reparto de responsabilidades: no es clasificación.** `clasificacion.md` decide **cuánto urge un ticket y si está atendido** (criticidad y estado de atención). Este documento decide **de quién es el ticket** (a qué squad corresponde). Son dos preguntas distintas, con criterios distintos y efectos distintos: la primera no toca nada en Jira, la segunda propone mover una etiqueta y, por tanto, una cartera. Se mantienen separadas a propósito: quien busca aplicar criterios de criticidad no debe tropezarse con un mapa de propiedad de squads.
>
> Lo aplica el agente principal (`product-forge-pana`) como paso propio del flujo, **después de clasificar y antes de la puerta de dudas**. No lo aplica ningún subagente.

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
4. **Si hay duda razonable, no lo muevas de squad**: márcalo como «diagnóstico no concluyente» y recomienda devolverlo al origen. Va al control de dudas si el usuario está presente.

### Cómo se muestra

El aviso va **dentro del propio bullet de la incidencia**, no en una línea aparte. Se coloca **justo después del título del ticket** y **antes de la persona**, como **código inline**:

```
N. <criticidad> <atendido> [ITSMECOM-XXXX](url): <título> `→ C-PacmanTags` · **<Nombre>** · dd/mm — <estado>. <descripción>
```

- **Solo el código inline se renderiza con fondo gris en Teams**, que es lo que hace de marca visual. `<mark>` y cualquier color de fondo **no funcionan**: Teams los escribe tal cual (comprobado el 09/12/2026). No usar `==texto==` ni HTML con estilo.
- **Qué se escribe dentro**: la flecha y el destino, corto. `→ C-PacmanTags`, `→ C-Imagen`, `→ C-PacmanGrids`, `→ C-PacmanInsights`. Si el diagnóstico no es concluyente: `→ origen` (devolver al equipo de origen), nunca a otro squad a ciegas.
- **El motivo no va en la marca**: el código inline debe quedar corto para no romper la lectura de la línea. El porqué se explica al usuario al presentar el informe, fuera del mensaje publicado, o en el resumen del bullet si cabe en una frase.
- **No se añade ningún emoji nuevo** para esto: los dos primeros emojis siguen siendo criticidad y atención.
- **El ticket sigue en el listado** como pendiente, con su criticidad y su estado de atención intactos, hasta que se reasigne de verdad.
- Si no hay ninguno, no se marca nada y el formato queda como siempre.
- **El código inline se reserva para esta marca.** No se usa para nada más en el mensaje, para que el fondo gris signifique una sola cosa.

### Si el usuario pide reasignar

Solo entonces se tocan las etiquetas, y **nunca sin confirmación explícita**, ticket por ticket o con la lista exacta a la vista. Reasignar es **quitar `C-PacmanProduct` y poner la etiqueta del squad destino** (`C-PacmanTags`, `C-PacmanGrids`, `C-Imagen`, `C-PacmanInsights`). Si el ticket está asignado a una persona del squad, hay que decírselo al usuario antes de moverlo, porque deja de estar en su cartera.
