# Especificación MVP: Gestión de Mesas, Pedidos, Cocina, Caja y Reportes (Pizzería)

## 1. Contexto y objetivo
Una pizzería necesita digitalizar la operación diaria de atención en salón para reemplazar el manejo manual de comandas en papel y reducir errores entre mozos, cocina, caja y administración.

El objetivo de este MVP es proveer una aplicación web con control de acceso por roles que permita:
- Administrar cuentas de usuario, mesas del salón y productos de la carta.
- Tomar pedidos en mesas libres, seguir el avance plato por plato en cocina y confirmar su entrega.
- Cobrar y cerrar comandas en caja liberando automáticamente la mesa.
- Consultar métricas básicas de ventas filtradas por fechas para administración.

Todo el comportamiento descrito se enfoca exclusivamente en el **qué** debe hacer el sistema y **por qué**, dejando decisiones técnicas de implementación para el plan posterior.

---

## 2. Usuarios
| Rol | Descripción | Responsabilidades principales en el MVP |
|---|---|---|
| **Mozo** | Personal de atención en salón | Visualizar estado de mesas, avance y subtotal de comandas abiertas; abrir pedidos; agregar platos, editar o quitar platos aún no preparados; anular pedidos antes de preparación y marcar pedidos completados como entregados. |
| **Cocina** | Personal de preparación de alimentos | Consultar pedidos en estado *Pendiente* y *En preparación* ordenados del más antiguo al más reciente, y avanzar el estado individual de cada plato paso a paso hasta completarlos. |
| **Caja** | Personal encargado del cobro y cierre | Consultar pedidos en estado *Entregado* listos para cobro, registrar el método de pago y cerrar la cuenta. |
| **Administración** | Responsable o dueño de la pizzería | Gestionar usuarios y sus roles, administrar mesas y productos de la carta, y consultar reportes de ventas. No opera un tablero en tiempo real de comandas en curso. |

---

## 3. Historias de usuario
- **HU-1 (Autenticación y sesión):** Como miembro del personal, quiero iniciar y cerrar sesión con mi usuario y contraseña para acceder únicamente a las funciones permitidas para mi rol.
- **HU-2 (Gestión de usuarios):** Como administrador, quiero crear, editar, restablecer contraseñas y desactivar cuentas de usuario asignándoles su rol para controlar quién opera cada área del local.
- **HU-3 (Gestión de mesas):** Como administrador, quiero registrar, editar, desactivar y eliminar mesas sin historial indicando su identificador y capacidad para mantener actualizada la distribución del salón sin perder el historial de ventas.
- **HU-4 (Gestión de carta):** Como administrador, quiero crear, actualizar precios, desactivar y eliminar productos sin historial de la carta para que los mozos tomen nuevos pedidos con información vigente de inmediato sin alterar comandas previas.
- **HU-5 (Toma de pedidos):** Como mozo, quiero abrir un pedido en una mesa libre seleccionando platos y cantidades enteras positivas para que cocina lo reciba como pendiente y la mesa quede marcada como ocupada.
- **HU-6 (Modificación y anulación):** Como mozo, quiero agregar platos nuevos, editar o quitar platos aún en *No preparado* y anular el pedido si ningún plato entró a preparación para corregir errores de toma de pedido sin afectar platos ya cocinándose.
- **HU-7 (Preparación en cocina):** Como cocinero, quiero ver los pedidos pendientes y en preparación por orden de llegada y avanzar cada plato paso a paso (*No preparado* → *En preparación* → *Completado*) para reflejar el progreso real de la comanda.
- **HU-8 (Entrega en mesa):** Como mozo, quiero marcar un pedido completado como *Entregado* una vez servido en la mesa para habilitar su cobro en caja.
- **HU-9 (Cobro y cierre):** Como cajero, quiero cobrar los pedidos entregados registrando el método de pago para cerrar la cuenta y dejar la mesa disponible para nuevos clientes.
- **HU-10 (Reportes de venta):** Como administrador, quiero consultar el total vendido, la cantidad de comandas cerradas y los platos más vendidos por rango de fechas para evaluar el desempeño del negocio.

