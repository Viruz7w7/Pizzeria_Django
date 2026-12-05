# Plan de Tareas (Tasks): Capacidades de Filtrado, Consulta, Ordenamiento, Paginación y Exportación

**Especificación:** [spec.md](file:///C:/Users/YoannGR/Documents/Pizzeria_Django/SDD_Guia/specs/002-filtros-pedidos/spec.md)  
**Plan técnico:** [plan.md](file:///C:/Users/YoannGR/Documents/Pizzeria_Django/SDD_Guia/specs/002-filtros-pedidos/plan.md)  
**Constitución:** [constitution.md](file:///C:/Users/YoannGR/Documents/Pizzeria_Django/SDD_Guia/Docs/constitution.md)

> **Regla de ejecución:** Cada tarea incluye sus pruebas `django.test.TestCase` y solo se marca `[x]` tras pasar `manage.py check`, `manage.py makemigrations --check --dry-run` y `manage.py test`.

---

## Fase 1 — Dependencias, utilidades transversales y filtros de catálogos (`RF-1`–`RF-3`, `RF-7`)

- [x] **T-01: Instalar `openpyxl` y `fpdf2`, actualizar `requirements.txt` y crear utilidades transversales**
  - **Alcance:** `RF-7`, `RF-8`, `RNF-3`, `RNF-5`, `Principios 1 y 6`
  - **Detalle:** Instalar en `.venv` `openpyxl` y `fpdf2` (autorizados expresamente en `002-filtros-pedidos/spec.md`) y fijar versiones en `requirements.txt`. Crear `pizzeria/templatetags/__init__.py` y `pizzeria/templatetags/filtros_tags.py` (`query_actualizado` para preservar filtros al ordenar, paginar o exportar, y `url_ordenamiento`), crear `templates/pizzeria/parciales/paginacion.html` y ampliar `static/css/estilos.css` para barras de filtros, encabezados ordenables y paginación (CSS puro sin JavaScript).
  - **Verificación:** Importar `openpyxl` y `fpdf` en `.venv`, verificar ausencia de `<script>`/JS externo en plantillas y ejecutar `manage.py check`.

- [x] **T-02: Implementar filtros y ordenamiento dinámico en Gestión de Usuarios**
  - **Alcance:** `RF-1`, `RF-7`, `RNF-2`, `RNF-3`
  - **Detalle:** Agregar `listar_usuarios_filtrados` en `cuentas/servicios.py` (búsqueda parcial en `username` ignorando mayúsculas/espacios y tratando solo espacios como vacío, filtro por `rol` y `estado`, ordenamiento por lista blanca `usuario`/`rol`/`estado` con defecto `username`). Crear `FormularioFiltroUsuarios` en `cuentas/forms.py`, actualizar `lista_usuarios` en `cuentas/views.py` y actualizar `templates/cuentas/usuarios/lista.html` con formulario `GET`, botón limpiar filtros, mensaje vacío y encabezados ordenables (sin paginación).
  - **Verificación:** Pruebas `TestCase` en `cuentas/tests.py` para filtros individuales/combinados (`Y`), solo espacios, limpiar filtros, listado vacío, ordenamiento asc/desc y `403` para otros roles.

- [x] **T-03: Implementar filtros y ordenamiento dinámico en Gestión de Mesas**
  - **Alcance:** `RF-2`, `RF-7`, `RNF-2`, `RNF-3`
  - **Detalle:** Agregar `listar_mesas_filtradas` en `pizzeria/servicios/mesas.py` (búsqueda parcial en `identificador`, `estado_operativo`, `disponibilidad`, rango `capacidad_min`/`capacidad_max` enteros `>= 1` validando `capacidad_min <= capacidad_max`, ordenamiento seguro `identificador`/`capacidad`/`estado_operativo`/`activa` con defecto `-activa, identificador`). Crear `FormularioFiltroMesas` en `pizzeria/forms.py`, actualizar `lista_mesas` en `pizzeria/vistas/administracion.py` y actualizar `templates/pizzeria/administracion/mesas_lista.html` (sin paginación).
  - **Verificación:** Pruebas `TestCase` en `pizzeria/tests/test_servicios.py` y `pizzeria/tests/test_vistas.py` cubriendo lógica `Y`, extremos únicos de capacidad, rango invertido/no entero/`<= 0`, solo espacios, ordenamiento y `403`.

- [x] **T-04: Implementar filtros y ordenamiento dinámico en Gestión de la Carta de Productos**
  - **Alcance:** `RF-3`, `RF-7`, `RNF-2`, `RNF-3`
  - **Detalle:** Agregar `listar_productos_filtrados` en `pizzeria/servicios/carta.py` (búsqueda parcial en `nombre`, `disponibilidad`, rango `precio_min`/`precio_max` `Decimal > 0` con `<= 2` decimales validando `precio_min <= precio_max`, ordenamiento seguro `nombre`/`precio`/`activo` con defecto `-activo, nombre`). Crear `FormularioFiltroCarta` en `pizzeria/forms.py`, actualizar `lista_carta` en `pizzeria/vistas/administracion.py` y actualizar `templates/pizzeria/administracion/carta_lista.html` (sin paginación).
  - **Verificación:** Pruebas `TestCase` en `pizzeria/tests/test_servicios.py` y `pizzeria/tests/test_vistas.py` cubriendo lógica `Y`, extremos únicos de precio, precio `<= 0`/>2 decimales/invertido, solo espacios, ordenamiento y `403`.

---

## Fase 2 — Consulta dedicada de pedidos y selector de desactivados (`RF-4`, `RF-6`, `RF-7`)

- [ ] **T-05: Implementar servicio ORM `consultar_pedidos` con visibilidad por rol y manejo de desactivados**
  - **Alcance:** `RF-4`, `RF-6`, `RF-7`, `RNF-2`, `RNF-5`
  - **Detalle:** Crear `pizzeria/servicios/consultas.py` (y utilidades compartidas `resolver_orden`, `ESTADOS_VISIBLES_POR_ROL`) reexportando en `pizzeria/servicios/__init__.py`. Implementar `consultar_pedidos` aplicando alcance automático por rol (`ADMINISTRACION` todos; `MOZO` todos los estados pero solo sus propios pedidos; `COCINA` solo `PENDIENTE`/`EN_PREPARACION`; `CAJA` solo `ENTREGADO`/`CERRADO`), bloqueando estados prohibidos por rol, validando `numero_pedido` (`>= 1`) y rango de fechas sobre `creado_en` (`00:00`–`23:59` local), limpiando automáticamente filtros de mesa/mozo desactivado cuando `incluir_desactivados=False` con aviso informativo (`RF-6`), conservando historial general sin filtro específico, anotando `total_mostrado` y aplicando ordenamiento seguro (defecto `-creado_en, -id`).
  - **Verificación:** Pruebas unitarias en `pizzeria/tests/test_servicios.py` cubriendo los 4 roles, búsqueda por número ajeno sin revelar existencia, estados prohibidos, fechas inválidas, `RF-6` y ordenamiento por todas las columnas.

- [ ] **T-06: Implementar formulario, vista paginada (10/pág), plantilla de solo lectura y navegación de Consulta de Pedidos**
  - **Alcance:** `RF-4`, `RF-6`, `RF-7`, `RNF-1`, `RNF-3`
  - **Detalle:** Crear `FormularioConsultaPedidos` en `pizzeria/forms.py` (adaptado al rol y al toggle `incluir_desactivados`). Crear `pizzeria/vistas/consultas.py` (`consulta_pedidos` para los 4 roles con `Paginator(..., 10)` y manejo seguro de página inválida/fuera de rango), registrar `/pedidos/consulta/` en `pizzeria/urls.py`, crear `templates/pizzeria/consultas/consulta_pedidos.html` (solo lectura, todas las columnas de `RF-4`, encabezados ordenables, `paginacion.html` y botón limpiar) y añadir enlace `Consulta de Pedidos` en `templates/base.html` para los 4 roles.
  - **Verificación:** Pruebas HTTP en `pizzeria/tests/test_vistas.py` validando aislamiento por rol, solo lectura, paginación 10/pág, reset a página 1 al ordenar/filtrar, páginas inválidas/fuera de rango y limpieza automática de desactivados.

---

## Fase 3 — Ampliación del Reporte de Ventas (`RF-5`, `RF-6`, `RF-7`)

- [ ] **T-07: Ampliar servicio `generar_reporte_ventas` con filtros avanzados, cálculo por producto y ordenamiento**
  - **Alcance:** `RF-5`, `RF-6`, `RF-7`, `RNF-4`
  - **Detalle:** Ampliar `generar_reporte_ventas` en `pizzeria/servicios/reportes.py` manteniendo retrocompatibilidad de llamadas MVP (`fecha_inicio`, `fecha_fin`) y agregando `metodo_pago`, `mesa_id`, `mozo_id`, `producto_id`, `incluir_desactivados`, `ordenar` y `direccion`. Al filtrar por `producto_id`, calcular `total_vendido` exclusivamente con las líneas de ese producto en comandas cerradas coincidentes, `cantidad_comandas` con comandas cerradas que lo incluyen, y devolver `producto_filtrado`; aplicar limpieza automática con aviso si `incluir_desactivados=False`; soportar ordenamiento seguro (`producto`, `unidades`, `monto`).
  - **Verificación:** Pruebas en `pizzeria/tests/test_servicios.py` cubriendo combinaciones con `Y`, cálculo aislado cuando una comanda tiene varios productos, `incluir_desactivados`, ordenamiento, exclusión de no cerrados y retrocompatibilidad MVP.

- [ ] **T-08: Ampliar `FormularioFiltroReporte`, vista `reportes_ventas` (10/pág) y plantilla `reportes.html`**
  - **Alcance:** `RF-5`, `RF-6`, `RF-7`, `RNF-3`
  - **Detalle:** Ampliar `FormularioFiltroReporte` en `pizzeria/forms.py` (con selectores dinámicos según `incluir_desactivados`), actualizar `reportes_ventas` en `pizzeria/vistas/administracion.py` (paginación de 10 platos por página y avisos de limpieza/página inválida) y actualizar `templates/pizzeria/administracion/reportes.html` (nuevos filtros, checkbox `incluir_desactivados`, nota aclaratoria al filtrar por producto, encabezados ordenables y `paginacion.html`).
  - **Verificación:** Pruebas HTTP en `pizzeria/tests/test_vistas.py` validando filtros combinados, nota aclaratoria por producto, paginación a 10 platos/pág, ordenamiento y mensajes de error en español.

---

## Fase 4 — Exportación CSV/Excel/PDF, E2E y Validación Final (`RF-8`)

- [ ] **T-09: Implementar servicio `exportacion.py`, vistas de exportación y botones para Administración y Caja**
  - **Alcance:** `RF-8`, `RNF-2`, `RNF-3`, `Sección 6`
  - **Detalle:** Crear `pizzeria/servicios/exportacion.py` con exportación uniforme a **CSV** (`utf-8-sig`), **Excel** (`openpyxl` `.xlsx`) y **PDF** (`fpdf2`, controlando caracteres en español y formato tabular limpio), sanitización contra inyección de fórmulas (`=`, `+`, `-`, `@`, `\t`, `\r`), bloqueo si `0` resultados y descarga de todos los registros filtrados y ordenados (sin paginación), incluyendo bloque resumen + tabla en el reporte. Crear vistas `exportar_consulta_pedidos` (`@requiere_rol(ADMINISTRACION, CAJA)`) y `exportar_reporte_ventas` (`@requiere_rol(ADMINISTRACION)`), registrar sus rutas en `pizzeria/urls.py` y mostrar botones CSV/Excel/PDF en `consulta_pedidos.html` (solo Admin/Caja) y `reportes.html`.
  - **Verificación:** Pruebas unitarias y HTTP en `test_servicios.py` y `test_vistas.py` verificando contenido CSV (`utf-8-sig`), `.xlsx` legible con `openpyxl`, `%PDF` válido, neutralización de fórmulas, bloqueo con `0` resultados y `403` para Mozo y Cocina.

- [ ] **T-10: Pruebas integrales E2E de segunda iteración y auditoría final**
  - **Alcance:** `Sección 8` de `002-filtros-pedidos/spec.md`, `constitution.md` (Principios 1–6)
  - **Detalle:** Ampliar `pizzeria/tests/test_flujo_e2e.py` cubriendo el flujo HTTP completo con consulta multi-rol, filtros combinados, toggle de desactivados, paginación y ordenamiento, reporte filtrado por producto y descarga en CSV/Excel/PDF, verificando además no regresión sobre el MVP. Revisar PEP8, español integral y ausencia de SQL crudo, estado temporal de filtros en sesión o JS externo.
  - **Verificación final obligatoria:**
    - `.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run`
    - `.\.venv\Scripts\python.exe manage.py check`
    - `.\.venv\Scripts\python.exe manage.py test` (100 % en verde)
