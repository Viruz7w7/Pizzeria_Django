# Especificación 002: Capacidades de Filtrado, Búsqueda, Consulta, Ordenamiento, Paginación y Exportación

## 1. Contexto y objetivo
Una vez cubierto el flujo operativo base del MVP (administración de personal, mesas y carta, atención en salón, preparación en cocina, cobro en caja y reporte básico de ventas), el crecimiento diario de registros vuelve lento localizar usuarios, mesas, productos, comandas específicas o segmentos concretos de ventas sin herramientas de búsqueda y acotamiento.

El objetivo de esta segunda funcionalidad es incorporar capacidades de **filtrado, búsqueda, consulta histórica por rol, ordenamiento dinámico, paginación y exportación** manteniendo 100 % intactos los flujos operativos, reglas de negocio, estados e integridad financiera del MVP, sin alterar los tableros operativos actuales de salón, cocina y caja.

Adicionalmente, para habilitar la exportación nativa en formatos **Excel** y **PDF** solicitada en esta iteración, esta especificación **autoriza expresamente la incorporación de las dependencias externas estrictamente necesarias** para generar dichos formatos conforme a la regla constitucional del proyecto. Todo el documento describe exclusivamente el **qué** debe hacer el sistema y **por qué**, dejando las decisiones técnicas de implementación para el plan posterior.

---

## 2. Usuarios afectados
| Rol | Pantallas afectadas en esta iteración | Alcance de visibilidad, ordenamiento, paginación y exportación |
|---|---|---|
| **Administración** | Gestión de usuarios, Gestión de mesas, Gestión de carta, Consulta de pedidos y Reporte de ventas | Filtra y ordena sus 3 catálogos administrativos; accede en solo lectura a **Consulta de pedidos** en **todos los estados** y de cualquier mozo (paginado a 10 por página y exportable en CSV, Excel y PDF); y utiliza el **Reporte de ventas** ampliado (paginado a 10 platos por página y exportable en CSV, Excel y PDF). |
| **Mozo** | Consulta de pedidos | Accede en modo únicamente de consulta a **todos los estados** (*Pendiente*, *En preparación*, *Completado*, *Entregado*, *Cerrado*, *Anulado*), restringido **exclusivamente a sus propios pedidos** (paginado a 10 por página y ordenable, sin exportación). |
| **Cocina** | Consulta de pedidos | Accede en modo únicamente de consulta a pedidos de cualquier mozo restringidos **exclusivamente a los estados *Pendiente* y *En preparación*** (paginado a 10 por página y ordenable, sin exportación). |
| **Caja** | Consulta de pedidos | Accede en modo únicamente de consulta a pedidos de cualquier mozo restringidos **exclusivamente a los estados *Entregado* y *Cerrado*** (paginado a 10 por página, ordenable y **exportable en CSV, Excel y PDF**). |

---

