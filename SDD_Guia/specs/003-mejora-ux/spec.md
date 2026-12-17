# Especificación 003: Renovación Integral de Experiencia de Usuario (UX) y Responsividad

## 1. Contexto y objetivo
Tras completar el flujo operativo del MVP (`001-pizzeria-mvp`) y las capacidades de filtrado, consulta histórica, ordenamiento, paginación y exportación (`002-filtros-pedidos`), la interfaz actual presenta fricciones importantes en el uso diario:
- Diseño escasamente responsivo: las tablas anchas obligan a deslizar horizontalmente en pantallas pequeñas y las pantallas administrativas desaprovechan el ancho disponible en computadoras y laptops.
- Tablero de Cocina comprimido: cada comanda se muestra en tarjetas demasiado angostas, ocultando parte del nombre del plato o de los botones de preparación y obligando al cocinero a deslizar horizontalmente para operar.
- Sobrecarga visual de controles y botones: los encabezados de navegación de Administración se amontonan, los filtros extensos compiten con la información principal y múltiples botones del mismo peso visual dificultan distinguir qué acción realizar primero.
- Fricción al tomar pedidos y al cobrar: el mozo debe teclear cantidades manualmente una por una sin búsqueda rápida ni subtotal previo, faltan confirmaciones ante acciones irreversibles o delicadas desde pantalla táctil, y la pantalla de cobro en Caja luce excesivamente básica.

El objetivo de esta tercera iteración (`003-mejora-ux`) es **renovar integralmente la experiencia de usuario (UX), la jerarquía visual, la responsividad multipantalla y la fluidez operativa** de toda la plataforma, **sin modificar reglas de negocio, permisos de acceso, estados, cálculos financieros ni el esquema de datos**.

Para habilitar interacciones instantáneas del lado del usuario (botones `-` y `+` sobre cantidades sin recarga, búsqueda instantánea y subtotal estimado en vivo al abrir pedidos, menús compactos, colapso de paneles y confirmaciones), esta especificación **autoriza expresamente el uso de JavaScript nativo local** (sin librerías ni frameworks externos de JavaScript o CSS) conforme a la regla constitucional del proyecto, manteniendo siempre la validación y autoridad final en el servidor. Asimismo, todo el diseño e interacción web deberá seguir estándares web modernos y accesibles guiados por la skill **`modern-web-guidance`** (*Modern Web Guidance*), evitando patrones obsoletos y priorizando capacidades nativas ampliamente soportadas.

---

## 2. Usuarios y dispositivos prioritarios
| Rol | Prioridad principal de dispositivo | Adaptación secundaria requerida | Foco principal de UX |
|---|---|---|---|
| **Mozo** | **Celular y tablet** | Computadora / laptop | Operación táctil ágil con una mano, botones `-`/`+`, buscador rápido de platos, subtotal estimado en vivo y confirmaciones seguras. |
| **Cocina** | **Celular y tablet** | Computadora / monitor | Lectura inmediata sin desplazamiento horizontal, tarjetas amplias por comanda y botones grandes para iniciar o completar cada plato en un toque. |
| **Caja** | **Laptop / computadora** | Celular y tablet | Tablero ordenado y pantalla de cobro tipo punto de venta profesional con desglose de consumo y selección visual clara del método de pago. |
| **Administración** | **Laptop / computadora** | Celular y tablet | Navegación superior despejada sin botones amontonados, mayor aprovechamiento horizontal en pantallas densas, filtros colapsables, menú único de exportación y acciones por fila sin ruido visual. |

---

