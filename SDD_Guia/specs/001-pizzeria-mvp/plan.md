# Plan Técnico de Implementación: Pizzería Django MVP

**Especificación base:** [spec.md](file:///C:/Users/YoannGR/Documents/Pizzeria_Django/SDD_Guia/specs/001-pizzeria-mvp/spec.md)  
**Constitución del proyecto:** [constitution.md](file:///C:/Users/YoannGR/Documents/Pizzeria_Django/SDD_Guia/Docs/constitution.md)  
**Guía operativa:** [AGENTS.md](file:///C:/Users/YoannGR/Documents/Pizzeria_Django/SDD_Guia/AGENTS.md)

---

## 1. Verificación de cumplimiento constitucional

| Principio | Decisión técnica de este plan |
|---|---|
| **1. Simplicidad del stack** | Se utiliza exclusivamente **Python 3.14.5 + Django 6.1.3** (MVT clásico), **Templates HTML5** y **CSS puro**. Cero paquetes externos adicionales en `.venv`, cero DRF y cero frameworks JS/CSS. Toda interacción (apertura de pedidos, edición, avance en cocina, cobro y filtros) funciona con formularios HTML5 síncronos (`GET`/`POST` con CSRF). |
| **2. Spec antes que código** | Todos los módulos, modelos, servicios, vistas y pruebas se trazan directamente a `RF-1`–`RF-10`, `RNF-1`–`RNF-5` y la Sección 6 de `spec.md`, sin añadir funcionalidades fuera del alcance definido. |
| **3. Lógica separada de interfaz** | Reglas de negocio, validaciones de estado, cálculos `Decimal` y bloqueos de concurrencia viven en **modelos** (`models.py`) y **servicios** (`servicios.py` / `servicios/`). Las vistas (`views`) únicamente validan formularios, invocan servicios, manejan mensajes flash y renderizan/redirigen. Los templates HTML5 solo presentan datos. |
| **4. Política de tests** | Toda regla de negocio, flujo CRUD positivo/negativo, transición de estado, concurrencia y flujo completo de punta a punta se cubre con pruebas automatizadas en `django.test.TestCase`, validando con `python manage.py check` y `python manage.py test`. |
| **5. Persistencia de datos** | Todo dato se persiste mediante **Django ORM y migraciones versionadas** (SQLite en local y configurable para PostgreSQL en producción vía `settings.py`). Prohibido SQL crudo (`raw()`, `cursor.execute()`) y prohibido guardar carritos o estado de negocio en sesión, memoria o archivos. |
| **6. Idioma español** | Identificadores propios (apps, modelos, campos, funciones, servicios, formularios, rutas URL, pruebas), comentarios, plantillas HTML y mensajes estándar o de error van en español. Se ajusta `LANGUAGE_CODE` en `settings.py`. |

---

## 2. Decisiones arquitectónicas clave

1. **Organización en 2 aplicaciones Django cohesivas (`cuentas` y `pizzeria`):**
   - `cuentas`: autenticación, cierre de sesión, redirección por rol, middleware de verificación inmediata de sesión/rol y CRUD de usuarios/contraseñas (`RF-1`, `RF-2`).
   - `pizzeria`: dominio del salón (mesas, carta de productos, pedidos, cocina, entrega, caja y reportes en `RF-3`–`RF-10`).
   - Esta división evita dependencias circulares entre múltiples micro-apps y mantiene el código simple y legible para mantenimiento por estudiantes de 4.º ciclo.
2. **Modelo de usuario estándar (`User`) + `PerfilUsuario` (`OneToOneField`):**
   - Como `db.sqlite3` ya tiene aplicadas las migraciones iniciales de `django.contrib.auth` y `admin`, extender `User` mediante `PerfilUsuario` (almacenando el `rol`) evita conflictos de historial de migraciones y aprovecha hashing de contraseñas, sesiones y `is_active` nativos de Django.
   - La unicidad insensible a mayúsculas y espacios del nombre de usuario (`RF-2`) y la longitud mínima de 8 caracteres se validan en la capa de formularios y servicios de `cuentas`.
3. **Middleware para efecto inmediato al desactivar o cambiar rol (`RF-1`):**
   - Cada petición autenticada pasa por `VerificarSesionActivaMiddleware`, que consulta en base de datos el estado `is_active` y el `rol` actual del usuario. Si fue desactivado o quedó sin perfil, cierra su sesión en ese instante (`logout`) y lo redirige al inicio de sesión con mensaje en español. Si su rol cambió, los decoradores de autorización evalúan el rol vigente leído de la base de datos en esa misma petición.
4. **Integridad en base de datos + concurrencia atómica (`RF-3`–`RF-9`):**
   - **Unicidad normalizada en DB:** `Mesa.identificador_normalizado` y `Producto.nombre_normalizado` guardan el texto recortado, con espacios colapsados y en minúsculas con `unique=True`, garantizando rechazo a nivel de ORM/DB para `"Mesa 1"` vs `"mesa 1"`.
   - **Máximo un pedido abierto por mesa (`RF-5`):** `UniqueConstraint` parcial sobre `Pedido(mesa)` con condición `estado__in=['PENDIENTE', 'EN_PREPARACION', 'COMPLETADO', 'ENTREGADO']` (soportado nativamente en SQLite y PostgreSQL).
   - **Protección de historial (`RF-3`, `RF-4`, `RNF-3`):** `on_delete=models.PROTECT` en `Pedido.mesa` y `DetallePedido.producto`, además de instantáneas (`nombre_producto` y `precio_unitario`) copiadas en `DetallePedido` al crearse cada línea.
   - **Atomicidad:** Todas las mutaciones de estado, ediciones concurrentes y cobros se ejecutan dentro de `@transaction.atomic` usando `select_for_update()` (bloqueo en fila en PostgreSQL y serialización transaccional + restricciones únicas en SQLite).
5. **Interfaz HTML5 + CSS puro sin JavaScript (`RF-5`, `RF-6`):**
   - Al abrir pedido en una mesa libre, el formulario lista los productos activos con un campo numérico entero (`min="0"`, valor inicial `0`); en el servidor solo se incorporan los productos con cantidad `>= 1` y se rechaza si no se seleccionó ninguno o si algún valor es inválido.
   - En la edición de un pedido abierto, las líneas en `NO_PREPARADO` muestran formulario de actualización de cantidad (`min="1"`) y botón de retiro; las líneas `EN_PREPARACION` o `COMPLETADO` solo muestran su etiqueta de estado sin controles de edición; y un formulario inferior permite seleccionar producto activo + cantidad `>= 1` para agregar platos nuevos.

---

## 3. Estructura de archivos propuesta

```text
Pizzeria_django/
├── Pizzeria_django/
│   ├── settings.py              # Configuración: LANGUAGE_CODE, TIME_ZONE, apps, templates, static, DB configurable
│   └── urls.py                  # Enrutamiento raíz hacia cuentas y pizzeria
├── cuentas/
│   ├── migrations/
│   ├── admin.py                 # Registro básico en admin (opcional/consulta)
│   ├── apps.py
│   ├── decoradores.py           # @requiere_rol(*roles) y redirección por rol
│   ├── forms.py                 # Formularios en español: login, alta/edición usuario, cambio contraseña
│   ├── middleware.py            # VerificarSesionActivaMiddleware (desactivación/cambio de rol inmediato)
│   ├── models.py                # RolUsuario (TextChoices), PerfilUsuario
│   ├── servicios.py             # ErrorDominio, crear/editar/desactivar usuarios y protección último admin
│   ├── tests.py                 # Pruebas unitarias e integración de RF-1 y RF-2
│   ├── urls.py                  # /iniciar-sesion/, /cerrar-sesion/, /administracion/usuarios/...
│   └── views.py                 # Vistas finas de autenticación y gestión de usuarios
├── pizzeria/
│   ├── migrations/
│   ├── admin.py
│   ├── apps.py
│   ├── forms.py                 # Formularios en español: Mesa, Producto, FiltroReporte, Cobro, EdiciónPlato
│   ├── models.py                # Mesa, Producto, Pedido, DetallePedido y enums de estado/pago
│   ├── servicios/
│   │   ├── __init__.py          # Reexportación limpia y ErrorDominio compartido
│   │   ├── mesas.py             # CRUD mesas, bloqueo si ocupada, desactivación si hay historial
│   │   ├── carta.py             # CRUD productos, desactivación si hay pedidos, baja física si nunca usado
│   │   ├── pedidos.py           # Abrir, agregar, editar/quitar, anular, avanzar cocina, entregar, cobrar
│   │   └── reportes.py          # Consulta filtrada por fecha de cierre y ranking de platos vendidos
│   ├── vistas/
│   │   ├── __init__.py
│   │   ├── administracion.py    # Vistas CRUD mesas, carta y reportes
│   │   ├── mozo.py              # Tablero de mesas, abrir pedido, editar/anular y entregar
│   │   ├── cocina.py            # Tablero FIFO de pedidos pendientes/en preparación y avance de platos
│   │   └── caja.py              # Tablero de pedidos entregados y registro de cobro/cierre
│   ├── tests/
│   │   ├── __init__.py
│   │   ├── test_modelos.py      # Constraints DB, normalización, totales Decimal
│   │   ├── test_servicios.py    # Reglas de negocio, máquina de estados, bloqueos y concurrencia
│   │   ├── test_vistas.py       # Autorización por rol, CRUDs, mensajes en español, códigos 200/302/403
│   │   └── test_flujo_e2e.py    # Flujo completo Admin -> Mozo -> Cocina -> Mozo -> Caja -> Reporte
│   └── urls.py                  # Rutas en español para administración, mozo, cocina y caja
├── templates/
│   ├── base.html                # Layout principal, barra de navegación por rol y mensajes flash
│   ├── 403.html                 # Página amigable en español para permisos insuficientes
│   ├── cuentas/
│   │   ├── iniciar_sesion.html
│   │   └── usuarios/            # lista.html, formulario.html, restablecer_contrasena.html
│   └── pizzeria/
│       ├── administracion/      # mesas_lista.html, mesa_form.html, carta_lista.html, producto_form.html, reportes.html
│       ├── mozo/                # tablero_mesas.html, abrir_pedido.html, detalle_pedido.html
│       ├── cocina/              # tablero_cocina.html
│       └── caja/                # tablero_caja.html, cobrar_pedido.html
└── static/
    └── css/
        └── estilos.css          # CSS puro responsive y limpio para tableros, estados y formularios
```

---

## 4. Configuración del proyecto (`Pizzeria_django/settings.py` y `urls.py`)

- **Internacionalización (`RNF-1`, `RF-10`):**
  - `LANGUAGE_CODE = 'es-pe'` (o `'es'`, asegurando mensajes nativos de Django y validadores de contraseña en español).
  - `TIME_ZONE = 'America/Lima'` y `USE_TZ = True` para cortes exactos de día (`00:00`–`23:59`) en reportes.
- **Plantillas y estáticos:**
  - `TEMPLATES[0]['DIRS'] = [BASE_DIR / 'templates']`
  - `STATIC_URL = 'static/'` y `STATICFILES_DIRS = [BASE_DIR / 'static']`
- **Autenticación y Middleware:**
  - `LOGIN_URL = 'cuentas:iniciar_sesion'`
  - Agregar `'cuentas.middleware.VerificarSesionActivaMiddleware'` después de `AuthenticationMiddleware` y `MessageMiddleware`.
- **Base de datos (`Principio 5`):**
  - Por defecto SQLite (`BASE_DIR / 'db.sqlite3'`).
  - Configuración opcional vía variables de entorno (`os.environ.get`) para cambiar a `django.db.backends.postgresql` en producción sin modificar código ni instalar dependencias durante desarrollo local. *(Nota: al desplegar con PostgreSQL en producción, deberá actualizarse primero la spec si se requiere autorizar el driver `psycopg` según el Principio 1).*

---

## 5. Diseño de datos y migraciones

### 5.1 App `cuentas`

| Modelo | Campos principales | Restricciones / Reglas |
|---|---|---|
| `PerfilUsuario` | `usuario` (`OneToOneField(User, CASCADE, related_name='perfil')`), `rol` (`CharField(20)` choices: `MOZO`, `COCINA`, `CAJA`, `ADMINISTRACION`) | `User.is_active` determina si la cuenta está activa. Validación en servicio impide `username` duplicado con `iexact` y exige contraseña `>= 8` caracteres. |

### 5.2 App `pizzeria`

| Modelo | Campos principales | Restricciones / Reglas |
|---|---|---|
| `Mesa` | `identificador` (`CharField(30)`), `identificador_normalizado` (`CharField(30, unique=True)`), `capacidad` (`PositiveIntegerField`, `MinValueValidator(1)`), `estado_operativo` (`LIBRE`, `OCUPADA`, default `LIBRE`), `activa` (`BooleanField(default=True)`), `creada_en` (`DateTimeField`) | `identificador_normalizado` se calcula en `save()` colapsando espacios y aplicando `.lower()`. Nunca se edita `estado_operativo` desde formularios de Mesa. |
| `Producto` | `nombre` (`CharField(100)`), `nombre_normalizado` (`CharField(100, unique=True)`), `precio` (`DecimalField(max_digits=8, decimal_places=2)`, `MinValueValidator(Decimal('0.01'))`), `activo` (`BooleanField(default=True)`), `creado_en` (`DateTimeField`) | `nombre_normalizado` en minúsculas sin espacios extra. Precio siempre `> 0` con hasta 2 decimales (impuestos incluidos). |
| `Pedido` | `mesa` (`ForeignKey(Mesa, PROTECT)`), `mozo` (`ForeignKey(User, PROTECT)`), `cajero` (`ForeignKey(User, PROTECT, null=True)`), `estado` (`PENDIENTE`, `EN_PREPARACION`, `COMPLETADO`, `ENTREGADO`, `CERRADO`, `ANULADO`), `metodo_pago` (`EFECTIVO`, `TARJETA`, `YAPE_PLIN`, `TRANSFERENCIA`, `blank=True`), `total_cobrado` (`DecimalField(10, 2, null=True)`), `creado_en`, `cerrado_en` (`null=True`), `anulado_en` (`null=True`) | `UniqueConstraint(fields=['mesa'], condition=Q(estado__in=['PENDIENTE', 'EN_PREPARACION', 'COMPLETADO', 'ENTREGADO']), name='unico_pedido_abierto_por_mesa')`. Índice sobre `(estado, cerrado_en)` para acelerar reportes `RF-10`. |
| `DetallePedido` | `pedido` (`ForeignKey(Pedido, CASCADE, related_name='detalles')`), `producto` (`ForeignKey(Producto, PROTECT)`), `nombre_producto` (`CharField(100)`), `precio_unitario` (`DecimalField(8, 2)`), `cantidad` (`PositiveIntegerField`, `MinValueValidator(1)`), `estado` (`NO_PREPARADO`, `EN_PREPARACION`, `COMPLETADO`), `creado_en` | Instantáneas `nombre_producto` y `precio_unitario` fijadas al momento de crear la línea (`RF-4`, `RF-5`, `RF-6`). Propiedad `subtotal` devuelve `Decimal` exacto (`cantidad * precio_unitario`). |

### 5.3 Máquina de estados de `Pedido` y `DetallePedido`

```mermaid
stateDiagram-v2
    [*] --> PENDIENTE: Mozo abre pedido (todos los platos NO_PREPARADO)
    PENDIENTE --> ANULADO: Mozo anula (todos los platos NO_PREPARADO) -> Mesa LIBRE
    PENDIENTE --> EN_PREPARACION: Cocina inicia 1er plato (NO_PREPARADO -> EN_PREPARACION)
    EN_PREPARACION --> COMPLETADO: Todos los platos alcanzan COMPLETADO
    COMPLETADO --> EN_PREPARACION: Mozo agrega plato nuevo (NO_PREPARADO) antes de ENTREGADO
    COMPLETADO --> ENTREGADO: Mozo confirma entrega
    ENTREGADO --> CERRADO: Caja registra pago y cierra cuenta -> Mesa LIBRE
```

- **Transiciones de `DetallePedido`:** únicamente `NO_PREPARADO` → `EN_PREPARACION` → `COMPLETADO`. Prohibido saltar pasos (`NO_PREPARADO` → `COMPLETADO`) y prohibido retroceder.
- **Transiciones de `Pedido`:** solo las mostradas en el diagrama; prohibido retroceder manualmente desde Cocina, Mozo o Caja. Un pedido `CERRADO` o `ANULADO` es completamente inmutable.

---

## 6. Capa de servicios y control de acceso

### 6.1 Excepción y patrón de comunicación Servicio → Vista
- Se define una excepción de dominio única (`ErrorReglaNegocio(Exception)` en `servicios`) con mensaje legible en español.
- Las vistas invocan funciones de `servicios` dentro de bloques `try/except ErrorReglaNegocio`; ante fallo de negocio muestran el mensaje con `django.contrib.messages.error` (o error de formulario) y nunca modifican el estado en base de datos.

### 6.2 Contratos principales de servicios

| Módulo | Funciones clave | Reglas críticas garantizadas |
|---|---|---|
| `cuentas/servicios.py` | `crear_usuario`, `editar_usuario`, `restablecer_contrasena`, `cambiar_estado_usuario` | Unicidad `username` con `iexact`; contraseña `>= 8` caracteres; `transaction.atomic()` impide autodesactivación del admin actual o dejar `0` administradores activos (`RolUsuario.ADMINISTRACION` con `is_active=True`). |
| `pizzeria/servicios/mesas.py` | `crear_mesa`, `editar_mesa`, `retirar_o_eliminar_mesa` | Normaliza identificador; bloquea edición o retiro si `estado_operativo == OCUPADA`; si `mesa.pedidos.exists()` desactiva (`activa=False`), caso contrario ejecuta `mesa.delete()`. |
| `pizzeria/servicios/carta.py` | `crear_producto`, `editar_producto`, `retirar_o_eliminar_producto` | Normaliza nombre; valida `precio > 0` con 2 decimales; si `producto.detalles_pedido.exists()` desactiva (`activo=False`), caso contrario ejecuta `producto.delete()`. |
| `pizzeria/servicios/pedidos.py` | `abrir_pedido`, `agregar_platos`, `editar_cantidad_plato`, `quitar_plato`, `anular_pedido`, `iniciar_preparacion_plato`, `completar_plato`, `marcar_entregado`, `cobrar_y_cerrar` | Uso de `transaction.atomic()` + `select_for_update()`. Revalida estado en BD al guardar para bloquear concurrencia (doble apertura, edición de plato ya en cocina, doble cobro, agregar plato mientras caja cierra). Maneja fusión en línea `NO_PREPARADO` o creación de línea nueva, cálculo exacto de `total_cobrado` y liberación de `Mesa` a `LIBRE`. |
| `pizzeria/servicios/reportes.py` | `generar_reporte_ventas(fecha_inicio, fecha_fin)` | Por defecto usa `timezone.localdate()` en ambos extremos; valida `fecha_inicio <= fecha_fin`; filtra `estado == CERRADO` en rango `[inicio 00:00, fin+1d 00:00)` en zona horaria local; agrega `total_vendido`, `cantidad_comandas` y listado ordenado por `-unidades_vendidas`, `-monto_recaudado`, `nombre_producto`. |

---

## 7. Rutas URL, vistas y plantillas HTML5

| Rol | Rutas principales (en español) | Responsabilidad de la vista |
|---|---|---|
| **Público / Auth** | `/iniciar-sesion/`, `/cerrar-sesion/` | Redirige a vista principal si ya está autenticado; `POST` de login/logout con mensajes en español. |
| **Administración** | `/administracion/usuarios/...`, `/administracion/mesas/...`, `/administracion/carta/...`, `/administracion/reportes/` | Formularios CRUD estándar, confirmaciones de desactivación/eliminación y filtros `GET` de reportes. Sin tablero operativo en tiempo real. |
| **Mozo** | `/mozo/mesas/`, `/mozo/mesas/<id>/abrir-pedido/`, `/mozo/pedidos/<id>/`, `/mozo/pedidos/<id>/agregar/`, `/mozo/pedidos/<id>/platos/<detalle_id>/editar/`, `/mozo/pedidos/<id>/platos/<detalle_id>/quitar/`, `/mozo/pedidos/<id>/anular/`, `/mozo/pedidos/<id>/entregar/` | Tablero con estado de mesas activas, progreso de platos y subtotal; formularios HTML5 síncronos para crear, ajustar, anular y entregar. |
| **Cocina** | `/cocina/`, `/cocina/platos/<detalle_id>/avanzar/` | Lista `PENDIENTE` y `EN_PREPARACION` ordenados por `creado_en` ascendente; botón `POST` paso a paso según estado actual de cada línea. |
| **Caja** | `/caja/`, `/caja/pedidos/<id>/cobrar/` | Lista pedidos en `ENTREGADO` con desglose de líneas y total; formulario `POST` con selector fijo de método de pago para cerrar cuenta. |

---

## 8. Matriz de trazabilidad (`spec.md` → Plan)

| Requisito | Módulo / Capa responsable | Pruebas objetivo (`TestCase`) |
|---|---|---|
| `RF-1`, `RNF-2` | `cuentas/views.py`, `cuentas/middleware.py`, `cuentas/decoradores.py` | Login válido/inválido/inactivo, logout, redirección si autenticado, `403` entre roles, revocación inmediata al desactivar o cambiar rol. |
| `RF-2` | `cuentas/servicios.py`, `cuentas/forms.py`, `cuentas/views.py` | Alta/edición/reset password (`>=8`), unicidad `iexact`, bloqueo autodesactivación y último admin, permitir desactivar otros roles. |
| `RF-3` | `pizzeria/models.py` (`Mesa`), `pizzeria/servicios/mesas.py` | Creación (`LIBRE`), unicidad normalizada (`Mesa 1`/`mesa 1`), bloqueo edición/baja si `OCUPADA`, desactivación si hay historial vs borrado físico si sin historial. |
| `RF-4` | `pizzeria/models.py` (`Producto`), `pizzeria/servicios/carta.py` | Precio `> 0` (2 decimales), unicidad normalizada, reflejo inmediato en carta, preservación de precio en pedidos abiertos/cerrados, desactivación si fue usado. |
| `RF-5` | `pizzeria/models.py` (`Pedido`), `pizzeria/servicios/pedidos.py`, `vistas/mozo.py` | Apertura directa (`PENDIENTE`, mesa `OCUPADA`), rechazo vacío/`<=0`/no entero/producto inactivo/mesa inactiva, rechazo doble pedido y concurrencia. |
| `RF-6` | `pizzeria/servicios/pedidos.py`, `vistas/mozo.py` | Edición/retiro en `NO_PREPARADO`, fusión en línea `NO_PREPARADO` vs línea nueva, retorno `COMPLETADO`→`EN_PREPARACION` al agregar plato, bloqueo si último plato o ya en cocina, anulación antes de preparación. |
| `RF-7` | `pizzeria/servicios/pedidos.py`, `vistas/cocina.py` | Orden FIFO en tablero (`PENDIENTE`/`EN_PREPARACION`), avance paso a paso bloqueando salto y retroceso, transición automática del pedido, concurrencia cocina. |
| `RF-8` | `pizzeria/servicios/pedidos.py`, `vistas/mozo.py` | `COMPLETADO`→`ENTREGADO`; rechazo en `PENDIENTE`, `EN_PREPARACION`, `ENTREGADO`, `CERRADO`, `ANULADO`. |
| `RF-9` | `pizzeria/servicios/pedidos.py`, `vistas/caja.py` | Cálculo `Decimal`, método de pago fijo obligatorio, `CERRADO` inmutable con `cerrado_en` y mesa a `LIBRE`; bloqueo si no `ENTREGADO` o doble cobro concurrente. |
| `RF-10`, `RNF-4` | `pizzeria/servicios/reportes.py`, `vistas/administracion.py` | Defecto hoy, filtro inclusivo por `cerrado_en`, rango invertido, 0 ventas, orden unidades/monto, inclusión de desactivados, exclusión de abiertos/anulados. |
| `RNF-1`, `RNF-3`, `RNF-5` | `settings.py`, `templates/`, `forms.py`, `servicios/` | Mensajes estándar y de error en español, exactitud `Decimal`, operación completa sin JS ni borradores en sesión. |

---

## 9. Estrategia de pruebas y verificación

### 9.1 Cobertura de pruebas automatizadas (`django.test.TestCase`)
1. **`cuentas/tests.py`:** Autenticación, middleware de efecto inmediato, permisos por rol (`403`), CRUD de usuarios, validación de contraseñas (`< 8` caracteres) y protección del último administrador.
2. **`pizzeria/tests/test_modelos.py`:** Normalización única en `Mesa` y `Producto`, `UniqueConstraint` de pedido abierto por mesa, protección `PROTECT` ante borrado con historial, y aritmética `Decimal`.
3. **`pizzeria/tests/test_servicios.py`:** Reglas positivas, negativas y todos los casos límite de `RF-3` a `RF-10` (incluyendo saltos inválidos, retrocesos, último plato, agregado sobre `COMPLETADO`, edición concurrente simulada, anulación y reportes).
4. **`pizzeria/tests/test_vistas.py`:** Pruebas con `self.client` para todos los endpoints CRUD positivos y negativos, redirecciones, formularios inválidos y verificación de textos en español.
5. **`pizzeria/tests/test_flujo_e2e.py`:** Escenario integral desde alta por Administración → toma y edición por Mozo → preparación en Cocina → entrega por Mozo → cobro en Caja → verificación exacta en reporte de Administración.

### 9.2 Comandos de validación por cada etapa de implementación
```powershell
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test
```

---

## 10. Secuencia incremental de implementación sugerida (para `tasks.md` / ejecución)

1. **Fase 1 — Base del proyecto y autenticación (`cuentas`):** configurar `settings.py`, plantillas base, CSS puro, `PerfilUsuario`, middleware, decoradores, login/logout y CRUD de usuarios (`RF-1`, `RF-2`) + sus `TestCase`.
2. **Fase 2 — Modelos y catálogos (`pizzeria`):** modelos `Mesa`, `Producto`, `Pedido`, `DetallePedido`, migraciones iniciales, servicios y vistas CRUD de Mesas y Carta (`RF-3`, `RF-4`) + sus `TestCase`.
3. **Fase 3 — Flujo operativo de pedidos y cocina:** servicios, formularios y vistas de Mozo (apertura, edición, anulación) y Cocina (`RF-5`, `RF-6`, `RF-7`) + sus `TestCase`.
4. **Fase 4 — Entrega, Caja, Reportes y E2E:** servicios y vistas de Entrega (`RF-8`), Caja (`RF-9`) y Reportes (`RF-10`), prueba integral E2E y verificación final completa (`makemigrations --check`, `check`, `test`).