## 3. Historias de usuario
- **HU-11 (Filtrado de usuarios):** Como administrador, quiero filtrar y ordenar el listado de usuarios por nombre parcial, rol y estado de cuenta para encontrar rápidamente a cualquier miembro del personal conforme crece el equipo.
- **HU-12 (Filtrado de mesas):** Como administrador, quiero filtrar y ordenar mesas por identificador parcial, estado operativo (*Libre*/*Ocupada*), disponibilidad (*Activa*/*Desactivada*) y rango de capacidad para ubicar y administrar mesas específicas con agilidad.
- **HU-13 (Filtrado de carta):** Como administrador, quiero filtrar y ordenar productos de la carta por nombre parcial, disponibilidad (*Disponible*/*Desactivado*) y rango de precios para revisar o actualizar el menú sin recorrer todo el catálogo.
- **HU-14 (Consulta de pedidos por rol):** Como miembro del personal, quiero disponer de una pantalla dedicada de consulta de pedidos filtrable por número, estado permitido para mi rol, mesa, mozo (cuando aplique) y rango de fechas de creación para localizar comandas sin interferir con los tableros operativos.
- **HU-15 (Filtros avanzados en reporte de ventas):** Como administrador, quiero ampliar el reporte de ventas cerradas con filtros por método de pago, mesa, mozo y producto (calculando al filtrar por producto únicamente lo recaudado por ese producto) para analizar el desempeño comercial con mayor detalle.
- **HU-16 (Inclusión controlada de registros desactivados en filtros):** Como administrador o personal autorizado, quiero activar o desactivar la inclusión de mesas, mozos y productos desactivados en los selectores de filtro para consultar historial pasado cuando lo necesite, sin perder registros históricos en resultados generales cuando la opción está apagada.
- **HU-17 (Ordenamiento dinámico y paginación):** Como usuario del sistema, quiero ordenar dinámicamente los listados por sus columnas de datos y navegar en páginas de 10 registros (en consulta de pedidos y reporte de ventas) manteniendo mis filtros activos para explorar listados extensos con comodidad.
- **HU-18 (Exportación de listados):** Como administrador o cajero, quiero exportar a CSV, Excel o PDF todos los resultados filtrados y ordenados de las consultas habilitadas para respaldar revisiones administrativas o cierres operativos fuera del sistema.

---

## 4. Requisitos funcionales

### RF-1: Filtrado y búsqueda en Gestión de Usuarios (Administración)
El sistema debe permitir únicamente a **Administración** filtrar el listado de cuentas de usuario combinando búsqueda parcial por nombre de usuario, rol y estado de cuenta mediante lógica **Y**, sin paginación y con orden inicial alfabético por nombre de usuario.
- **Criterios de aceptación (EARS):**
  - **CUANDO** Administración aplica uno o más filtros en la gestión de usuarios (texto parcial en nombre de usuario, rol específico o estado *Activo*/*Desactivado*), el sistema debe mostrar únicamente las cuentas que cumplan todos los criterios seleccionados de forma simultánea, ignorando mayúsculas, minúsculas y espacios extremos.
  - **CUANDO** Administración ingresa únicamente espacios en blanco en la búsqueda por nombre de usuario, el sistema debe tratar ese criterio como vacío (sin aplicar filtro textual y sin error).
  - **CUANDO** Administración realiza una búsqueda o filtrado en usuarios, el sistema debe conservar visibles los valores ingresados en los controles de filtro y ofrecer una acción directa para limpiar todos los filtros.
  - **CUANDO** ninguna cuenta coincida con los filtros combinados, el sistema debe mostrar el listado vacío acompañado de un mensaje informativo claro en español.
  - **SI** un usuario sin rol Administración intenta consultar la vista filtrada de usuarios, **ENTONCES** el sistema debe denegar el acceso mostrando permiso insuficiente.

### RF-2: Filtrado y búsqueda en Gestión de Mesas (Administración)
El sistema debe permitir únicamente a **Administración** filtrar las mesas combinando búsqueda parcial por identificador, estado operativo, disponibilidad y rango de capacidad mediante lógica **Y**, sin paginación y conservando el orden inicial del MVP (activas primero, luego alfabético por identificador).
- **Criterios de aceptación (EARS):**
  - **CUANDO** Administración ingresa criterios válidos de filtro en mesas (texto parcial en identificador, estado operativo *Libre* u *Ocupada*, disponibilidad *Activa* o *Desactivada*, capacidad mínima y/o capacidad máxima entera mayor o igual a 1), el sistema debe mostrar únicamente las mesas que cumplan todos los criterios activos simultáneamente, ignorando mayúsculas, minúsculas y espacios extremos en el identificador (tratando entradas de solo espacios como texto vacío).
  - **CUANDO** Administración indica únicamente capacidad mínima o únicamente capacidad máxima, el sistema debe aplicar el filtro abierto por el extremo ingresado.
  - **SI** Administración ingresa una capacidad mínima o máxima no entera, menor que 1, o una capacidad mínima superior a la máxima, **ENTONCES** el sistema debe rechazar la consulta mostrando un mensaje de error claro en español sin mostrar resultados erróneos.
  - **CUANDO** no existan mesas coincidentes con los filtros aplicados, el sistema debe mostrar una tabla vacía con un aviso informativo en español y conservar los filtros para corregirlos o limpiarlos.
  - **SI** un usuario sin rol Administración intenta consultar la vista filtrada de mesas, **ENTONCES** el sistema debe denegar el acceso mostrando permiso insuficiente.

