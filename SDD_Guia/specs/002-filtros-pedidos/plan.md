# Plan Técnico de Implementación: Capacidades de Filtrado, Consulta, Ordenamiento, Paginación y Exportación

**Especificación base:** [spec.md](file:///C:/Users/YoannGR/Documents/Pizzeria_Django/SDD_Guia/specs/002-filtros-pedidos/spec.md)  
**Especificación previa (MVP):** [001-pizzeria-mvp/spec.md](file:///C:/Users/YoannGR/Documents/Pizzeria_Django/SDD_Guia/specs/001-pizzeria-mvp/spec.md)  
**Constitución del proyecto:** [constitution.md](file:///C:/Users/YoannGR/Documents/Pizzeria_Django/SDD_Guia/Docs/constitution.md)  
**Guía operativa:** [AGENTS.md](file:///C:/Users/YoannGR/Documents/Pizzeria_Django/SDD_Guia/AGENTS.md)

---

## 1. Verificación de cumplimiento constitucional

| Principio | Decisión técnica de este plan |
|---|---|
| **1. Simplicidad del stack** | Se mantiene **Python 3.14.5 + Django 6.1.3** (MVT clásico), **Templates HTML5** y **CSS puro**, sin DRF ni frameworks JS/CSS. Con base en la autorización expresa de `002-filtros-pedidos/spec.md`, se incorporan únicamente **`openpyxl`** (generación nativa de Excel `.xlsx`) y **`fpdf2`** (generación nativa de PDF en Python puro sin binarios de sistema externos), usando `csv` de la librería estándar de Python para CSV. |
| **2. Spec antes que código** | Todos los filtros, reglas de alcance por rol, ordenamiento, paginación (10 por página), limpieza automática de selectores desactivados y exportaciones se trazan 1-a-1 a `RF-1`–`RF-8` y `RNF-1`–`RNF-5` de `002-filtros-pedidos/spec.md`. |
| **3. Lógica separada de interfaz** | Todo filtrado, validación de rangos y permisos de estado por rol, ordenamiento por lista blanca de columnas, cálculo aislado por producto en reportes y generación de CSV/Excel/PDF residen en servicios (`cuentas/servicios.py` y `pizzeria/servicios/`). Las vistas solo validan formularios `GET`, aplican `Paginator` y devuelven HTML o archivos descargables. Los templates solo renderizan y preservan parámetros `GET`. |
| **4. Política de tests** | Se amplían los `django.test.TestCase` existentes cubriendo filtros positivos, lógica `Y`, restricciones por rol, casos límite, ordenamiento, paginación y validación real de contenido en CSV, Excel y PDF, manteniendo en verde las 60 pruebas del MVP. |
| **5. Persistencia de datos** | Consultas 100 % mediante **Django ORM** (cero SQL crudo). Todos los filtros, ordenamiento y página actual viajan en query string `GET` sin guardar estado temporal en `request.session`. No se requieren cambios en modelos ni nuevas migraciones. |
| **6. Idioma español** | Todos los nuevos módulos, funciones, formularios, rutas URL, template tags, encabezados, mensajes y archivos exportados se redactan íntegramente en español. |

---

## 2. Decisiones arquitectónicas clave

1. **Cero cambios de esquema (sin nuevas migraciones):**
   - Los modelos existentes (`User`, `PerfilUsuario`, `Mesa`, `Producto`, `Pedido`, `DetallePedido`) e índices actuales (`idx_pedido_estado_cerrado`, campos normalizados únicos) cubren todas las consultas y filtros sin modificar tablas de base de datos ni romper compatibilidad con el MVP.
2. **Retrocompatibilidad total de funciones existentes:**
   - Las firmas actuales de `generar_reporte_ventas(fecha_inicio=..., fecha_fin=...)` y las vistas del MVP siguen aceptando llamadas sin los nuevos parámetros opcionales (todos con valores por defecto neutros), garantizando que las 60 pruebas previas y los tableros operativos de Mozo, Cocina y Caja sigan funcionando igual.
3. **Dependencias externas estrictamente acotadas (`RF-8`):**
   - `openpyxl` para `.xlsx`: librería pura Python sin dependencias compiladas, adecuada para Python 3.14.5 en Windows.
   - `fpdf2` para `.pdf`: librería pura Python sin requerir binarios nativos del sistema (evitando dependencias complejas como GTK en Windows), con cuidado explícito de normalizar caracteres especiales fuera de Latin-1/Windows-1252 (por ejemplo reemplazar guiones largos `—` por `-`) o usar soporte de texto seguro en español (tildes y `ñ`).
   - `csv` (librería estándar): codificado en `utf-8-sig` (BOM) para apertura directa con tildes y `ñ` en Microsoft Excel en español.
   - Se actualizará `requirements.txt` fijando las versiones instaladas tras probarlas en `.venv`.
4. **Seguridad y pureza en consultas, ordenamiento y exportación:**
   - **Lista blanca de ordenamiento:** ninguna clave de `?ordenar=` pasa directo a `.order_by()`; un diccionario explícito por vista mapea claves seguras hacia campos ORM y descarta claves inválidas regresando al orden por defecto.
   - **Anotación ORM de total en `Pedido`:** en `consultar_pedidos`, cada pedido se anota con `total_mostrado = Coalesce('total_cobrado', Sum(F('detalles__cantidad') * F('detalles__precio_unitario')), Decimal('0.00'))` en una sola consulta ORM, habilitando ordenamiento dinámico por `total` sin consultas N+1.
   - **Aislamiento de rol en `RF-4` y `RF-8`:** el servicio `consultar_pedidos` filtra siempre por rol (`Mozo` → `mozo=usuario`; `Cocina` → `PENDIENTE`/`EN_PREPARACION`; `Caja` → `ENTREGADO`/`CERRADO`; `Administración` → todos). Si un usuario busca por número de pedido un registro fuera de su rol/propiedad, la consulta filtrada devuelve 0 filas sin revelar si existe; si manipula un parámetro `estado` prohibido para su rol, se bloquea con `ErrorReglaNegocio`.
   - **Protección contra inyección de fórmulas:** cualquier celda textual que empiece con `=`, `+`, `-`, `@`, `\t` o `\r` en CSV/Excel se prefija con `'` antes de escribirse.
5. **Navegación síncrona sin JavaScript (preservación de filtros en paginación y ordenamiento):**
   - Se incorpora un template tag ligero (`pizzeria/templatetags/filtros_tags.py`) con `query_actualizado` que clona `request.GET`, actualiza los parámetros indicados (`ordenar`, `direccion`, `pagina`, `formato`) y elimina `pagina` cuando cambia el ordenamiento o se aplican/limpian filtros (regresando a página 1).
   - El selector *"Incluir desactivados en filtros"* (`RF-6`) funciona mediante un checkbox en el formulario `GET`. Al desmarcarse si existía un ID desactivado seleccionado en mesa/mozo/producto, el servicio limpia automáticamente ese criterio y retorna un aviso en `avisos` que la vista muestra vía `messages.info`.

---

## 3. Estructura de archivos nuevos y modificados

```text
Pizzeria_django/
├── requirements.txt                         # [MODIFICAR] Añadir openpyxl y fpdf2 autorizados en spec 002
├── cuentas/
│   ├── forms.py                             # [MODIFICAR] FormularioFiltroUsuarios
│   ├── servicios.py                         # [MODIFICAR] listar_usuarios_filtrados y limpieza/orden seguro
│   ├── views.py                             # [MODIFICAR] lista_usuarios con filtros GET y ordenamiento
│   └── tests.py                             # [MODIFICAR] Pruebas de RF-1 y ordenamiento en usuarios
├── pizzeria/
│   ├── forms.py                             # [MODIFICAR] FormularioFiltroMesas, FormularioFiltroCarta, FormularioConsultaPedidos, ampliar FormularioFiltroReporte
│   ├── templatetags/
│   │   ├── __init__.py                      # [NUEVO]
│   │   └── filtros_tags.py                  # [NUEVO] query_actualizado y url_ordenamiento
│   ├── servicios/
│   │   ├── __init__.py                      # [MODIFICAR] Reexportar nuevos servicios
│   │   ├── mesas.py                         # [MODIFICAR] listar_mesas_filtradas + validación rango capacidad
│   │   ├── carta.py                         # [MODIFICAR] listar_productos_filtrados + validación rango precio
│   │   ├── consultas.py                     # [NUEVO] consultar_pedidos con alcance por rol, RF-6 y ordenamiento
│   │   ├── reportes.py                      # [MODIFICAR] Ampliar generar_reporte_ventas (pago, mesa, mozo, producto, desactivados, orden)
│   │   └── exportacion.py                   # [NUEVO] Generación CSV, Excel (openpyxl) y PDF (fpdf2) + sanitización
│   ├── vistas/
│   │   ├── __init__.py                      # [MODIFICAR] Exportar nuevas vistas
│   │   ├── administracion.py                # [MODIFICAR] Filtros/orden en mesas y carta; filtros/paginación/orden/export en reportes
│   │   └── consultas.py                     # [NUEVO] consulta_pedidos y exportar_consulta_pedidos
│   ├── urls.py                              # [MODIFICAR] /pedidos/consulta/, /pedidos/consulta/exportar/, /administracion/reportes/exportar/
│   └── tests/
│       ├── test_servicios.py                # [MODIFICAR] Pruebas de filtros, rangos, RF-6, producto aislado y exportación
│       ├── test_vistas.py                   # [MODIFICAR] Pruebas HTTP de filtros, paginación (10/pag), ordenamiento, 403 y descargas
│       └── test_flujo_e2e.py                # [MODIFICAR] Prueba E2E de consulta multi-rol, reporte por producto y descarga CSV/Excel/PDF
├── templates/
│   ├── base.html                            # [MODIFICAR] Enlace "Consulta de Pedidos" visible para los 4 roles
│   ├── cuentas/usuarios/
│   │   └── lista.html                       # [MODIFICAR] Barra de filtros GET + encabezados ordenables
│   └── pizzeria/
│       ├── administracion/
│       │   ├── mesas_lista.html             # [MODIFICAR] Filtros GET + encabezados ordenables
│       │   ├── carta_lista.html             # [MODIFICAR] Filtros GET + encabezados ordenables
│       │   └── reportes.html                # [MODIFICAR] Filtros ampliados, toggle desactivados, nota producto, paginación, orden y botones CSV/Excel/PDF
│       ├── consultas/
│       │   └── consulta_pedidos.html        # [NUEVO] Pantalla de solo lectura con filtros por rol, ordenamiento, paginación y exportación (Admin/Caja)
│       └── parciales/
│           └── paginacion.html              # [NUEVO] Controles de paginación reutilizables (10 por página)
└── static/css/
    └── estilos.css                          # [MODIFICAR] Estilos para barra de filtros, encabezados ordenables y paginación
```

---

## 4. Diseño detallado de servicios y contratos

### 4.1 Utilidad compartida de ordenamiento y validación en `pizzeria/servicios/consultas.py` (y reutilizable en catálogos)
- **Validación de texto parcial:** `' '.join((valor or '').split())` — si queda vacío, no aplica filtro (`RF-1`–`RF-3`).
- **Mapeo seguro de ordenamiento:**
  ```python
  def resolver_orden(ordenar: str, direccion: str, columnas_validas: dict[str, str], defecto: tuple[str, ...]) -> tuple[tuple[str, ...], str, str]:
      """Devuelve tupla order_by ORM segura, columna activa y dirección normalizada ('asc'|'desc')."""
  ```
  - Si `ordenar` está en `columnas_validas`, ordena por `campo` (`asc`) o `f'-{campo}'` (`desc`) más desempate determinista (`'id'`).
  - Si `ordenar` no existe o está vacío, usa `defecto`.

### 4.2 Filtros de catálogos administrativos (`RF-1`, `RF-2`, `RF-3`)
- **`cuentas/servicios.py` → `listar_usuarios_filtrados`:**
  - Filtros: `busqueda` (`username__icontains`), `rol` (`perfil__rol`), `estado` (`'ACTIVO'` / `'DESACTIVADO'`).
  - Columnas ordenables: `usuario` (`username`), `rol` (`perfil__rol`), `estado` (`is_active`). Defecto: `('username',)`.
  - Sin paginación.
- **`pizzeria/servicios/mesas.py` → `listar_mesas_filtradas`:**
  - Filtros: `busqueda` (`identificador__icontains`), `estado_operativo` (`LIBRE` / `OCUPADA`), `disponibilidad` (`'ACTIVA'` / `'DESACTIVADA'`), `capacidad_min` y `capacidad_max` (enteros `>= 1`, validando `capacidad_min <= capacidad_max`).
  - Columnas ordenables: `identificador`, `capacidad`, `estado_operativo`, `activa`. Defecto: `('-activa', 'identificador')`.
  - Sin paginación.
- **`pizzeria/servicios/carta.py` → `listar_productos_filtrados`:**
  - Filtros: `busqueda` (`nombre__icontains`), `disponibilidad` (`'ACTIVO'` / `'DESACTIVADO'`), `precio_min` y `precio_max` (`Decimal > 0` con `<= 2` decimales, validando `precio_min <= precio_max`).
  - Columnas ordenables: `nombre`, `precio`, `activo`. Defecto: `('-activo', 'nombre')`.
  - Sin paginación.

### 4.3 Consulta de Pedidos por Rol (`RF-4`, `RF-6`, `RF-7`) — `pizzeria/servicios/consultas.py`
- **`ESTADOS_VISIBLES_POR_ROL`:**
  - `ADMINISTRACION`: todos los `EstadoPedido.values`
  - `MOZO`: todos los `EstadoPedido.values` (filtrando además `pedido.mozo == usuario`)
  - `COCINA`: `(EstadoPedido.PENDIENTE, EstadoPedido.EN_PREPARACION)`
  - `CAJA`: `(EstadoPedido.ENTREGADO, EstadoPedido.CERRADO)`
- **Validaciones:**
  - `numero_pedido`: si se informa, entero `>= 1`; caso contrario lanza `ErrorReglaNegocio`.
  - `estado`: si se informa y no está en `ESTADOS_VISIBLES_POR_ROL[rol]`, lanza `ErrorReglaNegocio` bloqueando la consulta.
  - `fecha_inicio`, `fecha_fin`: rango inclusivo local `00:00`–`23:59` sobre `creado_en`; soporta un solo extremo; rechaza `fecha_inicio > fecha_fin`.
- **Manejo de `incluir_desactivados` (`RF-6`):**
  - Si `incluir_desactivados` es `False` y el usuario envió un `mesa_id` de mesa `activa=False` o `mozo_id` de usuario `is_active=False` (o un `mozo_id` inexistente), limpia ese parámetro, agrega un aviso descriptivo en `avisos` y continúa devolviendo resultados coherentes con el selector activo.
  - Si `mesa_id` y `mozo_id` están vacíos y `incluir_desactivados=False`, **no excluye** pedidos históricos cuyas mesas o mozos fueron desactivados posteriormente.
- **Anotación y ordenamiento:**
  - Anota `total_mostrado` en ORM (`Coalesce('total_cobrado', Sum(F('detalles__cantidad') * F('detalles__precio_unitario'), output_field=DecimalField(max_digits=10, decimal_places=2)), Decimal('0.00'))`).
  - Columnas ordenables: `numero` (`id`), `mesa` (`mesa__identificador`), `mozo` (`mozo__username`), `estado` (`estado`), `creado_en`, `cerrado_en`, `metodo_pago`, `total` (`total_mostrado`). Defecto: `('-creado_en', '-id')`.
- **Paginación en vista (`pizzeria/vistas/consultas.py`):** `Paginator(resultado['pedidos'], 10)` (10 registros por página). Si `?pagina=` es inválida o fuera de rango, `Paginator.get_page` devuelve página segura y la vista emite un aviso informativo en español si la página solicitada fue corregida.

### 4.4 Ampliación de Reportes (`RF-5`, `RF-6`, `RF-7`) — `pizzeria/servicios/reportes.py`
- Parámetros ampliados (todos opcionales manteniendo compatibilidad 100 % con `001-pizzeria-mvp`):
  `generar_reporte_ventas(*, fecha_inicio=None, fecha_fin=None, metodo_pago='', mesa_id=None, mozo_id=None, producto_id=None, incluir_desactivados=False, ordenar='unidades', direccion='desc')`
- **Cálculo cuando `producto_id` está seleccionado:**
  - `pedidos_cerrados = pedidos_cerrados.filter(detalles__producto_id=producto_id).distinct()` → `cantidad_comandas = pedidos_cerrados.count()`.
  - `detalles_filtrados = DetallePedido.objects.filter(pedido__in=pedidos_cerrados, producto_id=producto_id)` → `total_vendido = detalles_filtrados.aggregate(Coalesce(Sum(monto_linea_expr), Decimal('0.00')))` y `platos_vendidos` agrupa únicamente esas líneas.
  - Retorna `producto_filtrado` (nombre o `None`) para mostrar la nota aclaratoria en `reportes.html` y en exportaciones.
- **Columnas ordenables de tabla de platos:** `producto` (`producto__nombre`), `unidades` (`unidades_vendidas`), `monto` (`monto_recaudado`). Defecto: `('-unidades_vendidas', '-monto_recaudado', 'producto__nombre')`.
- **Paginación en vista (`pizzeria/vistas/administracion.py`):** `Paginator(reporte['platos_vendidos'], 10)` cuando existan filas.

### 4.5 Exportación (`RF-8`) — `pizzeria/servicios/exportacion.py`
- Formatos aceptados: `'csv'`, `'excel'`, `'pdf'` (mapeados uniformemente; cualquier otro valor lanza `ErrorReglaNegocio`).
- Validación de vacío: si el listado a exportar tiene `0` registros (`len(filas) == 0` o `reporte['cantidad_comandas'] == 0`), lanza `ErrorReglaNegocio('No existen resultados para exportar con los filtros aplicados.')` sin generar descarga; la vista captura el error, muestra `messages.error` y redirige a la consulta conservando los filtros `GET`.
- Seguridad tabular (`CSV` y `Excel`): función `sanitizar_celda(valor)` antepone `'` a strings que inicien con `=`, `+`, `-`, `@`, `\t` o `\r`.
- **Contenidos exportados:**
  - *Consulta de pedidos (`Administración` y `Caja`):* `N.° de pedido`, `Mesa`, `Mozo`, `Estado`, `Fecha de creación`, `Fecha de cierre`, `Método de pago`, `Total (S/)` con **todos los registros filtrados y ordenados** (sin paginar).
  - *Reporte de ventas (`Administración`):* cabecera/bloque resumen (`Período`, `Filtros aplicados`, `Comandas cerradas`, `Total vendido`) + tabla completa de `platos_vendidos` (`Producto`, `Estado en carta`, `Unidades vendidas`, `Monto recaudado`) en el orden activo (sin paginar).
- **Seguridad por rol en vistas de exportación:**
  - `/pedidos/consulta/exportar/` decorada con `@requiere_rol(RolUsuario.ADMINISTRACION, RolUsuario.CAJA)` → devuelve HTTP `403` a `Mozo` y `Cocina`.
  - `/administracion/reportes/exportar/` decorada con `@requiere_rol(RolUsuario.ADMINISTRACION)`.

---

## 5. Matriz de trazabilidad (`002-filtros-pedidos/spec.md` → Plan)

| Requisito | Componentes responsables | Pruebas objetivo (`TestCase`) |
|---|---|---|
| `RF-1` | `cuentas/forms.py`, `cuentas/servicios.py`, `cuentas/views.py`, `templates/cuentas/usuarios/lista.html` | Filtros parcial/rol/estado con `Y`, solo espacios, limpiar filtros, vacío, `403` otros roles. |
| `RF-2` | `pizzeria/forms.py`, `pizzeria/servicios/mesas.py`, `pizzeria/vistas/administracion.py`, `mesas_lista.html` | Búsqueda parcial, estado operativo, disponibilidad, capacidad min/max, invertido/inválido, `403` otros roles. |
| `RF-3` | `pizzeria/forms.py`, `pizzeria/servicios/carta.py`, `pizzeria/vistas/administracion.py`, `carta_lista.html` | Búsqueda parcial, disponibilidad, precio min/max, >2 decimales/negativo/invertido, `403` otros roles. |
| `RF-4`, `RNF-2` | `pizzeria/servicios/consultas.py`, `pizzeria/vistas/consultas.py`, `consulta_pedidos.html` | Historial por defecto más reciente primero, alcance por rol (incluyendo mozo solo propios), búsqueda número ajeno sin fuga, bloqueo estado prohibido, rango creación y fechas inválidas, solo lectura. |
| `RF-5`, `RNF-4` | `pizzeria/servicios/reportes.py`, `pizzeria/vistas/administracion.py`, `reportes.html` | Defecto hoy, filtros método pago/mesa/mozo, cálculo aislado por producto + nota aclaratoria, exclusión no cerrados, fechas inválidas. |
| `RF-6` | `consultas.py`, `reportes.py`, `forms.py`, templates | Apagado mantiene historial en resultados generales, encendido muestra desactivados en selectores, desmarcar limpia filtro desactivado con aviso. |
| `RF-7` | `templatetags/filtros_tags.py`, `Paginator`, servicios | Orden asc/desc en 5 tablas preservando filtros, paginación a 10 en Consulta/Reporte, reset a página 1 al ordenar/filtrar, página inválida/fuera de rango. |
| `RF-8` | `pizzeria/servicios/exportacion.py`, `vistas/consultas.py`, `vistas/administracion.py` | Descarga CSV (`utf-8-sig`), Excel (`openpyxl` legible) y PDF (`fpdf2`), todo el conjunto filtrado, bloqueo si 0 resultados, `403` Mozo/Cocina, neutralización fórmulas `= + - @`. |

---

## 6. Secuencia incremental sugerida (para `tasks.md`)

1. **Fase 1 — Dependencias, utilidades transversales y filtros de catálogos (`RF-1`–`RF-3`, `RF-7` parcial):** instalar/fijar `openpyxl` y `fpdf2` en `requirements.txt`, crear `filtros_tags.py`, estilos CSS, parcial `paginacion.html`, e implementar filtros y ordenamiento dinámico en **Usuarios**, **Mesas** y **Carta** + sus pruebas.
2. **Fase 2 — Consulta dedicada de pedidos y toggle de desactivados (`RF-4`, `RF-6`, `RF-7`):** crear `servicios/consultas.py`, formulario, vista y plantilla `consulta_pedidos.html` con visibilidad estricta por rol, paginación (10/pág), ordenamiento dinámico, enlace en `base.html` + sus pruebas.
3. **Fase 3 — Ampliación del Reporte de ventas (`RF-5`, `RF-6`, `RF-7`):** ampliar `servicios/reportes.py`, `FormularioFiltroReporte`, `reportes_ventas` y `reportes.html` (incluyendo cálculo aislado por producto, toggle desactivados, ordenamiento y paginación a 10/pág) + sus pruebas.
4. **Fase 4 — Exportación CSV/Excel/PDF, E2E y validación final (`RF-8`):** crear `servicios/exportacion.py`, rutas/vistas de exportación para Administración y Caja, pruebas unitarias/HTTP de exportación + pruebas E2E integrales y auditoría constitucional completa (`makemigrations --check --dry-run`, `check`, `test`).