---

## 4. Requisitos funcionales

### RF-1: Autenticación, cierre de sesión y control de acceso por roles
El sistema debe exigir autenticación mediante usuario y contraseña para cualquier operación del negocio, ofrecer cierre de sesión voluntario y restringir las acciones según el rol asignado con efecto inmediato ante cambios de cuenta.
- **Criterios de aceptación (EARS):**
  - **CUANDO** un usuario ingresa credenciales válidas de una cuenta activa, el sistema debe iniciar su sesión y dirigirlo a la vista principal correspondiente a su rol mostrando únicamente las funciones habilitadas para ese rol.
  - **MIENTRAS** un usuario ya tenga una sesión activa, **CUANDO** intente ingresar nuevamente a la pantalla de inicio de sesión, el sistema debe redirigirlo automáticamente a su vista principal según su rol.
  - **CUANDO** un usuario autenticado solicita cerrar sesión, el sistema debe finalizar su sesión y redirigirlo a la pantalla de inicio de sesión.
  - **SI** un usuario ingresa credenciales inválidas o pertenece a una cuenta desactivada, **ENTONCES** el sistema debe rechazar el acceso y mostrar un mensaje claro en español sin revelar qué campo falló exactamente.
  - **SI** un usuario autenticado intenta ejecutar una acción o acceder a una sección que no corresponde a su rol, **ENTONCES** el sistema debe denegar la operación y mostrar un aviso de permiso insuficiente en español.
  - **CUANDO** un usuario no autenticado intenta acceder a cualquier pantalla operativa del sistema, el sistema debe redirigirlo a la pantalla de inicio de sesión.
  - **SI** Administración desactiva la cuenta de un usuario o cambia su rol mientras dicho usuario tiene una sesión abierta, **ENTONCES** el sistema debe aplicar el cambio de inmediato en su siguiente acción (bloqueando y cerrando su sesión si fue desactivado, o aplicando los permisos del nuevo rol).

### RF-2: Gestión de cuentas de usuario y roles
El sistema debe permitir únicamente a **Administración** crear, consultar, editar, restablecer contraseñas y desactivar cuentas de usuario con un rol asignado (*Mozo*, *Cocina*, *Caja* o *Administración*).
- **Criterios de aceptación (EARS):**
  - **CUANDO** un usuario de Administración registra una nueva cuenta con nombre de usuario único (sin distinguir mayúsculas ni minúsculas), contraseña de al menos 8 caracteres y rol válido, el sistema debe habilitar la cuenta para iniciar sesión.
  - **CUANDO** un usuario de Administración restablece la contraseña de una cuenta existente ingresando al menos 8 caracteres, el sistema debe actualizar la contraseña de inmediato.
  - **SI** un usuario de Administración intenta registrar o editar una cuenta con un nombre de usuario duplicado (ignorando mayúsculas/minúsculas y espacios extremos), sin rol asignado o con contraseña menor a 8 caracteres, **ENTONCES** el sistema debe impedir el guardado e indicar el error de validación en español.
  - **SI** un usuario de Administración intenta desactivar su propia cuenta mientras está en sesión o intenta desactivar o cambiar de rol al último usuario *Administración* activo, **ENTONCES** el sistema debe bloquear la acción con un mensaje explicativo.
  - **El sistema debe** permitir desactivar todas las cuentas de los roles *Mozo*, *Cocina* o *Caja* siempre que permanezca al menos una cuenta activa con rol *Administración*.