### RF-3: Filtrado y búsqueda en Gestión de la Carta de Productos (Administración)
El sistema debe permitir únicamente a **Administración** filtrar los productos de la carta combinando búsqueda parcial por nombre, disponibilidad y rango de precios mediante lógica **Y**, sin paginación y conservando el orden inicial del MVP (disponibles primero, luego alfabético por nombre).
- **Criterios de aceptación (EARS):**
  - **CUANDO** Administración ingresa criterios válidos en carta (texto parcial en nombre del producto, disponibilidad *Disponible* o *Desactivado*, precio mínimo y/o precio máximo mayores que cero con hasta 2 decimales), el sistema debe mostrar únicamente los productos que satisfagan todas las condiciones activas, ignorando mayúsculas, minúsculas y espacios extremos en el nombre (tratando entradas de solo espacios como texto vacío).
  - **CUANDO** Administración indica únicamente precio mínimo o únicamente precio máximo, el sistema debe filtrar considerando el límite proporcionado.
  - **SI** Administración ingresa un precio mínimo o máximo menor o igual a cero, no numérico, con más de 2 decimales, o un precio mínimo superior al máximo, **ENTONCES** el sistema debe rechazar la consulta mostrando un mensaje de error en español sin devolver resultados inconsistentes.
  - **CUANDO** ningún producto coincida con los criterios aplicados, el sistema debe mostrar un mensaje informativo en español manteniendo visibles los filtros ingresados y la opción de limpiar filtros.
  - **SI** un usuario sin rol Administración intenta consultar la vista filtrada de carta, **ENTONCES** el sistema debe denegar el acceso mostrando permiso insuficiente.

### RF-4: Pantalla dedicada de Consulta de Pedidos con visibilidad por rol
El sistema debe ofrecer una pantalla dedicada exclusivamente a consulta de solo lectura sobre el historial y estado de comandas, manteniendo intactos los tableros operativos del MVP, mostrando las columnas **N.° de pedido**, **Mesa**, **Mozo**, **Estado**, **Fecha de creación**, **Fecha de cierre** (cuando corresponda), **Método de pago** (cuando corresponda) y **Total**, con orden inicial del más reciente al más antiguo y paginación de 10 pedidos por página.
- **Criterios de aceptación (EARS):**
  - **CUANDO** cualquier usuario autenticado accede a la consulta de pedidos sin aplicar filtros, el sistema debe mostrar todo el historial de pedidos permitidos para su rol ordenados por defecto del más reciente al más antiguo según fecha de creación, sin permitir acciones de edición, anulación, cambio de estado ni cobro desde esta vista.
  - **El sistema debe** restringir automáticamente el universo visible de pedidos y las opciones válidas del filtro *estado* según el rol del usuario autenticado:
    - **Administración:** todos los estados (*Pendiente*, *En preparación*, *Completado*, *Entregado*, *Cerrado*, *Anulado*) de cualquier mozo.
    - **Mozo:** todos los estados (*Pendiente*, *En preparación*, *Completado*, *Entregado*, *Cerrado*, *Anulado*) únicamente de los pedidos registrados por él mismo.
    - **Cocina:** únicamente los estados *Pendiente* y *En preparación* de cualquier mozo.
    - **Caja:** únicamente los estados *Entregado* y *Cerrado* de cualquier mozo.
  - **CUANDO** el usuario aplica uno o más filtros permitidos en la consulta de pedidos (número exacto de pedido, estado permitido para su rol, mesa, mozo —visible para Administración, Cocina y Caja— y/o rango de fechas de creación inclusivo de `00:00` a `23:59` en hora local), el sistema debe combinarlos con lógica **Y** respetando siempre el alcance de su rol.
  - **SI** un usuario busca por número exacto un pedido existente que pertenece a otro mozo (siendo Mozo) o cuyo estado está fuera del alcance permitido para su rol, **ENTONCES** el sistema debe mostrar simplemente que no se encontraron pedidos con los criterios indicados dentro de su alcance, sin revelar si dicho número de pedido existe para otros usuarios.
  - **SI** un usuario intenta filtrar por un estado que no corresponde a los permitidos para su rol (incluyendo manipulación directa de parámetros), **ENTONCES** el sistema debe bloquear la consulta mostrando un aviso claro en español sin exponer pedidos fuera de su alcance.
  - **SI** el usuario ingresa un número de pedido no numérico o menor o igual a cero, una fecha malformada o inexistente, o un rango de fechas invertido (`fecha inicial > fecha final`), **ENTONCES** el sistema debe rechazar la consulta mostrando un mensaje de error claro en español sin arrojar resultados erróneos.
  - **CUANDO** ningún pedido cumpla los filtros aplicados, el sistema debe mostrar un mensaje informativo sin errores y mantener visibles los filtros seleccionados junto con la acción para limpiar filtros.

