# Plan de Tareas (Tasks): Pizzería Django MVP

**Especificación:** [spec.md](file:///C:/Users/YoannGR/Documents/Pizzeria_Django/SDD_Guia/specs/001-pizzeria-mvp/spec.md)  
**Plan técnico:** [plan.md](file:///C:/Users/YoannGR/Documents/Pizzeria_Django/SDD_Guia/specs/001-pizzeria-mvp/plan.md)  
**Constitución:** [constitution.md](file:///C:/Users/YoannGR/Documents/Pizzeria_Django/SDD_Guia/Docs/constitution.md)

> **Regla de ejecución:** Ninguna tarea se da por terminada sin sus pruebas `django.test.TestCase` asociadas y la ejecución limpia de `manage.py check`, `manage.py makemigrations --check --dry-run` y `manage.py test`.

---

## Fase 1 — Base del proyecto, plantillas y autenticación/usuarios (`cuentas`)

- [x] **T-01: Crear apps y configurar `Pizzeria_django/settings.py` y `urls.py`**
  - **Alcance:** `RNF-1`, `RNF-3`, `Principios 1, 5 y 6`
  - **Detalle:** Crear las aplicaciones `cuentas` y `pizzeria`, registrarlas en `INSTALLED_APPS`, configurar `LANGUAGE_CODE = 'es-pe'`, `TIME_ZONE = 'America/Lima'`, `USE_TZ = True`, `TEMPLATES[0]['DIRS'] = [BASE_DIR / 'templates']`, `STATICFILES_DIRS = [BASE_DIR / 'static']`, `LOGIN_URL = 'cuentas:iniciar_sesion'` y soporte opcional de PostgreSQL por variables de entorno manteniendo SQLite por defecto. Conectar rutas en `Pizzeria_django/urls.py`.
  - **Verificación:** `.\.venv\Scripts\python.exe manage.py check` sin errores ni advertencias.

- [x] **T-02: Crear plantillas base y hoja de estilos CSS puro**
  - **Alcance:** `RNF-1`, `RNF-5`, `Principios 1 y 6`
  - **Detalle:** Crear `templates/base.html` (barra de navegación condicionada al rol vigente, formulario `POST` con CSRF para cierre de sesión, bloque de mensajes flash en español), `templates/403.html` y `static/css/estilos.css` (CSS puro sin frameworks externos ni JavaScript).
  - **Verificación:** Revisión manual de ausencia de frameworks CSS/JS y validación en pruebas de vista (T-05).

- [x] **T-03: Implementar modelo `PerfilUsuario` (`RolUsuario`) y migración inicial de `cuentas`**
  - **Alcance:** `RF-1`, `RF-2`, `Principio 5`
  - **Detalle:** Definir en `cuentas/models.py` `RolUsuario(TextChoices)` (`MOZO`, `COCINA`, `CAJA`, `ADMINISTRACION`) y `PerfilUsuario` con `OneToOneField(User, CASCADE, related_name='perfil')`. Generar y aplicar migración inicial.
  - **Verificación:** `makemigrations cuentas`, `migrate`, `makemigrations --check --dry-run`.

- [x] **T-04: Implementar lógica de negocio y formularios de `cuentas`**
  - **Alcance:** `RF-1`, `RF-2`, `RNF-1`, `Principios 3 y 6`
  - **Detalle:**
    - En `cuentas/servicios.py`: `ErrorDominio` (o `ErrorReglaNegocio`), `crear_usuario`, `editar_usuario`, `restablecer_contrasena`, `cambiar_estado_usuario` y `obtener_ruta_inicio_por_rol`. Validar unicidad de `username` ignorando mayúsculas/minúsculas y espacios extremos, contraseña `>= 8` caracteres, y bloqueo atómico (`@transaction.atomic`) contra autodesactivación del administrador actual o dejar `0` cuentas `ADMINISTRACION` activas (permitiendo desactivar los demás roles).
    - En `cuentas/forms.py`: formularios en español para inicio de sesión, alta/edición de usuario y restablecimiento de contraseña.
  - **Verificación:** Pruebas `TestCase` en `cuentas/tests.py` para todas las reglas positivas y de error de `RF-2`.

- [x] **T-05: Implementar middleware de sesión activa, decoradores de rol, vistas y rutas de `cuentas`**
  - **Alcance:** `RF-1`, `RF-2`, `RNF-2`, `Principios 3 y 4`
  - **Detalle:**
    - `cuentas/middleware.py`: `VerificarSesionActivaMiddleware` consultando en base de datos `User.is_active` y `perfil.rol` en cada petición; si la cuenta fue desactivada o carece de perfil, ejecutar `logout` y redirigir al login con mensaje en español.
    - `cuentas/decoradores.py`: `@requiere_rol(*roles)` devolviendo HTTP `403` (`403.html`) si el rol vigente no coincide.
    - `cuentas/views.py`, `cuentas/urls.py` y plantillas en `templates/cuentas/`: inicio de sesión (redirige si ya autenticado), cierre de sesión `POST`, y CRUD completo de usuarios y contraseñas para Administración.
  - **Verificación:** `.\.venv\Scripts\python.exe manage.py test cuentas` (cubriendo login válido/inválido/inactivo, logout, redirecciones, `403` entre roles, efecto inmediato al desactivar o cambiar rol en sesión abierta y CRUD de usuarios).

---

## Fase 2 — Modelos del dominio `pizzeria`, Mesas y Carta (`pizzeria`)

- [x] **T-06: Implementar modelos `Mesa`, `Producto`, `Pedido`, `DetallePedido` y migración inicial de `pizzeria`**
  - **Alcance:** `RF-3` a `RF-10`, `RNF-3`, `RNF-4`, `Principio 5`
  - **Detalle:** Definir en `pizzeria/models.py`:
    - Enums `EstadoMesa`, `EstadoPedido`, `EstadoDetalle`, `MetodoPago` (`EFECTIVO`, `TARJETA`, `YAPE_PLIN`, `TRANSFERENCIA`).
    - `Mesa` (`identificador`, `identificador_normalizado` único, `capacidad >= 1`, `estado_operativo`, `activa`, `creada_en`).
    - `Producto` (`nombre`, `nombre_normalizado` único, `precio` `Decimal(8,2) >= 0.01`, `activo`, `creado_en`).
    - `Pedido` (`mesa` con `PROTECT`, `mozo` con `PROTECT`, `cajero` null con `PROTECT`, `estado`, `metodo_pago`, `total_cobrado`, `creado_en`, `cerrado_en`, `anulado_en`, `UniqueConstraint` parcial `unico_pedido_abierto_por_mesa`, índice `(estado, cerrado_en)`).
    - `DetallePedido` (`pedido` `CASCADE`, `producto` `PROTECT`, `nombre_producto`, `precio_unitario`, `cantidad >= 1`, `estado`, `creado_en` y propiedad `subtotal`).
  - **Verificación:** `makemigrations pizzeria`, `migrate`, `makemigrations --check --dry-run` y pruebas en `pizzeria/tests/test_modelos.py` (normalización única, restricción de 1 pedido abierto por mesa, `PROTECT` e importes `Decimal`).

- [x] **T-07: Implementar servicios, formularios, vistas y plantillas CRUD de Mesas**
  - **Alcance:** `RF-3`, `Sección 6`, `Principios 3, 4 y 6`
  - **Detalle:**
    - `pizzeria/servicios/mesas.py`: `crear_mesa`, `editar_mesa`, `retirar_o_eliminar_mesa` (bloquea edición/retiro si `OCUPADA`; desactiva `activa=False` si tiene historial; elimina físicamente solo si nunca tuvo pedidos).
    - `pizzeria/forms.py` (`FormularioMesa` sin exponer `estado_operativo`), `pizzeria/vistas/administracion.py`, `pizzeria/urls.py` y templates `mesas_lista.html`, `mesa_form.html`.
  - **Verificación:** Pruebas `TestCase` en `test_servicios.py` y `test_vistas.py` cubriendo duplicados (`"Mesa 1"` / `"mesa 1"`), capacidad `<= 0` o no entera, bloqueo en `OCUPADA`, desactivación con historial y eliminación física sin historial.

- [x] **T-08: Implementar servicios, formularios, vistas y plantillas CRUD de Carta de Productos**
  - **Alcance:** `RF-4`, `RNF-3`, `Sección 6`, `Principios 3, 4 y 6`
  - **Detalle:**
    - `pizzeria/servicios/carta.py`: `crear_producto`, `editar_producto`, `retirar_o_eliminar_producto` (valida `precio > 0` con hasta 2 decimales y unicidad normalizada; desactiva `activo=False` si existe en cualquier pedido; elimina físicamente solo si nunca fue usado).
    - `pizzeria/forms.py` (`FormularioProducto`), `pizzeria/vistas/administracion.py`, `pizzeria/urls.py` y templates `carta_lista.html`, `producto_form.html`.
  - **Verificación:** Pruebas `TestCase` en `test_servicios.py` y `test_vistas.py` cubriendo cambio inmediato en carta, preservación de precios capturados en pedidos abiertos y cerrados, desactivación con flujo en curso y borrado sin historial.

---

## Fase 3 — Flujo operativo de Mozo y Cocina (`RF-5`, `RF-6`, `RF-7`, `RF-8`)

- [x] **T-09: Implementar servicios transaccionales de pedidos para Mozo**
  - **Alcance:** `RF-5`, `RF-6`, `RF-8`, `Sección 6`, `Principios 3 y 5`
  - **Detalle:** En `pizzeria/servicios/pedidos.py` con `@transaction.atomic` y `select_for_update()`:
    - `abrir_pedido(mesa_id, mozo, items)`: valida mesa activa y `LIBRE`, mínimo 1 ítem activo con cantidad entera `>= 1`, captura `nombre_producto` y `precio_unitario`, pasa mesa a `OCUPADA`, maneja `IntegrityError` concurrente con error legible.
    - `agregar_platos(pedido_id, items)`: permitido salvo en `ENTREGADO`/`CERRADO`/`ANULADO`; suma en línea `NO_PREPARADO` existente (conservando precio de línea) o crea nueva línea independiente; si el pedido estaba `COMPLETADO`, pasa a `EN_PREPARACION`.
    - `editar_cantidad_plato` y `quitar_plato`: solo si la línea sigue en `NO_PREPARADO` (revalidación al guardar frente a concurrencia con Cocina); impide dejar el pedido con 0 platos.
    - `anular_pedido`: solo si todas las líneas están en `NO_PREPARADO` (`PENDIENTE`); registra `anulado_en`, cambia a `ANULADO` y libera la mesa a `LIBRE`.
    - `marcar_entregado`: solo desde `COMPLETADO`; rechaza con mensaje de estado actual si está en `PENDIENTE`, `EN_PREPARACION`, `ENTREGADO`, `CERRADO` o `ANULADO`.
  - **Verificación:** Pruebas unitarias en `pizzeria/tests/test_servicios.py` para cada regla, bloqueo y caso de concurrencia.

- [x] **T-10: Implementar servicios transaccionales de preparación para Cocina**
  - **Alcance:** `RF-7`, `Sección 6`, `Principios 3 y 5`
  - **Detalle:** En `pizzeria/servicios/pedidos.py`:
    - `obtener_pedidos_cocina()`: retorna pedidos `PENDIENTE` y `EN_PREPARACION` ordenados por `creado_en` ascendente con sus detalles.
    - `iniciar_preparacion_plato(detalle_id)` y `completar_plato(detalle_id)`: validan transición paso a paso (`NO_PREPARADO` → `EN_PREPARACION` → `COMPLETADO`) con `select_for_update()`; prohíben saltos directos y retrocesos manuales; actualizan automáticamente `Pedido` (`PENDIENTE` → `EN_PREPARACION` al iniciar el primer plato; a `COMPLETADO` cuando todos los detalles llegan a `COMPLETADO`); rechazan doble transición concurrente.
  - **Verificación:** Pruebas unitarias en `pizzeria/tests/test_servicios.py` cubriendo orden FIFO, transiciones válidas, saltos bloqueados, retrocesos bloqueados y concurrencia.

- [x] **T-11: Implementar formularios, vistas y plantillas de Mozo y Cocina**
  - **Alcance:** `RF-5`, `RF-6`, `RF-7`, `RF-8`, `RNF-1`, `RNF-5`
  - **Detalle:**
    - `pizzeria/vistas/mozo.py` + `templates/pizzeria/mozo/` (`tablero_mesas.html`, `abrir_pedido.html`, `detalle_pedido.html`): tablero de mesas activas con estado, progreso de platos y subtotal; apertura síncrona por cantidades numéricas enteras en productos activos (sin JS ni sesión temporal); edición/retiro inline solo en líneas `NO_PREPARADO`; agregado de platos; botones `POST` de anulación y entrega.
    - `pizzeria/vistas/cocina.py` + `templates/pizzeria/cocina/tablero_cocina.html`: tablero FIFO con acciones `POST` paso a paso según estado de cada plato.
  - **Verificación:** Pruebas de vista con `self.client` en `pizzeria/tests/test_vistas.py` validando permisos de rol, flujos exitosos, entradas inválidas y mensajes en español.

---

## Fase 4 — Caja, Reportes, Pruebas E2E y Validación Integral (`RF-9`, `RF-10`)

- [x] **T-12: Implementar servicio, formulario, vistas y plantillas de Caja**
  - **Alcance:** `RF-9`, `RNF-3`, `Sección 6`, `Principios 3, 4 y 5`
  - **Detalle:**
    - En `pizzeria/servicios/pedidos.py`: `cobrar_y_cerrar(pedido_id, cajero, metodo_pago)` en `@transaction.atomic` validando estado `ENTREGADO` y método válido en `MetodoPago`; calcula total exacto `Decimal` desde `detalles`, guarda `total_cobrado`, `metodo_pago`, `cajero`, `cerrado_en`, marca `CERRADO` (inmutable) y libera la mesa a `LIBRE`; rechaza `PENDIENTE`, `EN_PREPARACION`, `COMPLETADO`, `CERRADO`, `ANULADO` y doble cobro concurrente.
    - `pizzeria/forms.py` (`FormularioCobro`), `pizzeria/vistas/caja.py`, `templates/pizzeria/caja/` (`tablero_caja.html`, `cobrar_pedido.html`).
  - **Verificación:** Pruebas en `test_servicios.py` y `test_vistas.py` cubriendo cobro, inmutabilidad posterior, liberación de mesa, rechazo por estado y concurrencia.

- [x] **T-13: Implementar servicio, formulario, vista y plantilla de Reportes de Administración**
  - **Alcance:** `RF-10`, `RNF-3`, `RNF-4`, `Sección 6`
  - **Detalle:**
    - `pizzeria/servicios/reportes.py`: `generar_reporte_ventas(fecha_inicio, fecha_fin)` usando `timezone.localdate()` por defecto si no se envían fechas; valida `fecha_inicio <= fecha_fin`; filtra `estado == CERRADO` sobre `cerrado_en` en rango inclusivo `00:00`–`23:59` local; calcula `total_vendido`, `cantidad_comandas` y platos ordenados descendentemente por unidades vendidas (desempate por monto recaudado), excluyendo `0` ventas e incluyendo productos desactivados con ventas en el período, sin contar pedidos abiertos ni `ANULADO`.
    - `pizzeria/forms.py` (`FormularioFiltroReporte`), `pizzeria/vistas/administracion.py`, `templates/pizzeria/administracion/reportes.html`.
  - **Verificación:** Pruebas en `test_servicios.py` y `test_vistas.py` para día actual por defecto, rango de un solo día, rango invertido, cero resultados, desempates, desactivados y exclusión de anulados/abiertos.

- [x] **T-14: Suite integral E2E y auditoría final de calidad constitucional**
  - **Alcance:** `Sección 8` de `spec.md`, `constitution.md` (Principios 1–6)
  - **Detalle:**
    - `pizzeria/tests/test_flujo_e2e.py`: recorrido completo HTTP autenticado entre los 4 roles (`Administración` → `Mozo` → `Cocina` → `Mozo` → `Caja` → `Administración`), más prueba de cambio de precio en catálogo respetando pedidos abiertos/cerrados y revocación inmediata de sesión.
    - Revisión PEP8, ausencia de SQL crudo/estado en sesión/paquetes externos/JS externo, y consistencia 100% en español.
  - **Verificación final obligatoria:**
    - `.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run`
    - `.\.venv\Scripts\python.exe manage.py check`
    - `.\.venv\Scripts\python.exe manage.py test` (100% de pruebas en verde)