### RF-3: Gestión de mesas
El sistema debe permitir únicamente a **Administración** crear, listar, editar, desactivar y eliminar mesas sin historial, registrando identificador único, capacidad (entero mayor o igual a 1), estado operativo (*Libre* u *Ocupada*) y estado de disponibilidad (*Activa* o *Desactivada*).
- **Criterios de aceptación (EARS):**
  - **CUANDO** un usuario de Administración crea una mesa válida, el sistema debe guardarla como *Activa* con estado operativo inicial *Libre* y dejarla visible en el tablero de atención de Mozo.
  - **SI** se intenta crear o editar una mesa con identificador vacío, duplicado (ignorando mayúsculas, minúsculas y espacios extras) o con capacidad menor o igual a cero o no entera, **ENTONCES** el sistema debe rechazar la operación mostrando el motivo.
  - **El sistema debe** impedir modificar manualmente el estado operativo (*Libre* / *Ocupada*) desde la gestión de mesas, cambiándolo únicamente de manera automática por el ciclo de vida del pedido.
  - **SI** una mesa se encuentra en estado *Ocupada* y Administración intenta editar su identificador o capacidad, desactivarla o eliminarla, **ENTONCES** el sistema debe bloquear la acción e informar que la mesa tiene un pedido abierto hasta que este se cierre o anule.
  - **MIENTRAS** una mesa se encuentre *Libre* y tenga historial de pedidos previos (*Cerrado* o *Anulado*), **CUANDO** Administración decida retirarla, el sistema debe únicamente **desactivarla** (ocultándola del tablero de Mozo para nuevos pedidos y conservando intacto su historial en reportes) y rechazar su eliminación física.
  - **MIENTRAS** una mesa se encuentre *Libre* y nunca haya tenido pedidos asociados, **CUANDO** Administración solicite eliminarla, el sistema debe permitir su eliminación física definitiva.

### RF-4: Gestión de la carta de productos
El sistema debe permitir únicamente a **Administración** crear, consultar, editar, desactivar y eliminar productos sin historial de la carta, manejando únicamente nombre único, precio unitario (decimal con hasta 2 decimales, mayor que cero e impuestos ya incluidos) y disponibilidad (*Activo* o *Desactivado*).
- **Criterios de aceptación (EARS):**
  - **CUANDO** un usuario de Administración actualiza el precio o desactiva un producto de la carta, el sistema debe aplicar el cambio de inmediato en la carta disponible para nuevos pedidos y nuevos agregados.
  - **SI** se intenta crear o editar un producto con nombre vacío o duplicado (ignorando mayúsculas, minúsculas y espacios extras), o con precio menor o igual a cero o más de 2 decimales, **ENTONCES** el sistema debe rechazar el guardado indicando el error.
  - **MIENTRAS** existan pedidos (abiertos o cerrados) que incluyan un producto cuyo precio es modificado posteriormente en la carta, el sistema debe conservar intacto el precio unitario registrado originalmente en cada plato ya pedido.
  - **MIENTRAS** un producto figure en cualquier pedido previo (abierto, cerrado o anulado), **CUANDO** Administración solicite retirarlo de la carta, el sistema debe únicamente **desactivarlo** (ocultándolo para nuevos pedidos o nuevos agregados, permitiendo que los platos ya pedidos sigan su flujo en Cocina y Caja y conservando intactos el historial y los reportes) e impedir su eliminación física.
  - **MIENTRAS** un producto nunca haya sido incluido en ningún pedido, **CUANDO** Administración solicite eliminarlo, el sistema debe permitir su eliminación física definitiva.

### RF-5: Apertura y toma de pedidos por mesa
El sistema debe permitir al **Mozo** visualizar el tablero de mesas activas (estado de mesa, estado del pedido abierto, avance y subtotal) y abrir exactamente un pedido abierto por mesa mediante confirmación directa (sin borradores temporales previos), cambiando automáticamente la mesa a *Ocupada*.
- **Criterios de aceptación (EARS):**
  - **MIENTRAS** una mesa se encuentre *Activa* y en estado *Libre*, **CUANDO** un Mozo registra directamente un pedido con al menos un producto *Activo* de la carta y cantidades enteras mayores o iguales a 1, el sistema debe guardar el pedido en estado *Pendiente* (con todos sus platos en *No preparado* y el precio unitario vigente capturado en cada línea) y cambiar automáticamente el estado de la mesa a *Ocupada*.
  - **SI** un Mozo intenta abrir un segundo pedido en una mesa que ya tiene un pedido abierto (incluyendo intentos concurrentes de dos mozos sobre la misma mesa), **ENTONCES** el sistema debe rechazar la segunda operación al guardar indicando que la mesa ya cuenta con una comanda activa.
  - **SI** un Mozo intenta registrar un pedido sin platos, con alguna cantidad menor o igual a cero o no entera, o con una mesa desactivada o producto desactivado, **ENTONCES** el sistema debe rechazar el registro y mostrar un mensaje de error de validación.