### RF-5: Ampliación de filtros en el Reporte de Ventas (Administración)
El sistema debe ampliar el reporte de ventas cerradas de **Administración** permitiendo combinar el rango de fechas de cierre con filtros por método de pago, mesa, mozo y producto mediante lógica **Y**, manteniendo la exclusividad sobre comandas en estado *Cerrado*, orden inicial descendente por unidades vendidas (desempate por monto recaudado) y paginación de 10 filas por página en la tabla de platos vendidos.
- **Criterios de aceptación (EARS):**
  - **CUANDO** Administración consulta el reporte sin ingresar filtros, el sistema debe conservar el comportamiento del MVP mostrando las comandas en estado *Cerrado* del día actual (por fecha de cierre en Caja).
  - **CUANDO** Administración filtra el reporte combinando rango de fechas de cierre, método de pago (*Efectivo*, *Tarjeta*, *Yape/Plin*, *Transferencia*), mesa y/o mozo (sin seleccionar un producto específico), el sistema debe recalcular el **monto total vendido**, la **cantidad de comandas cerradas** y el **listado de platos más vendidos** únicamente sobre las comandas *Cerrado* que cumplan todos los filtros activos.
  - **CUANDO** Administración selecciona adicionalmente un **producto** específico en el reporte de ventas, el sistema debe calcular y mostrar con una nota aclaratoria visible en pantalla:
    - el **monto total vendido** reflejando exclusivamente lo recaudado por ese producto filtrado dentro de las comandas cerradas coincidentes con los demás filtros activos (`cantidad × precio unitario registrado` de sus líneas);
    - la **cantidad de comandas cerradas** contando las comandas cerradas que contienen dicho producto y cumplen los demás filtros; y
    - el **listado de platos vendidos** mostrando la fila correspondiente a ese producto filtrado agrupado según su registro en carta (conservando en sus montos los precios históricos cerrados).
  - **El sistema debe** mantener excluidos de todo cálculo y listado del reporte los pedidos en estado *Pendiente*, *En preparación*, *Completado*, *Entregado* y *Anulado*.
  - **SI** Administración ingresa una fecha malformada o inexistente, un rango de fechas invertido (`fecha inicial > fecha final`) o un método de pago inválido, **ENTONCES** el sistema debe rechazar la consulta mostrando el error en español sin calcular métricas erróneas.