## 3. Historias de usuario
- **HU-19 (Navegación clara y despejada):** Como usuario de cualquier rol (especialmente Administración), quiero una barra superior ordenada con agrupación limpia, indicador claro de la sección actual y menú compacto en celular, para ubicarme rápido sin ver enlaces amontonados.
- **HU-20 (Cocina sin deslizamiento):** Como cocinero usando tablet o celular, quiero ver las comandas en tarjetas amplias tipo lista donde cada plato y su botón de preparación estén visibles completos sin deslizar horizontalmente, para ganar segundos clave al cocinar.
- **HU-21 (Menos ruido de botones y filtros):** Como usuario administrativo o de consulta, quiero encontrar primero los resultados o resúmenes, con los filtros agrupados en un panel desplegable, los formatos de exportación reunidos en un único menú y las acciones secundarias de cada fila organizadas bajo un selector compacto, para saber de inmediato qué hacer.
- **HU-22 (Lectura cómoda en celular):** Como usuario que consulta listas o reportes desde celular o tablet vertical, quiero que las tablas extensas se adapten automáticamente en tarjetas verticales con etiquetas claras, para leer cada registro sin desplazamiento lateral incómodo.
- **HU-23 (Toma rápida de pedidos para Mozo):** Como mozo atendiendo en salón con celular o tablet, quiero usar botones táctiles `-` y `+` (sin perder la escritura manual para cantidades grandes), buscar platos al instante y ver el subtotal estimado en vivo al abrir una comanda, para registrar pedidos mucho más rápido y sin errores.
- **HU-24 (Prevención de errores táctiles):** Como miembro del personal, quiero que el sistema solicite una confirmación clara en español antes de ejecutar acciones delicadas o destructivas (anular pedido, desactivar o eliminar registros, quitar plato), para evitar errores por toques accidentales.
- **HU-25 (Cobro profesional en Caja):** Como cajero, quiero una pantalla de cobro visualmente clara, ordenada en dos bloques en escritorio y con selección táctil/visual evidente de métodos de pago, para cobrar con seguridad y apariencia profesional.

---

## 4. Requisitos funcionales (UX / UI)

### RF-UX-1: Navegación superior limpia, indicador activo y menú móvil
El sistema debe ofrecer una barra superior de navegación organizada para todos los roles, eliminando el amontonamiento de opciones en Administración y adaptándose al ancho de pantalla.
- **Criterios de aceptación (EARS):**
  - **CUANDO** un usuario de **Administración** navega por la aplicación en computadora o tablet, el sistema debe organizar las opciones administrativas (gestión de catálogos *Usuarios*, *Mesas*, *Carta* y secciones analíticas *Reportes*, *Consulta de Pedidos*) de forma limpia y agrupada sin saturar ni desbordar la barra superior.
  - **CUANDO** cualquier usuario autenticado visita una pantalla de la plataforma, el sistema debe resaltar visualmente la sección o pestaña activa en la barra de navegación.
  - **CUANDO** el usuario accede desde un celular o pantalla estrecha, el sistema debe compactar los enlaces de navegación bajo un botón **Menú** desplegable que mantenga accesibles todas las rutas permitidas para su rol sin ocupar toda la pantalla inicial.

### RF-UX-2: Diseño adaptable multipantalla y tablas responsivas sin scroll horizontal en móvil
El sistema debe aprovechar cómodamente el ancho de pantalla en computadoras/laptops para pantallas densas y transformar las tablas extensas en tarjetas apiladas legibles en pantallas pequeñas.
- **Criterios de aceptación (EARS):**
  - **CUANDO** Caja o Administración consulta pantallas con múltiples columnas o filtros en laptop o computadora de escritorio, el sistema debe disponer de un ancho de trabajo holgado que permita visualizar las columnas sin compresión innecesaria.
  - **CUANDO** cualquier listado tabular (*Usuarios*, *Mesas*, *Carta*, *Consulta de Pedidos*, *Reporte de Ventas*, *Tablero de Caja* o *Detalle de Pedido*) se visualiza en celular o pantalla estrecha, el sistema debe transformar cada fila en una tarjeta vertical estructurada mostrando la etiqueta de cada campo junto a su valor, eliminando el desplazamiento horizontal.
  - **CUANDO** se interactúa desde celular o tablet en vistas operativas (especialmente *Mozo* y *Cocina*), todos los botones e insumos interactivos deben conservar un área táctil cómoda y espaciada para evitar errores de pulsación.

### RF-UX-3: Rediseño operativo del Tablero de Cocina
El sistema debe reestructurar las tarjetas del tablero de Cocina para priorizar legibilidad instantánea y velocidad de respuesta en tablet, celular y monitor de escritorio.
- **Criterios de aceptación (EARS):**
  - **CUANDO** Cocina visualiza sus comandas activas, el sistema debe presentar un máximo de **2 comandas amplias por fila en computadora** y **1 comanda por fila en tablet vertical y celular**.
  - **CUANDO** se muestra el detalle de platos dentro de cada comanda de Cocina, el sistema debe reemplazar la tabla comprimida por filas limpias tipo lista que muestren siempre completos la cantidad, el nombre completo del plato, su estado actual y un botón de acción amplio (`Iniciar preparación` o `Completar plato`), sin generar desplazamiento horizontal dentro de la tarjeta.