### RF-6: Modificación y anulación de pedidos antes de entrega
El sistema debe permitir al **Mozo** ajustar pedidos abiertos mediante confirmación directa (agregando platos nuevos o editando/quitando platos en *No preparado*), así como anular el pedido completo cuando ningún plato haya iniciado preparación.
- **Criterios de aceptación (EARS):**
  - **MIENTRAS** un plato del pedido se encuentre en estado *No preparado*, **CUANDO** el Mozo modifica su cantidad (entero mayor o igual a 1) o lo retira del pedido (conservando al menos un plato restante), el sistema debe actualizar directamente el pedido y recalcular su subtotal acumulado.
  - **MIENTRAS** el pedido no esté en estado *Entregado*, *Cerrado* ni *Anulado*, **CUANDO** el Mozo agrega un producto *Activo* con cantidad entera mayor o igual a 1:
    - si ya existe una línea de ese mismo producto en estado *No preparado*, el sistema debe sumar la cantidad sobre esa línea existente (conservando el precio unitario registrado en dicha línea);
    - si las líneas previas de ese producto están en *En preparación* o *Completado* (o no existe en el pedido), el sistema debe crear una nueva línea independiente en estado *No preparado* con el precio vigente de la carta.
  - **MIENTRAS** el pedido se encuentre en estado *Completado* (aún no marcado como *Entregado*), **CUANDO** el Mozo agregue un nuevo plato en *No preparado*, el sistema debe cambiar automáticamente el estado global del pedido a *En preparación* hasta que todos los platos queden nuevamente completados.
  - **SI** el Mozo intenta modificar la cantidad o eliminar un plato que ya está en estado *En preparación* o *Completado* (incluyendo si Cocina lo inició segundos antes en concurrencia), **ENTONCES** el sistema debe revalidar el estado al guardar, rechazar el cambio e informar que el plato ya fue tomado por cocina.
  - **SI** el Mozo intenta quitar el último plato restante de un pedido dejándolo con cero platos, **ENTONCES** el sistema debe impedir guardar el pedido vacío e indicar que debe conservar al menos un plato o anular el pedido.
  - **MIENTRAS** todos los platos del pedido estén en estado *No preparado* (pedido en *Pendiente*), **CUANDO** el Mozo solicita anular el pedido, el sistema debe marcar el pedido como *Anulado* (conservando fecha/hora y detalle únicamente para registro interno), cambiar la mesa a *Libre* y excluir el pedido de los reportes de ventas.
  - **SI** al menos un plato del pedido ya pasó a *En preparación* o *Completado*, o si el pedido ya está *Entregado*, *Cerrado* o *Anulado*, y el Mozo intenta anularlo, **ENTONCES** el sistema debe bloquear la anulación con un mensaje explicativo.

### RF-7: Seguimiento y actualización de preparación en cocina
El sistema debe mostrar a **Cocina** únicamente los pedidos en estado *Pendiente* y *En preparación* ordenados del más antiguo al más reciente, permitiendo avanzar obligatoriamente paso a paso el estado en bloque de cada línea de plato (*No preparado* → *En preparación* → *Completado*) y reflejando automáticamente el estado del pedido.
- **Criterios de aceptación (EARS):**
  - **CUANDO** Cocina inicia la preparación de una línea de plato en estado *No preparado*, el sistema debe cambiar dicha línea en bloque a *En preparación* y, si el pedido estaba en *Pendiente*, actualizar el estado del pedido a *En preparación*.
  - **CUANDO** Cocina marca una línea de plato en estado *En preparación* como *Completado*, el sistema debe actualizar dicha línea en bloque y verificar todas las líneas del pedido.
  - **CUANDO** todos los platos del pedido alcanzan el estado *Completado*, el sistema debe cambiar automáticamente el estado del pedido a *Completado*.
  - **SI** se intenta saltar de *No preparado* directamente a *Completado* omitiendo *En preparación*, retroceder el estado de un plato o retroceder manualmente el estado de un pedido, **ENTONCES** el sistema debe bloquear la transición e informar que el cambio de estado es inválido.
  - **SI** ocurre una doble transición concurrente sobre la misma línea de plato en Cocina, **ENTONCES** el sistema debe validar el estado vigente al guardar y rechazar la operación redundante o inválida con un aviso claro.