### RF-6: Inclusión activable/desactivable de elementos desactivados en selectores de filtro
El sistema debe permitir activar o desactivar de manera síncrona al enviar la consulta la inclusión de mesas, usuarios (mozos) y productos desactivados dentro de los selectores de filtro de la **Consulta de pedidos** y del **Reporte de ventas**.
- **Criterios de aceptación (EARS):**
  - **MIENTRAS** la opción de incluir elementos desactivados permanezca desactivada (estado por defecto), el sistema debe mostrar únicamente mesas activas, mozos activos y productos disponibles dentro de los selectores de filtro, pero debe **seguir incluyendo** en los resultados generales y totales de ventas los pedidos y ventas históricas asociadas a registros ya desactivados cuando no se filtre específicamente por ellos.
  - **CUANDO** el usuario activa la opción de incluir elementos desactivados y aplica la consulta, el sistema debe mostrar también las mesas, mozos y productos desactivados dentro de los selectores de filtro (identificados como desactivados) y permitir filtrar específicamente por su historial.
  - **CUANDO** el usuario tenía seleccionado un elemento desactivado en algún filtro y luego desmarca la opción de incluir desactivados al volver a consultar, el sistema debe **limpiar automáticamente** ese filtro específico mostrando un aviso informativo en español.

### RF-7: Ordenamiento dinámico por columnas y paginación de resultados
El sistema debe permitir ordenar dinámicamente en sentido ascendente o descendente por todas las columnas de datos mostradas (excluyendo columnas de *Acciones*) en las cinco pantallas filtrables (*Usuarios*, *Mesas*, *Carta*, *Consulta de pedidos* y tabla de platos del *Reporte de ventas*), y paginar a **10 registros por página** únicamente en *Consulta de pedidos* y en la tabla de platos del *Reporte de ventas*.
- **Criterios de aceptación (EARS):**
  - **CUANDO** el usuario selecciona ordenar por cualquier columna de datos disponible (alternando sentido ascendente o descendente), el sistema debe reordenar los resultados conservando todos los filtros aplicados en ese momento y, en las vistas paginadas, regresar a la página 1.
  - **CUANDO** en *Consulta de pedidos* o *Reporte de ventas* el usuario navega a una página específica mediante los controles de paginación (10 registros por página), el sistema debe mostrar únicamente los registros de esa página conservando tanto los filtros aplicados como el ordenamiento activo.
  - **CUANDO** el usuario modifica o limpia los filtros en una vista paginada, el sistema debe restablecer la vista a la página 1 para evitar páginas vacías fuera de rango.
  - **SI** se solicita un número de página no numérico, menor que 1 o superior al total de páginas disponibles, **ENTONCES** el sistema debe manejarlo de forma controlada sin producir errores, mostrando la página válida límite o un aviso claro en español.

### RF-8: Exportación de listados a CSV, Excel y PDF
El sistema debe permitir únicamente a **Administración** (en *Consulta de pedidos* y *Reporte de ventas*) y a **Caja** (en *Consulta de pedidos*) exportar todos los resultados que cumplen los filtros y ordenamiento activos en formato **CSV**, **Excel** o **PDF**, respetando las restricciones de rol.
- **Criterios de aceptación (EARS):**
  - **CUANDO** Administración o Caja solicita exportar en CSV, Excel o PDF un listado con al menos un resultado coincidente, el sistema debe descargar el archivo con **todos los registros que cumplen los filtros y ordenamiento activos** (sin limitarse a la página visible) y únicamente con los datos permitidos para su rol.
  - **CUANDO** Administración exporta el *Reporte de ventas*, el archivo generado (CSV, Excel o PDF) debe incluir tanto el bloque resumen (*período consultado, total vendido, comandas cerradas y filtros aplicados*) como la tabla completa de platos vendidos coincidente con los filtros.
  - **CUANDO** Caja o Administración exporta la *Consulta de pedidos*, el archivo debe incluir todas las columnas visibles (*N.° de pedido*, *Mesa*, *Mozo*, *Estado*, *Fecha de creación*, *Fecha de cierre*, *Método de pago* y *Total*).
  - **SI** la consulta filtrada arroja `0` resultados (o `0` comandas cerradas en el reporte) y el usuario solicita exportar, **ENTONCES** el sistema debe impedir la descarga del archivo y mostrar un aviso informativo claro en español.
  - **SI** un usuario con rol *Mozo* o *Cocina* intenta acceder a la exportación (o cualquier usuario intenta exportar desde *Usuarios*, *Mesas* o *Carta*, o con filtros inválidos), **ENTONCES** el sistema debe denegar la exportación mostrando permiso insuficiente o el error de validación en español.
  - **El sistema debe** generar las exportaciones CSV y Excel conservando correctamente las tildes y la letra `ñ` en español, y neutralizando cualquier texto que comience con caracteres de fórmula (`=`, `+`, `-`, `@`).