### RF-UX-4: Jerarquía visual, panel de filtros colapsable, menú único de exportación y acciones agrupadas
El sistema debe reducir la cantidad de botones compitiendo en pantalla organizando filtros, exportaciones y acciones secundarias según su prioridad de uso.
- **Criterios de aceptación (EARS):**
  - **CUANDO** se abre cualquier pantalla con barra de filtros (*Usuarios*, *Mesas*, *Carta*, *Consulta de Pedidos* o *Reporte de Ventas*) sin filtros ingresados ni errores de validación, el panel de filtros debe mostrarse **colapsado por defecto** bajo un control claro (`Filtros`), priorizando en primer plano el contenido principal (y el resumen del día actual en *Reportes*).
  - **CUANDO** existan filtros activos aplicados en la consulta actual o errores de validación en los parámetros del filtro, el panel de filtros debe presentarse **abierto automáticamente** junto con un indicador visible de filtros activos para facilitar correcciones o limpieza.
  - **CUANDO** la pantalla de *Consulta de Pedidos* (para Administración y Caja) o *Reporte de Ventas* (para Administración) tenga resultados exportables, las tres opciones de descarga (*CSV*, *Excel* y *PDF*) deben agruparse bajo un único botón desplegable **Exportar**, manteniendo exactamente el mismo bloqueo cuando existan cero resultados o rol no autorizado.
  - **CUANDO** Administración consulta las tablas de *Usuarios*, *Mesas* y *Carta*, cada fila debe mostrar de forma directa únicamente la acción principal (**Editar**) y agrupar las acciones secundarias o delicadas (*Restablecer contraseña*, *Activar/Desactivar*, *Retirar/Eliminar*) bajo un menú desplegable compacto **Opciones**.
  - **CUANDO** el Mozo abre **Detalle de pedido**, la interfaz debe destacar una única acción principal contextual arriba según el estado (por ejemplo, **Marcar como entregado** cuando el pedido esté *Completado*), mostrar ordenadamente las acciones por plato, ubicar el formulario de **Agregar plato** en un bloque limpio (colapsable u organizado) y ubicar **Anular pedido** separado y con menor protagonismo visual al final para evitar toques accidentales.

### RF-UX-5: Controles rápidos `-` / `+`, búsqueda instantánea y subtotal estimado en vivo para Mozo
El sistema debe agilizar la toma y ajuste de pedidos del Mozo mediante controles incrementales instantáneos, filtrado rápido de carta en pantalla y cálculo previo visible al abrir pedido.
- **Criterios de aceptación (EARS):**
  - **CUANDO** el Mozo está en **Abrir pedido**, en **Editar cantidad** de un plato o en **Agregar plato**, cada campo numérico de cantidad debe contar con botones táctiles **`-`** (menos) y **`+`** (más) que resten o sumen `1` unidad de forma instantánea sin recargar la página, respetando el límite mínimo permitido (`0` al abrir pedido y `1` al editar o agregar plato) y manteniendo el campo editable manualmente para ingresar cantidades grandes de manera directa.
  - **CUANDO** el Mozo está en **Abrir pedido**, el sistema debe ofrecer un buscador instantáneo en pantalla para filtrar platos visibles por nombre mientras escribe, sin perder las cantidades que ya haya asignado en productos que queden temporalmente ocultos por la búsqueda ni impedir el envío del pedido completo.
  - **CUANDO** el Mozo modifica cantidades en **Abrir pedido**, el sistema debe mostrar un resumen actualizado en vivo con la **cantidad total de ítems seleccionados** y el **subtotal estimado acumulado** antes de confirmar, conservando al guardar el cálculo autoritativo exacto en el servidor.

