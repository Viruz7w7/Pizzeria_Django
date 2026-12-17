# Plan de Tareas (Tasks): Renovación Integral de UX y Responsividad (`003-mejora-ux`)

**Especificación:** [spec.md](file:///C:/Users/YoannGR/Documents/Pizzeria_Django/SDD_Guia/specs/003-mejora-ux/spec.md)  
**Plan técnico:** [plan.md](file:///C:/Users/YoannGR/Documents/Pizzeria_Django/SDD_Guia/specs/003-mejora-ux/plan.md)  
**Constitución:** [constitution.md](file:///C:/Users/YoannGR/Documents/Pizzeria_Django/SDD_Guia/Docs/constitution.md)

> **Regla de ejecución:** Cada tarea aplica las guías consultadas de **`modern-web-guidance`**, incluye verificaciones automatizadas `django.test.TestCase` correspondientes y solo se marca `[x]` tras pasar `manage.py check`, `manage.py makemigrations --check --dry-run` y `manage.py test`.

---

## Fase 1 — Sistema de diseño CSS responsivo, JavaScript nativo local y estructura base (`RF-UX-1`, `RF-UX-2`, `RF-UX-6`)

- [x] **T-01: Implementar sistema CSS responsivo, tablas `@container` y rejillas adaptables en `static/css/estilos.css`**
  - **Alcance:** `RF-UX-1`–`RF-UX-7`, `RNF-UX-2`, `RNF-UX-3`
  - **Detalle:** Ampliar y modernizar `static/css/estilos.css` aplicando las guías de `modern-web-guidance`: contenedor amplio en PC (`max-inline-size: 1320px`), objetivos táctiles mínimos de `44×44px` en `@media (pointer: coarse)`, `font-size: max(1rem, 1em)` en campos de formulario, `:focus-visible` de alto contraste, `text-wrap: balance` en `h1–h3`, `.enlace-saltar`, navegación superior con `[aria-current="page"]`, submenú `Catálogos` y menú móvil, `.rejilla-cocina` (`1` columna en móvil/tablet y máximo `2` amplias en `>= 960px`) + `.lista-platos-cocina`, `.tabla-contenedor` (`container-type: inline-size`) con tarjetas apiladas (`td[data-etiqueta]::before`) bajo `@container (width < 700px)` y respaldo `@media (max-width: 700px)`, estilos `[popover]` con `@supports (position-area: block-end)`, `<dialog[open]>` + `::backdrop` con `overscroll-behavior: contain`, `<details class="panel-filtros">`, `.control-cantidad` (`-`/`+`) y `.rejilla-cobro` en 2 columnas (`>= 860px`) con tarjetas radio para Caja.
  - **Verificación:** Validar ausencia de dependencias externas en `static/css/estilos.css` y ejecutar `manage.py makemigrations --check --dry-run`, `manage.py check` y `manage.py test` (`85` pruebas en verde).

- [x] **T-02: Crear `static/js/app.js` nativo local, parcial `control_cantidad.html` y renovar `templates/base.html`**
  - **Alcance:** `RF-UX-1`, `RF-UX-4`, `RF-UX-5`, `RF-UX-6`, `RNF-UX-2`, `RNF-UX-3`
  - **Detalle:** Crear `static/js/app.js` en JavaScript nativo sin dependencias externas ni `onclick=` en línea con: `inicializarNavegacion` (menú móvil `☰ Menú` + submenú `Catálogos ▾` con `aria-expanded` y cierre por `Escape`/`focusout`/clic fuera), `inicializarPopovers` (posicionamiento adaptable cuando falte `@supports (position-area: block-end)` y respaldo si faltase `popover`), `inicializarConfirmaciones` (`<dialog>.showModal()` con `autofocus` en `Cancelar` y limpieza de `returnValue`), `inicializarControlesCantidad` (`-`/`+` respetando `min` y edición manual) e `inicializarAbrirPedido` (filtro instantáneo ocultando filas con `hidden` sin deshabilitar inputs y subtotal en vivo en `aria-live="polite"`). Crear `templates/pizzeria/parciales/control_cantidad.html` y actualizar `templates/base.html` con enlace de salto al contenido, `<nav aria-label="Principal">` unificada (`Catálogos ▾` para Administración y `aria-current="page"`), `<main id="contenido-principal">`, `<dialog id="dialogo-confirmacion">` global y carga `defer` de `static/js/app.js`.
  - **Verificación:** Revisar sintaxis de `static/js/app.js`, validar en `cuentas/tests.py` y `pizzeria/tests/test_vistas.py` la navegación agrupada, `aria-current="page"`, diálogo de confirmación y ausencia de CDNs/scripts externos, y correr `manage.py check`, `makemigrations --check --dry-run` y `manage.py test`.

---

## Fase 2 — Flujos operativos prioritarios en móvil/tablet: Cocina y Mozo (`RF-UX-2`, `RF-UX-3`, `RF-UX-4`, `RF-UX-5`, `RF-UX-6`)

- [x] **T-03: Rediseñar Tablero de Cocina (`tablero_cocina.html`) y Tablero de Mesas (`tablero_mesas.html`)**
  - **Alcance:** `RF-UX-2`, `RF-UX-3`, `RNF-UX-1`, `RNF-UX-3`
  - **Detalle:** Actualizar `templates/pizzeria/cocina/tablero_cocina.html` usando `.rejilla-cocina` (1 comanda/fila en móvil/tablet, hasta 2 comandas amplias/fila en PC) y lista semántica `.lista-platos-cocina` mostrando cantidad, nombre completo del plato, estado y botón táctil grande (`Iniciar preparación` / `Completar plato`) sin tabla encogida ni scroll horizontal. Actualizar `templates/pizzeria/mozo/tablero_mesas.html` mejorando jerarquía visual de estado de mesa/comanda y tamaño táctil de acciones.
  - **Verificación:** Pruebas HTTP en `pizzeria/tests/test_vistas.py` verificando `.rejilla-cocina` y `.lista-platos-cocina` sin tabla comprimida en Cocina, botones operativos y no regresión en Cocina/Mozo (`manage.py check` y `manage.py test`).

- [x] **T-04: Renovar `abrir_pedido.html` (buscador instantáneo, subtotal en vivo, `-`/`+`) y `detalle_pedido.html` (jerarquía, `-`/`+`, confirmaciones)**
  - **Alcance:** `RF-UX-2`, `RF-UX-4`, `RF-UX-5`, `RF-UX-6`, `RNF-UX-2`
  - **Detalle:** Actualizar `templates/pizzeria/mozo/abrir_pedido.html` integrando buscador `<search>` por nombre de plato, resumen en vivo `aria-live="polite"` (ítems seleccionados y subtotal estimado), `control_cantidad.html` (`min=0`) por fila manteniendo inputs editables manualmente, atributos `data-etiqueta` para tarjetas móviles y barra de confirmación cómoda. Actualizar `templates/pizzeria/mozo/detalle_pedido.html` con acción principal contextual destacada arriba (`Marcar como entregado`), `control_cantidad.html` (`min=1`) en edición de cantidad y en bloque colapsable `<details>` de `Agregar platos`, atributos `data-etiqueta` en la tabla y `data-confirmar` en español para `Quitar` plato y `Anular pedido` (ubicado al final).
  - **Verificación:** Pruebas HTTP en `pizzeria/tests/test_vistas.py` verificando `control-cantidad` (`type="button"` para `-`/`+`), `aria-live`, buscador, `data-confirmar` y envío POST completo intacto (`manage.py check` y `manage.py test`).

---

## Fase 3 — Caja profesional y simplificación de Administración y Consultas (`RF-UX-2`, `RF-UX-4`, `RF-UX-6`, `RF-UX-7`)

- [x] **T-05: Rediseñar punto de cobro en Caja (`FormularioCobro`, `cobrar_pedido.html` y `tablero_caja.html`)**
  - **Alcance:** `RF-UX-2`, `RF-UX-7`, `RNF-UX-1`, `RNF-UX-3`
  - **Detalle:** Actualizar `FormularioCobro` en `pizzeria/forms.py` usando `widget=forms.RadioSelect` manteniendo los valores de `MetodoPago.choices` y validaciones idénticas. Rediseñar `templates/pizzeria/caja/cobrar_pedido.html` con `.rejilla-cobro` en 2 columnas adaptables (comprobante detallado + total destacado a la izquierda; `<fieldset><legend>` con opciones radio visuales para métodos de pago y confirmación principal a la derecha). Actualizar `templates/pizzeria/caja/tablero_caja.html` con `.tabla-contenedor` accesible y `.tabla-responsiva` (`data-etiqueta`).
  - **Verificación:** Pruebas HTTP en `pizzeria/tests/test_vistas.py` verificando controles `type="radio"` para métodos de pago, diseño `.rejilla-cobro`, `data-etiqueta` y cierre de cuenta sin regresión (`manage.py check` y `manage.py test`).

- [x] **T-06: Simplificar catálogos administrativos (`usuarios/lista.html`, `mesas_lista.html`, `carta_lista.html`) y formularios de acceso/alta**
  - **Alcance:** `RF-UX-2`, `RF-UX-4`, `RF-UX-6`, `RNF-UX-3`
  - **Detalle:** Añadir atributos UX estándar (`autocomplete`, `autocorrect="off"`, `autocapitalize="none"`) en `cuentas/forms.py`. Actualizar `templates/cuentas/usuarios/lista.html`, `templates/pizzeria/administracion/mesas_lista.html` y `templates/pizzeria/administracion/carta_lista.html` con: bloque colapsable `<search><details class="panel-filtros"{% if hay_filtros_activos or formulario.errors %} open{% endif %}>`, `.tabla-contenedor` accesible + `.tabla-responsiva` (`data-etiqueta`), botón visible `Editar` + acciones secundarias agrupadas bajo `Opciones ▾` (`popover="auto"`) y `data-confirmar` en formularios `Desactivar`, `Retirar` y `Eliminar`.
  - **Verificación:** Pruebas en `cuentas/tests.py` y `pizzeria/tests/test_vistas.py` verificando apertura/cierre de `<details class="panel-filtros">`, desplegable `Opciones ▾`, `data-confirmar` y `data-etiqueta` (`manage.py check` y `manage.py test`).

- [x] **T-07: Simplificar `consulta_pedidos.html` y `reportes.html` (filtros colapsables, `Exportar ▾`, tablas responsivas)**
  - **Alcance:** `RF-UX-2`, `RF-UX-4`, `RNF-UX-1`, `RNF-UX-3`
  - **Detalle:** Actualizar `reportes_ventas` en `pizzeria/vistas/administracion.py` para enviar `hay_filtros_activos` (`True` solo si existe algún criterio activo de fecha, método de pago, mesa, mozo, producto o incluir desactivados; `False` en carga inicial o al navegar páginas/ordenar sin filtros). Actualizar `templates/pizzeria/consultas/consulta_pedidos.html` y `templates/pizzeria/administracion/reportes.html` con `<search><details class="panel-filtros">` (autoabierto con filtros activos o errores), botón desplegable único `Exportar ▾` (`popover="auto"`, visible solo si hay resultados y el rol tiene permiso) agrupando CSV/Excel/PDF, y `.tabla-contenedor` accesible + `.tabla-responsiva` (`data-etiqueta`).
  - **Verificación:** Pruebas HTTP en `pizzeria/tests/test_vistas.py` verificando `Exportar ▾` (Admin/Caja con resultados, oculto si 0 resultados o Mozo/Cocina), apertura automática del panel de filtros y no regresión en paginación/orden/descargas (`manage.py check` y `manage.py test`).

---

## Fase 4 — Pruebas integrales E2E UX y auditoría final (`RNF-UX-1`–`RNF-UX-5`)

- [x] **T-08: Pruebas integrales E2E de `003-mejora-ux` y auditoría final**
  - **Alcance:** `Sección 8` de `003-mejora-ux/spec.md`, `constitution.md` (Principios 1–6)
  - **Detalle:** Ampliar `pizzeria/tests/test_flujo_e2e.py` cubriendo la nueva UX de punta a punta entre los 4 roles (`Catálogos ▾`, `aria-current="page"`, Cocina en lista amplia, `-`/`+` y subtotal en vivo, `data-confirmar`, Caja con selección radio en 2 columnas, `<details>` de filtros, `Opciones ▾`, `Exportar ▾`, `static/js/app.js`) sin regresión del MVP ni de `002-filtros-pedidos`. Realizar auditoría verificando español integral, ausencia de librerías/CDNs externos, ausencia de `onclick=` en HTML, ausencia de SQL crudo y cero estado temporal UX en `request.session`.
  - **Verificación final obligatoria:**
    - `Select-String -Path templates\**\*.html,static\js\app.js -Pattern '(https?://|bootstrap|tailwind|jquery|react|vue|onclick=)' -CaseSensitive:$false`
    - `.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run`
    - `.\.venv\Scripts\python.exe manage.py check`
    - `.\.venv\Scripts\python.exe manage.py test` (100 % en verde)