---

## 5. Requisitos no funcionales
- **RNF-1 (Compatibilidad estricta con el MVP):** La incorporación de filtros, consulta, ordenamiento, paginación y exportación no debe alterar las reglas de negocio, estados, totales ni flujos operativos existentes en las pantallas de atención de Mozo, Cocina, Caja y Administración del MVP.
- **RNF-2 (Seguridad y control de acceso en consulta y exportación):** Todo filtrado, ordenamiento, paginación y exportación debe validar en el servidor la identidad y el rol vigente del usuario antes de leer o entregar registros, impidiendo fugas de datos entre roles o entre distintos mozos (incluso al consultar o buscar por número exacto de pedido).
- **RNF-3 (Idioma español integral):** Todas las etiquetas de filtros, opciones de selección, encabezados ordenables, controles de paginación, contenido exportado en CSV/Excel/PDF y mensajes de error o aviso deben presentarse en español claro.
- **RNF-4 (Exactitud monetaria e integridad histórica):** Los importes recalculados en el reporte de ventas ampliado (especialmente al filtrar por producto) deben preservar precisión exacta a 2 decimales sobre los precios capturados históricamente en cada línea cerrada.
- **RNF-5 (Simplicidad operativa síncrona):** Todas las operaciones de filtrado, inclusión de desactivados, limpieza, paginación, ordenamiento y exportación deben ejecutarse de forma síncrona directa al enviar/confirmar la acción, manteniendo los criterios visibles en pantalla sin requerir actualización en vivo sin recarga ni guardar preferencias entre sesiones.

---

## 6. Casos límite
- **Rango de fechas, precios o capacidad invertidos:** Ingresar `fecha inicial > fecha final`, `precio mínimo > precio máximo` o `capacidad mínima > capacidad máxima` debe mostrar error claro en español sin retornar resultados parciales ni erróneos.
- **Extremos únicos en rangos y fechas malformadas:** Completar solo el límite inferior o superior en fechas, capacidades o precios filtra por el extremo ingresado; enviar una fecha malformada o inexistente (ej. `2026-02-30`) muestra error de validación en español.
- **Búsquedas parciales con espacios o mayúsculas:** Buscar `"   "` equivale a texto vacío; buscar `"  mesa   1 "` o `"AMERICANA"` coincide igual que `"Mesa 1"` o `"americana"`.
- **Número de pedido inválido, inexistente o fuera de alcance:** Texto no numérico o `<= 0` muestra error de validación; un número entero positivo inexistente o perteneciente a otro mozo/estado prohibido muestra únicamente ausencia de coincidencias dentro del alcance del rol sin revelar su existencia.
- **Combinación sin coincidencias y bloqueo de exportación vacía:** Aplicar filtros válidos que arrojen `0` registros muestra mensaje informativo claro (`S/ 0,00` en reporte) y bloquea la descarga en CSV/Excel/PDF con aviso en español.
- **Intento de manipular filtro de estado o exportación fuera de rol:** Si Cocina intenta filtrar por *Cerrado*, Caja por *Pendiente*, o Mozo/Cocina intenta invocar exportación, el sistema rechaza la operación sin exponer datos.
- **Ordenamiento y paginación combinados:** Al cambiar de columna u orden desde la página 3, la vista regresa a la página 1 manteniendo los filtros activos; solicitar una página inválida o fuera de rango se maneja sin fallo mostrando una página válida o aviso claro.
- **Desmarcar "Incluir desactivados en filtros" tras elegir un registro desactivado:** El sistema limpia automáticamente ese filtro específico mostrando un aviso informativo en español, mientras los resultados generales sin filtro siguen conservando el historial.
- **Producto filtrado en comandas mixtas y seguridad en exportación:** Al filtrar el reporte de ventas por un producto específico, el total vendido suma exclusivamente las líneas de ese producto y muestra nota aclaratoria; las celdas de texto exportadas a CSV/Excel que inicien por `=`, `+`, `-` o `@` se neutralizan preservando tildes y `ñ`.