### RF-8: Confirmación de entrega del pedido en mesa
El sistema debe exigir que el **Mozo** confirme la entrega física del pedido completo antes de habilitar su cobro en Caja.
- **Criterios de aceptación (EARS):**
  - **MIENTRAS** un pedido se encuentre en estado *Completado*, **CUANDO** el Mozo lo marca como entregado, el sistema debe cambiar el estado del pedido a *Entregado* y habilitarlo para cobro en Caja.
  - **SI** un Mozo intenta marcar como *Entregado* un pedido que se encuentra en estado *Pendiente*, *En preparación*, *Entregado*, *Cerrado* o *Anulado*, **ENTONCES** el sistema debe rechazar la acción indicando el estado actual que la impide.

### RF-9: Cobro, cierre de cuenta y liberación de mesa
El sistema debe permitir únicamente a **Caja** consultar los pedidos en estado *Entregado*, cobrarlos calculando el total como la suma de `cantidad × precio_unitario_registrado` (impuestos ya incluidos), registrar un método de pago de la lista fija (*Efectivo*, *Tarjeta*, *Yape/Plin* o *Transferencia*), cerrar la cuenta y liberar la mesa.
- **Criterios de aceptación (EARS):**
  - **MIENTRAS** un pedido se encuentre en estado *Entregado*, **CUANDO** Caja selecciona un método de pago válido (*Efectivo*, *Tarjeta*, *Yape/Plin* o *Transferencia*) y confirma el cobro de la comanda, el sistema debe registrar la fecha/hora de cierre, el método de pago y el total cobrado, pasar el pedido a estado *Cerrado* (inmutable) y cambiar automáticamente la mesa asociada a *Libre*.
  - **SI** Caja intenta cobrar o cerrar un pedido en estado *Pendiente*, *En preparación*, *Completado* (sin marcar como *Entregado*), *Cerrado* o *Anulado* (incluyendo doble cobro concurrente de dos cajeros), **ENTONCES** el sistema debe validar el estado al guardar, bloquear el cierre y mostrar el estado actual que lo impide.
  - **SI** Caja intenta cerrar una cuenta sin seleccionar un método de pago válido de la lista permitida, **ENTONCES** el sistema debe impedir el cierre y solicitar el método de pago.
  - **MIENTRAS** un pedido se encuentre en estado *Cerrado* o *Anulado*, el sistema debe impedir cualquier edición o agregado de platos, cantidades, importes, método de pago o estados.

### RF-10: Reportes de ventas para administración
El sistema debe proporcionar únicamente a **Administración** una vista de reporte de ventas filtrable por fecha de cobro/cierre en Caja, basada exclusivamente en comandas en estado *Cerrado*.
- **Criterios de aceptación (EARS):**
  - **CUANDO** Administración consulta el reporte sin ingresar fechas, el sistema debe aplicar por defecto el día actual (desde las 00:00 hasta las 23:59).
  - **CUANDO** Administración consulta el reporte indicando una fecha inicial y una fecha final válidas (incluyendo rangos de un solo día), el sistema debe filtrar por la fecha/hora de cierre en Caja desde las 00:00 de la fecha inicial hasta las 23:59 de la fecha final y mostrar: el **monto total vendido**, la **cantidad de comandas cerradas** y el **listado de platos vendidos ordenado de mayor a menor por unidades vendidas** (desempatando por mayor monto recaudado).
  - **El sistema debe** excluir de los cálculos y listados del reporte los pedidos en estado *Pendiente*, *En preparación*, *Completado*, *Entregado* y *Anulado*, omitir los productos con cero ventas en el rango consultado e incluir productos que registraron ventas cerradas en ese rango aunque luego hayan sido desactivados de la carta.
  - **SI** Administración ingresa una fecha inicial posterior a la fecha final, **ENTONCES** el sistema debe rechazar la consulta e indicar que el rango de fechas es inválido.
  - **CUANDO** no existan comandas cerradas en el rango seleccionado, el sistema debe mostrar totales en cero, lista vacía de platos vendidos y un mensaje informativo sin errores.