### RF-UX-6: Confirmaciones de seguridad en acciones destructivas o delicadas
El sistema debe solicitar confirmación explícita en español antes de enviar acciones que anulen pedidos, retiren platos o desactiven/eliminen registros.
- **Criterios de aceptación (EARS):**
  - **CUANDO** un usuario solicita **Anular pedido**, **Quitar** un plato, **Desactivar** o **Eliminar/Retirar** un usuario, mesa o producto, el sistema debe mostrar una confirmación clara en español indicando el alcance de la acción antes de enviarla; si el usuario cancela la confirmación, no debe enviarse ninguna solicitud ni alterarse ningún dato.

### RF-UX-7: Rediseño profesional de la pantalla de cobro en Caja
El sistema debe transformar la vista de cobro de Caja en una interfaz clara y profesional orientada a punto de cobro.
- **Criterios de aceptación (EARS):**
  - **CUANDO** Caja accede a cobrar un pedido en estado *Entregado* desde computadora o laptop, el sistema debe mostrar una distribución limpia en dos columnas: un bloque de detalle/comprobante a la izquierda (identificación de pedido, mesa, mozo, lista de platos con subtotales y **total a cobrar** bien destacado) y un panel operativo de pago a la derecha (selección visual clara de los métodos permitidos *Efectivo*, *Tarjeta*, *Yape/Plin* y *Transferencia* junto al botón destacado de confirmación).
  - **CUANDO** dicha pantalla se visualiza desde tablet o celular, ambos bloques deben apilarse ordenadamente en una columna manteniendo visible el total a cobrar y la selección cómoda del método de pago.

---

## 5. Requisitos no funcionales
- **RNF-UX-1 (Cero alteración de reglas de negocio y seguridad del MVP y `002`):** Todas las validaciones de servidor, transiciones de estado, cálculos monetarios históricos, visibilidad estricta por rol, bloqueos de exportación y flujos operativos previos deben mantenerse 100 % intactos y compatibles.
- **RNF-UX-2 (JavaScript nativo local y estándares de `modern-web-guidance`):** Todo comportamiento dinámico en navegador (`-`/`+`, buscador en vivo de apertura, subtotal estimado, menús desplegables, navegación móvil y confirmaciones) y toda la capa visual/HTML/CSS deben seguir las guías actualizadas de **`modern-web-guidance`** (*Modern Web Guidance*), desarrollarse únicamente con capacidades nativas de HTML5, CSS y JavaScript propio del proyecto (sin librerías ni frameworks externos), priorizar compatibilidad web estándar (*Baseline* ampliamente soportada) con respaldos ligeros cuando aplique y garantizar degradación elegante si un entorno ejecuta HTML sin JavaScript (como pruebas HTTP de servidor).
- **RNF-UX-3 (Idioma español integral y accesibilidad básica):** Todas las etiquetas visibles, avisos, confirmaciones, textos de botones, menús accesibles (cierre con tecla Escape o clic fuera, atributos descriptivos) deben estar en español claro y contar con contraste legible y foco visible por teclado.
- **RNF-UX-4 (Simplicidad operativa sin persistencia temporal en sesión):** Ni las preferencias visuales de paneles colapsados ni la búsqueda local en apertura de pedido deben almacenarse en sesión del servidor ni alterar los parámetros de consulta `GET` existentes.
- **RNF-UX-5 (Cero regresiones en pruebas automatizadas):** Toda la suite existente (`85` pruebas de servidor del MVP y de `002-filtros-pedidos`) debe seguir pasando al 100 %, añadiendo nuevas comprobaciones automatizadas para la estructura y controles de la nueva UX.

---