---

## 7. Fuera de alcance
Quedan explícitamente **fuera de esta segunda iteración**:
- Exportación de listados desde *Gestión de usuarios*, *Gestión de mesas* o *Gestión de carta*, así como exportación para los roles **Mozo** y **Cocina**.
- Paginación en *Gestión de usuarios*, *Gestión de mesas* y *Gestión de carta*.
- Acciones operativas (editar pedido, anular, avanzar cocina, entregar o cobrar) directamente desde la pantalla de *Consulta de pedidos* (es únicamente de consulta).
- Guardado de filtros favoritos o vistas personalizadas por usuario.
- Filtrado automático en vivo sin enviar/confirmar la consulta.
- Búsqueda por campos inexistentes en el MVP (como nombre de cliente, notas u observaciones o categorías de carta).
- Modificación de los flujos de atención en los tableros operativos actuales de Mozo, Cocina y Caja.

---

## 8. Criterios de finalización
La funcionalidad de filtros, consulta, ordenamiento, paginación y exportación se considerará completa cuando se cumpla todo lo siguiente:
1. Administración puede filtrar y ordenar dinámicamente **Usuarios**, **Mesas** y **Carta** (`RF-1` a `RF-3`), validar rangos/errores y limpiar filtros.
2. Los 4 roles acceden a la **Consulta de pedidos** únicamente de solo lectura viendo exclusivamente los estados y pedidos permitidos para su rol (`RF-4`), con paginación de 10 por página, ordenamiento por columnas y filtrado por fecha de creación.
3. Administración cuenta con los filtros ampliados del **Reporte de ventas** (`RF-5`), incluyendo cálculo aislado exacto al filtrar por producto con nota aclaratoria, paginación de 10 platos por página y ordenamiento dinámico.
4. La opción síncrona activable/desactivable de elementos desactivados (`RF-6`), la limpieza automática de filtros desactivados al desmarcarla, el ordenamiento y paginación (`RF-7`), y la exportación en **CSV, Excel y PDF** para Administración y Caja (`RF-8`) funcionan respetando filtros, bloqueo ante 0 resultados, neutralización de fórmulas y permisos de rol.
5. Se mantienen al 100 % en verde todas las pruebas previas del MVP y se añaden pruebas automatizadas que cubran filtros positivos, combinaciones con **Y**, restricciones de rol (incluyendo búsqueda por número de pedido ajeno e intentos de exportación por Mozo/Cocina), errores de validación, casos límite, paginación, ordenamiento y generación válida de archivos CSV, Excel y PDF.
6. Todos los textos visibles, errores y exportaciones están en español y respetan la constitución del proyecto (con las dependencias de Excel y PDF expresamente habilitadas por esta especificación).

---

## 9. Dudas abiertas
Sin dudas abiertas pendientes: todas las ambigüedades, contradicciones, hallazgos de QA y decisiones sobre dependencias de exportación fueron resueltos e incorporados en esta especificación.
