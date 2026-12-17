# Plan Técnico de Implementación: Renovación Integral de UX y Responsividad (`003-mejora-ux`)

**Especificación base:** [spec.md](file:///C:/Users/YoannGR/Documents/Pizzeria_Django/SDD_Guia/specs/003-mejora-ux/spec.md)  
**Especificaciones previas:** [001-pizzeria-mvp/spec.md](file:///C:/Users/YoannGR/Documents/Pizzeria_Django/SDD_Guia/specs/001-pizzeria-mvp/spec.md), [002-filtros-pedidos/spec.md](file:///C:/Users/YoannGR/Documents/Pizzeria_Django/SDD_Guia/specs/002-filtros-pedidos/spec.md)  
**Constitución del proyecto:** [constitution.md](file:///C:/Users/YoannGR/Documents/Pizzeria_Django/SDD_Guia/Docs/constitution.md)  
**Guía operativa:** [AGENTS.md](file:///C:/Users/YoannGR/Documents/Pizzeria_Django/SDD_Guia/AGENTS.md)

---

## 1. Verificación constitucional y adopción de `modern-web-guidance`

| Principio | Decisión técnica de este plan |
|---|---|
| **1. Simplicidad del stack** | Se mantiene **Python 3.14.5 + Django 6.1.3 MVT**, **HTML5 semántico**, **CSS puro moderno** y **JavaScript nativo local** (`static/js/app.js`), expresamente autorizado en `003-mejora-ux/spec.md`, con cero librerías ni frameworks JS/CSS externos y cero CDNs. |
| **2. Spec antes que código** | Cada cambio visual y de interacción progresiva se traza 1-a-1 a `RF-UX-1`–`RF-UX-7` y `RNF-UX-1`–`RNF-UX-5` de `003-mejora-ux/spec.md`. |
| **3. Lógica separada de interfaz** | Cero cambios en reglas de negocio, cálculos financieros en servidor ni servicios (`pizzeria/servicios/`, `cuentas/servicios.py`). Toda la mejora recae en plantillas HTML, CSS, `static/js/app.js`, utilidades ligeras de presentación en formularios/vistas (`autocomplete`, `RadioSelect`, `hay_filtros_activos` en reportes) y pruebas de vista/E2E. |
| **4. Política de tests** | Las **85 pruebas existentes** deben permanecer intactas y aprobadas al 100 %, añadiendo pruebas en `cuentas/tests.py`, `pizzeria/tests/test_vistas.py` y `pizzeria/tests/test_flujo_e2e.py` para verificar marcadores HTML5/UX, atributos de accesibilidad, selectores, confirmaciones, cálculo de `hay_filtros_activos` y presencia de activos locales. |
| **5. Persistencia de datos** | Cero cambios en modelos, cero migraciones, cero SQL crudo y cero almacenamiento temporal de estado UX en `request.session`. |
| **6. Idioma español** | Toda etiqueta accesible, texto de confirmación, diálogo modal, botón, buscador, estado en vivo y resumen permanece en español claro. |

### Guías consultadas en `modern-web-guidance`
Antes de diseñar este plan se consultaron en `modern-web-guidance` las guías: `responsive-table`, `navbar`, `viewport-aware-dropdowns`, `form-factor-adaptation`, `content-first-noise-reduction`, `css-layout`, `dialog`, `declarative-dialog-popover-control`, `menu`, `forms`, `html` y `accessibility`. De ellas derivan los siguientes lineamientos concretos:
1. **Tablas responsivas (`responsive-table` + `css-layout`):** usar un contenedor `.tabla-contenedor` con `container-type: inline-size`, `role="region"`, `tabindex="0"` y nombre accesible (`aria-label` o `aria-labelledby`), ocultando `<thead>` (`display: none`) por debajo de `@container (width < 700px)` (con respaldo `@media (max-width: 700px)`) y convirtiendo filas en tarjetas con `td[data-etiqueta]::before { content: attr(data-etiqueta) ": "; }` sin scroll horizontal.
2. **Navegación (`navbar` + `accessibility`):** mantener un único landmark `<nav aria-label="Principal">` con `aria-current="page"` en la ruta activa (sin usar `<details>` dentro del navbar para evitar anuncios inconsistentes en lectores de pantalla). En Administración, agrupar los catálogos (`Usuarios`, `Mesas`, `Carta`) dentro de un submenú controlado por `<button type="button" aria-expanded="false" aria-controls="...">` y en móvil compactar toda la navegación bajo un botón `☰ Menú`.
3. **Diálogos modales de confirmación (`dialog`):** usar un único elemento nativo `<dialog id="dialogo-confirmacion">` abierto con `.showModal()` (sin agregar `role="dialog"` ni `aria-modal` manuales), con `autofocus` en el botón seguro (`Cancelar`), `dialog:modal` + `dialog::backdrop` con `overscroll-behavior: contain`, y limpieza de `dialog.returnValue = ''` al cerrar.
4. **Menús flotantes y posicionamiento (`viewport-aware-dropdowns` + `content-first-noise-reduction`):** usar `[popover="auto"]` + `popovertarget` (en lugar de `commandfor` para compatibilidad amplia desde Chrome 116+/Firefox 125+/Safari 17+) posicionando junto al botón disparador con CSS Anchor Positioning dentro de `@supports (position-area: block-end)` y respaldo local en JavaScript (`getBoundingClientRect()` dentro de `@supports not (position-area: block-end)`) más respaldo de apertura manual si un navegador antiguo careciera de `popover`.
5. **Filtros colapsables (`content-first-noise-reduction` + `html` + `forms`):** envolver los filtros en `<search>` + `<details class="panel-filtros">` (con `<summary>` como primer hijo sin `<h2>` dentro), cerrado por defecto y con `open` en HTML cuando exista filtro activo o error.
6. **Controles táctiles, formularios y vivo (`form-factor-adaptation` + `forms` + `accessibility`):** áreas táctiles mínimas de `44×44px` en pantallas táctiles (`@media (pointer: coarse)`), `font-size: max(1rem, 1em)` en inputs para evitar zoom automático en móvil, `text-wrap: balance` en `h1–h3`, `:focus-visible` visible (`outline: 3px solid ...`), enlace para saltar al contenido (`<a href="#contenido-principal" class="enlace-saltar">`), regiones `aria-live="polite"` para subtotal estimado/búsqueda, sin `onclick=""` en línea, y matriz de selección para Caja con opciones radio visibles (`2–5` opciones).

---

## 2. Decisiones arquitectónicas y diseño por componente

### 2.1 Base común, navegación y confirmaciones (`RF-UX-1`, `RF-UX-6`)
- **`templates/base.html`:**
  - Enlace de salto al inicio (`<a href="#contenido-principal" class="enlace-saltar">Saltar al contenido</a>`).
  - Cabecera compacta (`.encabezado-contenido`) con marca, navegación unificada `<nav aria-label="Principal">` (resaltando la sección activa con `aria-current="page"`) y bloque de usuario/sesión.
  - En **Administración**, agrupar en barra superior:
    - Submenú **`Catálogos ▾`** (conteniendo `Usuarios`, `Mesas`, `Carta`, resaltado también cuando cualquiera de esas secciones está activa),
    - `Reportes`,
    - `Consulta de Pedidos`.
    En **Mozo**, **Cocina** y **Caja**, mantener sus accesos directos + `Consulta de Pedidos` sin amontonamiento.
  - En móvil/pantalla estrecha: botón **`☰ Menú`** (`aria-expanded="false"`, `aria-controls="menu-principal"`) que despliega la navegación completa de forma limpia sin desbordar la cabecera.
  - Landmark `<main id="contenido-principal" tabindex="-1" class="contenedor">` y carga única de `<script defer src="{% static 'js/app.js' %}"></script>`.
  - Al final de `<body>`, un único `<dialog id="dialogo-confirmacion" aria-labelledby="dialogo-titulo" aria-describedby="dialogo-mensaje">` con título `<h1>`, párrafo explicativo, botón `Cancelar` (`value="cancelar"`, `autofocus`) y botón `Confirmar` (`value="confirmar"`).
- **`static/js/app.js` (JavaScript nativo local modular y sin dependencias):**
  1. **`inicializarNavegacion()`:** controla el botón `☰ Menú` en pantallas pequeñas, el submenú `Catálogos ▾` de Administración (`aria-expanded`, cierre con `Escape`, clic fuera o `focusout`) y la sincronización al cambiar el tamaño de pantalla.
  2. **`inicializarPopovers()`:** maneja posicionamiento cercano al disparador (cuando falta `@supports (position-area: block-end)`) para `[popover]` de `Exportar ▾` y `Opciones ▾` (volteando hacia arriba/izquierda en bordes del viewport), más respaldo ligero si `HTMLElement.prototype.popover` no existiera.
  3. **`inicializarConfirmaciones()`:** intercepta `submit` en formularios con atributo `data-confirmar` (o botones con `data-confirmar`), abre `#dialogo-confirmacion` con `.showModal()` y solo envía el formulario si `dialog.returnValue === 'confirmar'`; si `<dialog>` no tiene `.showModal()` usa `window.confirm` como respaldo.
  4. **`inicializarControlesCantidad()`:** enlaza los botones `-` (`data-step="-1"`) y `+` (`data-step="1"`) en `.control-cantidad`, respetando `min` (`0` o `1`), manteniendo editable el `<input type="number">` manualmente y disparando un evento `'input'` para actualizar cálculos en vivo.
  5. **`inicializarAbrirPedido()`:** gestiona el buscador instantáneo de platos (ocultando filas mediante atributo `hidden` —nunca `disabled`— para conservar cantidades previamente asignadas al enviar) y actualiza la región `<div role="status" aria-live="polite">` con el conteo de ítems y subtotal estimado (`S/ XX.XX`).

### 2.2 Responsividad global, tarjetas de Cocina y tablas apiladas (`RF-UX-2`, `RF-UX-3`)
- **`static/css/estilos.css`:**
  - Ampliar ancho del contenedor principal a `max-inline-size: 1320px` (aprovechando laptops/PC para Caja y Administración) manteniendo `.tarjeta-centrada` en `max-inline-size: 500px`.
  - Establecer variables y reglas táctiles (`@media (pointer: coarse)` con objetivos mínimos `44×44px`), `font-size: max(1rem, 1em)` en entradas numéricas/texto/select para evitar zoom móvil, `text-wrap: balance` en encabezados y anillos `:focus-visible`.
  - **Cocina (`.rejilla-cocina`):** `display: grid; grid-template-columns: 1fr; gap: 1.25rem;`, cambiando a `grid-template-columns: repeat(2, minmax(0, 1fr))` desde `@media (min-width: 960px)`. Cada comanda usa una lista semántica `.lista-platos-cocina` con filas limpias (`Cantidad + Nombre del plato`, insignia de estado y botón táctil grande `Iniciar preparación` / `Completar plato`), **cero tablas comprimidas y cero scroll horizontal**.
  - **Tablas responsivas (`@container (width < 700px)` + respaldo `@media (max-width: 700px)`):** `table.tabla-responsiva` oculta `<thead>`, convierte cada `<tr>` en tarjeta con borde/sombra y muestra `td[data-etiqueta]::before` con la etiqueta en negrita a la izquierda y el valor a la derecha (excluyendo celdas de acciones que ocupan todo el ancho de la tarjeta).

### 2.3 Reducción de ruido visual: Filtros, Exportar, Opciones y Detalle de pedido (`RF-UX-4`)
- **Panel de filtros colapsable:** crear parcial reutilizable o patrón uniforme `<search><details class="panel-filtros"{% if hay_filtros_activos or formulario.errors %} open{% endif %}>...</details></search>` en:
  - `templates/cuentas/usuarios/lista.html`
  - `templates/pizzeria/administracion/mesas_lista.html`
  - `templates/pizzeria/administracion/carta_lista.html`
  - `templates/pizzeria/consultas/consulta_pedidos.html`
  - `templates/pizzeria/administracion/reportes.html` (actualizando `reportes_ventas` en `pizzeria/vistas/administracion.py` para pasar `hay_filtros_activos` exacto sin romper `not request.GET` ni paginación/orden).
- **Menú único `Exportar ▾`:** reemplazar los 3 botones sueltos en `consulta_pedidos.html` y `reportes.html` por:
  ```html
  <div class="desplegable-contenedor">
      <button type="button" class="boton boton-secundario" popovertarget="menu-exportar">
          Exportar ▾
      </button>
      <div id="menu-exportar" popover="auto" class="menu-desplegable">
          <a href="...formato='csv'" class="item-menu">Exportar CSV</a>
          <a href="...formato='excel'" class="item-menu">Exportar Excel</a>
          <a href="...formato='pdf'" class="item-menu">Exportar PDF</a>
      </div>
  </div>
  ```
- **Acciones por fila en Administración (`Usuarios`, `Mesas`, `Carta`):** mostrar directo únicamente **`Editar`** y agrupar las acciones secundarias/delicadas dentro de `<button type="button" class="boton boton-secundario boton-pequeno" popovertarget="opciones-fila-{{ obj.pk }}">Opciones ▾</button>` + `<div id="opciones-fila-{{ obj.pk }}" popover="auto" class="menu-desplegable">` (con `data-confirmar` en los formularios `POST` de `Desactivar`, `Retirar` y `Eliminar`).
- **`templates/pizzeria/mozo/detalle_pedido.html`:**
  - Cabecera clara con estado del pedido, total actual y **una única acción primaria destacada** arriba (`Marcar como entregado` cuando `puede_entregar`).
  - Lista/tabla responsiva de platos (`data-etiqueta` en cada celda) con control `-` / `+` + botón compacto `Actualizar` y botón `Quitar` protegido con `data-confirmar`.
  - Bloque limpio y colapsable (`<details class="panel-secundario">`) para `Agregar platos al pedido` con control `-` / `+`.
  - Zona final separada (`zona-peligro`) con botón discreto `Anular pedido` protegido con `data-confirmar`.

### 2.4 Controles rápidos `-` / `+` y mejora de apertura de pedido (`RF-UX-5`)
- **Parcial `templates/pizzeria/parciales/control_cantidad.html`:** agrupa `-` (`type="button"`), el widget numérico de Django (`{{ campo }}` editable manualmente) y `+` (`type="button"`). Se utiliza en `abrir_pedido.html`, `detalle_pedido.html` (editar cantidad) y `detalle_pedido.html` (agregar plato).
- **`templates/pizzeria/mozo/abrir_pedido.html`:**
  - Barra `<search>` con buscador instantáneo por nombre de plato y botón de limpieza rápida.
  - Barra/tarjeta de resumen en vivo (`role="status" aria-live="polite"`) mostrando **platos seleccionados** y **subtotal estimado (`S/ XX.XX`)** antes de confirmar (con barra pegajosa inferior en celular para confirmar sin subir toda la lista).
  - Las filas de productos conservan sus `<input>` activos dentro del `<form>` cuando se ocultan visualmente por el filtro (`row.hidden = true`), asegurando que jamás se pierdan ítems seleccionados al buscar otro producto (`Sección 6`).

### 2.5 Rediseño de Caja (`RF-UX-7`)
- **`pizzeria/forms.py` (`FormularioCobro`):** configurar `widget=forms.RadioSelect` manteniendo exactamente los mismos nombres de campo (`metodo_pago`), valores (`MetodoPago.choices`) y validaciones en servidor.
- **`templates/pizzeria/caja/cobrar_pedido.html` y `tablero_caja.html`:**
  - `cobrar_pedido.html`: diseño `.rejilla-cobro` en 2 columnas (`>= 860px`, apilado en 1 columna en móvil/tablet). Izquierda: tarjeta tipo comprobante con número de pedido, mesa, mozo, tabla responsiva de platos con `data-etiqueta` y total grande destacado (`S/ ...`). Derecha: panel de cobro con `<fieldset>` de **tarjetas seleccionables visuales** por cada método de pago (`Efectivo`, `Tarjeta`, `Yape/Plin`, `Transferencia`) y botón destacado `Confirmar cobro y cerrar cuenta`.
  - `tablero_caja.html`: agregar atributos `data-etiqueta` y `.tabla-responsiva` para lectura perfecta en tablet/celular.

---

## 3. Estructura de archivos nuevos y modificados

```text
Pizzeria_django/
├── cuentas/
│   ├── forms.py                                  # [MODIFICAR] autocomplete/input hints UX en formularios de usuario y login
│   └── tests.py                                  # [MODIFICAR] Pruebas de estructura UX en usuarios y login
├── pizzeria/
│   ├── forms.py                                  # [MODIFICAR] RadioSelect en FormularioCobro y atributos de accesibilidad
│   ├── vistas/
│   │   └── administracion.py                     # [MODIFICAR] Pasar hay_filtros_activos a reportes_ventas
│   └── tests/
│       ├── test_vistas.py                        # [MODIFICAR] Pruebas HTML5/UX (Cocina sin tabla, Opciones/Exportar popover, Caja tarjetas, confirmaciones, control cantidad)
│       └── test_flujo_e2e.py                     # [MODIFICAR] Verificación E2E compatible con la nueva UX y activos estáticos
├── static/
│   ├── css/
│   │   └── estilos.css                           # [MODIFICAR] Layout responsivo completo, container queries, Cocina 2/1 cols, popovers, dialog, steppers y Caja 2 cols
│   └── js/
│       └── app.js                                # [NUEVO] JS nativo local (sin dependencias) para nav móvil, popovers, dialog confirmación, -/+ y buscador/subtotal abrir pedido
└── templates/
    ├── base.html                                 # [MODIFICAR] Skip link, nav agrupada con aria-current, menú móvil, dialog confirmación global y carga defer de app.js
    ├── cuentas/usuarios/
    │   ├── iniciar_sesion.html / formulario.html # [OPCIONAL/VERIFICAR] Compatibilidad con hints y tarjetas responsivas
    │   └── lista.html                            # [MODIFICAR] Filtros <details>, tabla responsiva data-etiqueta, Opciones popover y confirmación
    └── pizzeria/
        ├── administracion/
        │   ├── carta_lista.html                  # [MODIFICAR] Filtros <details>, tabla responsiva, Opciones popover y confirmación
        │   ├── mesas_lista.html                  # [MODIFICAR] Filtros <details>, tabla responsiva, Opciones popover y confirmación
        │   └── reportes.html                     # [MODIFICAR] Filtros <details>, botón único Exportar popover y tabla responsiva
        ├── caja/
        │   ├── cobrar_pedido.html                # [MODIFICAR] Punto de cobro profesional en 2 columnas adaptables
        │   └── tablero_caja.html                 # [MODIFICAR] Tabla responsiva con data-etiqueta
        ├── cocina/
        │   └── tablero_cocina.html               # [MODIFICAR] Rejilla 2 cols PC / 1 col tablet-móvil con lista limpia y botones táctiles
        ├── consultas/
        │   └── consulta_pedidos.html             # [MODIFICAR] Filtros <details>, botón único Exportar popover y tabla responsiva
        ├── mozo/
        │   ├── abrir_pedido.html                 # [MODIFICAR] Buscador en vivo, subtotal estimado, botones -/+ y barra móvil fija
        │   ├── detalle_pedido.html               # [MODIFICAR] Jerarquía clara, -/+ en edición/agregado, confirmaciones y tabla responsiva
        │   └── tablero_mesas.html                # [MODIFICAR] Ajuste táctil y contraste en tarjetas de mesas
        └── parciales/
            └── control_cantidad.html             # [NUEVO] Componente reutilizable [-] [input] [+]
```

---

## 4. Matriz de trazabilidad (`003-mejora-ux/spec.md` → Plan)

| Requisito | Componentes responsables | Verificación objetivo |
|---|---|---|
| `RF-UX-1` | `base.html`, `estilos.css`, `app.js` | Navegación única con `aria-current="page"`, submenú `Catálogos` en Admin y menú compacto móvil. |
| `RF-UX-2` | `estilos.css`, todas las plantillas de listados/tablas | Ancho `1320px` PC, `@container`/`@media` tarjetas apiladas con `data-etiqueta` sin scroll horizontal y objetivos táctiles `44px`. |
| `RF-UX-3` | `tablero_cocina.html`, `estilos.css` | Máximo 2 comandas/fila en escritorio, 1/fila en tablet/móvil, lista semántica sin tabla ni scroll horizontal. |
| `RF-UX-4` | `lista.html`, `mesas_lista.html`, `carta_lista.html`, `consulta_pedidos.html`, `reportes.html`, `detalle_pedido.html`, `administracion.py` | `<details>` cerrado por defecto y abierto con filtros/errores; `Exportar ▾`; `Opciones ▾`; jerarquía en `detalle_pedido`. |
| `RF-UX-5` | `control_cantidad.html`, `abrir_pedido.html`, `detalle_pedido.html`, `app.js` | Botones `-`/`+` junto a input editable manual, buscador vivo preservando inputs ocultos y subtotal estimado en `aria-live="polite"`. |
| `RF-UX-6` | `base.html` (`<dialog>`), plantillas de acciones delicadas, `app.js` | Atributos `data-confirmar` en acciones de anular/quitar/desactivar/eliminar/retirar y diálogo modal nativo en español. |
| `RF-UX-7` | `pizzeria/forms.py` (`FormularioCobro`), `cobrar_pedido.html`, `estilos.css` | Diseño de 2 columnas adaptables en Caja y opciones radio visuales para métodos de pago. |

---

## 5. Estrategia de ejecución incremental (para `tasks.md`)

1. **Fase 1 — Base transversal, sistema de diseño CSS, JS nativo, navegación y diálogo global (`RF-UX-1`, `RF-UX-2`, `RF-UX-6`):**
   - Actualizar `estilos.css` con tokens responsivos, reglas táctiles, tablas con `@container`/`data-etiqueta`, estilos de `popover`, `<dialog>`, `<details>`, steppers y grids de Cocina/Caja.
   - Crear `static/js/app.js` (navegación móvil y submenú, popovers con respaldo de posicionamiento, diálogo modal nativo, steppers `-`/`+` y lógica de `abrir_pedido`).
   - Actualizar `templates/base.html` (skip link, navegación agrupada con `aria-current`, menú móvil, `<dialog id="dialogo-confirmacion">`) y `control_cantidad.html`.
2. **Fase 2 — Flujos operativos prioritarios móvil/tablet: Cocina y Mozo (`RF-UX-3`, `RF-UX-4` parcial, `RF-UX-5`, `RF-UX-6`):**
   - Rediseñar `tablero_cocina.html` (rejilla 2/1 y filas tipo lista sin tabla).
   - Renovar `tablero_mesas.html`, `abrir_pedido.html` (buscador vivo, subtotal estimado, `-`/`+`) y `detalle_pedido.html` (jerarquía clara, `-`/`+` en edición y agregado, confirmaciones).
3. **Fase 3 — Caja profesional y simplificación administrativa/consultas (`RF-UX-2`, `RF-UX-4`, `RF-UX-6`, `RF-UX-7`):**
   - Actualizar `FormularioCobro` (`RadioSelect`), `cobrar_pedido.html` (2 columnas tipo punto de cobro) y `tablero_caja.html`.
   - Actualizar `usuarios/lista.html`, `mesas_lista.html`, `carta_lista.html`, `consulta_pedidos.html`, `reportes.html` y `administracion.py` (`hay_filtros_activos`) + hints `autocomplete` en `cuentas/forms.py`.
4. **Fase 4 — Pruebas UX automatizadas y auditoría final (`RNF-UX-1`–`RNF-UX-5`):**
   - Ampliar pruebas en `cuentas/tests.py`, `test_vistas.py` y `test_flujo_e2e.py`, validar ausencia de librerías/CDNs externos, revisar sintaxis JS/CSS/HTML y confirmar `makemigrations --check --dry-run`, `check` y `test` 100 % en verde.