## 6. Casos límite
- **Buscar plato en *Abrir pedido* tras elegir cantidades en otros platos:** Si el mozo selecciona `2` pizzas hawaianas, luego escribe `"chicha"` en el buscador rápido de *Abrir pedido* para añadir bebidas y confirma el pedido sin borrar `"chicha"`, **tanto** las `2` pizzas como las bebidas seleccionadas deben enviarse y quedar guardadas en la comanda (el buscador oculta filas visualmente sin eliminarlas ni vaciar sus cantidades).
- **Cantidad manual grande frente a botones `-`/`+`:** Si el mozo escribe `25` manualmente y luego presiona `+` o `-`, el valor pasa correctamente a `26` o `24`; si ingresa un valor inválido o vacío antes de confirmar, el servidor continúa validando y rechazando con mensaje claro en español.
- **Botón `-` en el límite mínimo:** Presionar `-` cuando el valor ya es `0` (en *Abrir pedido*) o `1` (en *Editar cantidad* o *Agregar plato*) nunca debe producir números negativos.
- **Confirmación cancelada en acciones delicadas:** Si el usuario toca `Anular pedido` o `Desactivar` y cancela la confirmación, el pedido o registro permanece intacto sin recarga.
- **Panel colapsable de filtros con filtros aplicados o errores:** Si el usuario entra con parámetros válidos aplicados (ej. paginación, filtros activos) o tras ingresar un filtro inválido (ej. fecha invertida), el panel de filtros aparece automáticamente abierto para mostrar qué está aplicado o qué corregir.
- **Menús desplegables en tablas o exportación:** Al abrir un desplegable (`Exportar` u `Opciones`) y luego abrir otro o hacer clic fuera o presionar `Escape`, el menú anterior debe cerrarse limpiamente sin dejar menús superpuestos ni cortar el contenido de la tarjeta en pantallas pequeñas.
- **JavaScript deshabilitado o peticiones HTTP directas de prueba:** Todos los formularios, enlaces de navegación, paneles de filtro, enlaces de exportación y confirmaciones siguen siendo enviables y operativos directamente vía navegación web estándar en el servidor.

---

## 7. Fuera de alcance
Quedan explícitamente **fuera de esta iteración (`003-mejora-ux`)**:
- Restricciones nuevas de negocio sobre propiedad de pedidos entre mozos (impedir que otro mozo vea o edite mesas ocupadas por un compañero), lo cual corresponde a una iteración funcional posterior (`004`).
- Cambios en modelos de base de datos, nuevas migraciones, nuevas rutas URL de negocio, nuevos roles o alteración de reglas en Cocina, Caja, Consulta de Pedidos o Reportes.
- Tema oscuro, personalización de colores por usuario, notificaciones sonoras en tiempo real (WebSockets/SSE) o impresión física de tickets térmicos.
- Librerías externas de JavaScript o CSS (React, Vue, Alpine, jQuery, Bootstrap, Tailwind, etc.).

---

## 8. Criterios de finalización
La iteración `003-mejora-ux` se considerará completa cuando se cumpla todo lo siguiente:
1. Todos los roles disponen de una navegación despejada (sin amontonamiento en Administración), indicador de sección activa y menú compacto en celular (`RF-UX-1`).
2. Las tablas extensas muestran tarjetas apiladas legibles sin desplazamiento horizontal en celular/tablet vertical, y aprovechan el ancho cómodo en laptop/PC (`RF-UX-2`).
3. El **Tablero de Cocina** muestra máximo 2 comandas amplias por fila en escritorio y 1 por fila en tablet/celular con listas claras y botones táctiles completos sin scroll horizontal (`RF-UX-3`).
4. Los filtros son colapsables por defecto (abriéndose automáticamente si hay filtros o errores), las exportaciones se agrupan en **Exportar**, los listados administrativos agrupan acciones secundarias bajo **Opciones** y *Detalle de pedido* presenta jerarquía visual clara (`RF-UX-4`).
5. El Mozo cuenta con botones `-`/`+` junto a edición manual al abrir, editar y agregar platos, además de buscador instantáneo y subtotal estimado en vivo en *Abrir pedido* (`RF-UX-5`).
6. Las acciones delicadas solicitan confirmación en español antes de ejecutarse (`RF-UX-6`) y la pantalla de cobro de Caja luce un punto de cobro limpio y profesional en 2 columnas adaptables (`RF-UX-7`).
7. Las interfaces HTML, CSS y JavaScript nativo cumplen las guías consultadas en `modern-web-guidance` (`RNF-UX-2`) y se mantienen al 100 % en verde las 85 pruebas existentes junto con las nuevas pruebas de la iteración, `manage.py check` y `manage.py makemigrations --check --dry-run`.

---

## 9. Dudas abiertas
Sin dudas abiertas pendientes: el alcance puramente UX, la autorización de JavaScript nativo local sin frameworks externos, el enfoque responsivo por rol, el diseño de Cocina/Caja y la agrupación de controles quedaron definidos por el usuario.