---

## 5. Requisitos no funcionales
- **RNF-1 (Idioma único de negocio):** Toda la interfaz, estados, etiquetas, validaciones y mensajes de error o confirmación (incluidos los mensajes estándar de autenticación y validación de formularios) deben presentarse en español claro y consistente con el rubro del restaurante.
- **RNF-2 (Seguridad de acceso):** Ninguna pantalla u operación funcional debe quedar accesible sin autenticación previa ni permitir acciones fuera del rol vigente del usuario autenticado, aplicando de inmediato desactivaciones y cambios de rol.
- **RNF-3 (Integridad financiera e histórica):** Los precios y totales monetarios deben manejarse con precisión decimal exacta (2 decimales) y ninguna operación posterior (edición de precios, desactivación de productos o desactivación de mesas) debe alterar el detalle, los importes ni los reportes históricos de comandas cerradas.
- **RNF-4 (Trazabilidad interna):** Toda comanda cerrada o anulada debe conservar fecha/hora y detalle completo para auditoría interna y respaldo de datos; las comandas cerradas respaldan los reportes de ventas (`RF-10`) mientras las anuladas permanecen registradas sin computarse como ventas.
- **RNF-5 (Usabilidad operativa y operación síncrona simple):** Los flujos principales (abrir pedido, avanzar plato en cocina, entregar y cobrar) deben presentarse con estados visibles sin ambigüedad y confirmarse directamente en cada envío sin depender de borradores temporales ni actualizaciones automáticas sin recargar la página.

---

## 6. Casos límite
- **Último plato eliminado al editar pedido:** Si un pedido está abierto con platos en *No preparado* y el mozo intenta quitar el único plato restante dejándolo con cero platos, el sistema impide guardar un pedido vacío y solicita conservar al menos un plato o anular el pedido.
- **Agregado de producto repetido según estado de línea:** Si el mozo agrega un producto que ya existe en *No preparado*, la cantidad se suma en esa misma línea; si las líneas previas de ese producto están en *En preparación* o *Completado*, se crea una línea nueva independiente en *No preparado*.
- **Agregado de nuevo plato en pedido ya *Completado*:** Si todos los platos de un pedido estaban *Completado* (antes de *Entregado*) y el mozo agrega un nuevo plato (*No preparado*), el pedido vuelve automáticamente a *En preparación* hasta completar también el nuevo plato.
- **Edición concurrente Mozo vs. Cocina o Caja:** Si un mozo intenta modificar o quitar un plato que segundos antes fue puesto en *En preparación* por Cocina, o agregar platos mientras Caja cierra la cuenta, el sistema revalida el estado vigente al guardar y rechaza la operación con un aviso claro.
- **Doble apertura de mesa o doble cobro concurrente:** Si dos mozos abren simultáneamente un pedido sobre la misma mesa *Libre*, o dos cajeros intentan cobrar al mismo tiempo el mismo pedido *Entregado*, solo la primera confirmación tiene éxito y la segunda es rechazada al guardar.
- **Salto o retroceso de estado en Cocina:** Cualquier intento de pasar un plato directamente de *No preparado* a *Completado* sin pasar por *En preparación*, o de retroceder manualmente un plato/pedido de estado, es bloqueado.
- **Acciones sobre estados terminales o repetidos:** Intentar marcar nuevamente como *Entregado* un pedido ya *Entregado*/*Cerrado*/*Anulado*, cobrar un pedido ya *Cerrado*/*Anulado*, o anular un pedido *Anulado*/*Entregado*/*Cerrado*, es rechazado sin modificar datos.
- **Edición o retiro de mesa *Ocupada* o con historial:** Mientras una mesa está *Ocupada*, Administración no puede editar su identificador/capacidad ni desactivarla/eliminarla. Al quedar *Libre*, si tuvo pedidos previos solo puede desactivarse conservando el historial; solo si nunca tuvo pedidos puede eliminarse físicamente.
- **Cambio de precio o desactivación de producto ya presente en pedidos abiertos:** Los platos ya agregados en pedidos abiertos conservan el precio capturado al pedirse y pueden finalizar su flujo en Cocina y Caja si el producto se desactiva luego; el cambio aplica de inmediato solo para nuevas líneas o nuevos pedidos.
- **Desactivación o cambio de rol de usuario en sesión activa:** Si Administración desactiva una cuenta o modifica su rol mientras ese usuario está operando, el nuevo estado o restricción aplica de inmediato en la siguiente acción del usuario.
- **Unicidad insensible a mayúsculas y espacios:** Duplicados como `"Mesa 1"` vs `"mesa 1"`, o nombres repetidos de usuarios/productos con distinta capitalización o espacios extras, son rechazados.
- **Consultas de reporte con casos borde:** Rangos sin comandas cerradas muestran `0` en ventas/comandas y lista vacía; rangos invertidos muestran error; consultas sin fechas usan el día actual; un único día (`inicio == fin`) incluye todo ese día; productos con `0` ventas se omiten y productos desactivados con ventas previas en el rango sí aparecen en el listado ordenado.

---

## 7. Fuera de alcance
Quedan explícitamente **fuera de este MVP**:
- Registro público de usuarios o recuperación automática de contraseñas por correo electrónico.
- Pedidos para llevar, reparto a domicilio o integración con aplicaciones de reparto.
- Reservas de mesas y gestión de listas de espera.
- División de cuentas por comensal, cuentas parciales o unión/cambio de mesas.
- Devolución, reemplazo o cancelación parcial de platos que ya ingresaron a *En preparación* o *Completado*.
- Categorías o variantes complejas de productos en la carta.
- Catálogo administrable de métodos de pago (en el MVP la lista es fija).
- Tablero operativo en tiempo real de pedidos en curso para Administración.
- Control de inventario, existencias de ingredientes o descuento de insumos por receta.
- Cálculo separado de impuestos, descuentos, cupones, promociones o propinas.
- Integración con pasarelas de cobro electrónico o terminales de pago bancarios.
- Impresión física automática de comandas impresas en cocina/caja y emisión de comprobantes electrónicos.
- Actualizaciones automáticas en tiempo real sin recargar la página (avisos instantáneos o refresco automático continuo).

---

## 8. Criterios de finalización
La funcionalidad del MVP se considerará completa y lista para pasar a validación cuando se cumpla todo lo siguiente:
1. Los 4 roles (*Mozo*, *Cocina*, *Caja* y *Administración*) pueden iniciar y cerrar sesión y operar exclusivamente sus funciones permitidas, aplicando cambios de rol o desactivación de inmediato.
2. El flujo completo de punta a punta funciona sin errores: crear usuarios/mesas/productos (*Administración*) → abrir pedido y ajustar platos (*Mozo*) → preparar y completar platos paso a paso (*Cocina*) → marcar entregado (*Mozo*) → cobrar con método de pago fijo y liberar mesa (*Caja*) → reflejar venta en reporte (*Administración*).
3. Se verifican mediante pruebas automatizadas en verde tanto los **flujos CRUD positivos y transiciones válidas** (`RF-1` a `RF-10`), los **cálculos exactos de totales y reportes**, como **todos los casos de error, bloqueo, concurrencia y casos límite** definidos en las secciones 4 y 6.
4. Todos los textos visibles al usuario, etiquetas y mensajes estándar o de error están en español y cumplen íntegramente con las reglas de la constitución del proyecto.

---

## 9. Dudas abiertas
Sin dudas abiertas pendientes: todas las ambigüedades, contradicciones y casos límite identificados en la auditoría fueron resueltos e incorporados en esta especificación.
