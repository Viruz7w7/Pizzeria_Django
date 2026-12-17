(function () {
    'use strict';

    /**
     * Normaliza un texto eliminando diacríticos para búsquedas insensibles a tildes y mayúsculas.
     * @param {string} texto
     * @returns {string}
     */
    function normalizarTexto(texto) {
        return (texto || '')
            .toString()
            .normalize('NFD')
            .replace(/[\u0300-\u036f]/g, '')
            .toLowerCase()
            .trim();
    }

    /**
     * Inicializa la navegación responsiva (menú móvil y submenú agrupado Catálogos).
     */
    function inicializarNavegacion() {
        const nav = document.querySelector('.navegacion');
        if (!nav) {
            return;
        }

        const mqMovil = window.matchMedia('(max-width: 859px)');
        const botonMenu = nav.querySelector('.boton-menu-movil');
        const listaMenu = nav.querySelector('#menu-principal');
        const grupos = Array.from(nav.querySelectorAll('[data-nav-grupo]')).map((grupo) => {
            const disparador = grupo.querySelector('button[aria-controls]');
            const idSubmenu = disparador ? disparador.getAttribute('aria-controls') : '';
            const submenu = idSubmenu ? document.getElementById(idSubmenu) : null;
            return { grupo, disparador, submenu };
        }).filter((item) => item.disparador && item.submenu);

        function cerrarSubmenus(exceptoGrupo) {
            grupos.forEach(({ grupo, disparador, submenu }) => {
                if (exceptoGrupo && grupo === exceptoGrupo) {
                    return;
                }
                disparador.setAttribute('aria-expanded', 'false');
                submenu.hidden = true;
            });
        }

        function cerrarMenuMovil() {
            if (!botonMenu || !listaMenu) {
                return;
            }
            botonMenu.setAttribute('aria-expanded', 'false');
            if (mqMovil.matches) {
                listaMenu.hidden = true;
            }
            cerrarSubmenus(null);
        }

        function sincronizarViewport() {
            cerrarSubmenus(null);
            if (!botonMenu || !listaMenu) {
                return;
            }
            if (mqMovil.matches) {
                const estaAbierto = botonMenu.getAttribute('aria-expanded') === 'true';
                listaMenu.hidden = !estaAbierto;
            } else {
                listaMenu.hidden = false;
                botonMenu.setAttribute('aria-expanded', 'false');
            }
        }

        cerrarSubmenus(null);
        sincronizarViewport();

        if (typeof mqMovil.addEventListener === 'function') {
            mqMovil.addEventListener('change', sincronizarViewport);
        } else if (typeof mqMovil.addListener === 'function') {
            mqMovil.addListener(sincronizarViewport);
        }

        if (botonMenu && listaMenu) {
            botonMenu.addEventListener('click', () => {
                const abrir = botonMenu.getAttribute('aria-expanded') !== 'true';
                botonMenu.setAttribute('aria-expanded', String(abrir));
                listaMenu.hidden = !abrir;
                if (!abrir) {
                    cerrarSubmenus(null);
                }
            });
        }

        grupos.forEach(({ grupo, disparador, submenu }) => {
            disparador.addEventListener('click', () => {
                const abrir = disparador.getAttribute('aria-expanded') !== 'true';
                cerrarSubmenus(abrir ? grupo : null);
                disparador.setAttribute('aria-expanded', String(abrir));
                submenu.hidden = !abrir;
            });

            grupo.addEventListener('keydown', (evento) => {
                if (evento.key === 'Escape' && disparador.getAttribute('aria-expanded') === 'true') {
                    evento.stopPropagation();
                    cerrarSubmenus(null);
                    disparador.focus();
                }
            });

            grupo.addEventListener('focusout', (evento) => {
                if (evento.relatedTarget && !grupo.contains(evento.relatedTarget)) {
                    disparador.setAttribute('aria-expanded', 'false');
                    submenu.hidden = true;
                }
            });
        });

        document.addEventListener('click', (evento) => {
            if (!nav.contains(evento.target)) {
                cerrarSubmenus(null);
                if (mqMovil.matches && botonMenu && botonMenu.getAttribute('aria-expanded') === 'true') {
                    cerrarMenuMovil();
                }
            }
        });

        document.addEventListener('keydown', (evento) => {
            if (evento.key !== 'Escape') {
                return;
            }
            const algunoAbierto = grupos.some(
                ({ disparador }) => disparador.getAttribute('aria-expanded') === 'true',
            );
            if (algunoAbierto) {
                cerrarSubmenus(null);
                return;
            }
            if (mqMovil.matches && botonMenu && botonMenu.getAttribute('aria-expanded') === 'true') {
                const estabaDentro = listaMenu && listaMenu.contains(document.activeElement);
                cerrarMenuMovil();
                if (estabaDentro) {
                    botonMenu.focus();
                }
            }
        });
    }

    /**
     * Calcula coordenadas seguras dentro del viewport para menús flotantes sin Anchor Positioning.
     * @param {HTMLElement} menu
     * @param {HTMLElement | null} disparador
     */
    function posicionarFlotante(menu, disparador) {
        if (!menu || !disparador) {
            return;
        }
        const margen = 8;
        const rectDisparador = disparador.getBoundingClientRect();
        const rectMenu = menu.getBoundingClientRect();

        let top = rectDisparador.bottom + 6;
        if (top + rectMenu.height > window.innerHeight - margen && rectDisparador.top - rectMenu.height - 6 >= margen) {
            top = rectDisparador.top - rectMenu.height - 6;
        }
        top = Math.max(margen, Math.min(top, Math.max(margen, window.innerHeight - rectMenu.height - margen)));

        let left = rectDisparador.right - rectMenu.width;
        left = Math.max(margen, Math.min(left, Math.max(margen, window.innerWidth - rectMenu.width - margen)));

        menu.style.top = `${Math.round(top)}px`;
        menu.style.left = `${Math.round(left)}px`;
    }

    /**
     * Inicializa menús flotantes [popover="auto"] (Exportar y Opciones) con posicionamiento adaptable.
     */
    function inicializarPopovers() {
        const menus = Array.from(document.querySelectorAll('.menu-desplegable[popover]'));
        if (!menus.length) {
            return;
        }

        const soportaPopover = typeof HTMLElement !== 'undefined' && 'showPopover' in HTMLElement.prototype;
        const soportaPositionArea = (
            typeof CSS !== 'undefined' &&
            typeof CSS.supports === 'function' &&
            CSS.supports('position-area', 'block-end')
        );

        function obtenerDisparador(menu, fuenteEvento) {
            if (fuenteEvento instanceof HTMLElement) {
                return fuenteEvento;
            }
            if (!menu.id) {
                return null;
            }
            return document.querySelector(`[popovertarget="${CSS.escape(menu.id)}"]`);
        }

        if (soportaPopover) {
            menus.forEach((menu) => {
                menu.addEventListener('toggle', (evento) => {
                    const abierto = evento.newState === 'open';
                    const disparador = obtenerDisparador(menu, evento.source);
                    if (disparador) {
                        disparador.setAttribute('aria-expanded', String(abierto));
                    }
                    if (abierto && !soportaPositionArea) {
                        posicionarFlotante(menu, disparador);
                    }
                });
            });
            return;
        }

        // Respaldo ligero si un navegador heredado carece de la API nativa Popover.
        function cerrarTodosPopovers(exceptoMenu) {
            menus.forEach((otro) => {
                if (exceptoMenu && otro === exceptoMenu) {
                    return;
                }
                otro.classList.remove('popover-abierto-js');
                const disparadorOtro = obtenerDisparador(otro, null);
                if (disparadorOtro) {
                    disparadorOtro.setAttribute('aria-expanded', 'false');
                }
            });
        }

        document.querySelectorAll('[popovertarget]').forEach((boton) => {
            const idObjetivo = boton.getAttribute('popovertarget');
            const menu = idObjetivo ? document.getElementById(idObjetivo) : null;
            if (!menu || !menu.classList.contains('menu-desplegable')) {
                return;
            }
            boton.addEventListener('click', (evento) => {
                evento.stopPropagation();
                const vaAAbrir = !menu.classList.contains('popover-abierto-js');
                cerrarTodosPopovers(menu);
                menu.classList.toggle('popover-abierto-js', vaAAbrir);
                boton.setAttribute('aria-expanded', String(vaAAbrir));
                if (vaAAbrir) {
                    posicionarFlotante(menu, boton);
                }
            });
        });

        document.addEventListener('click', (evento) => {
            if (!evento.target.closest('.desplegable-contenedor')) {
                cerrarTodosPopovers(null);
            }
        });

        document.addEventListener('keydown', (evento) => {
            if (evento.key === 'Escape') {
                cerrarTodosPopovers(null);
            }
        });
    }

    /**
     * Inicializa confirmaciones modales nativas (<dialog>) para acciones destructivas o sensibles.
     */
    function inicializarConfirmaciones() {
        const dialogo = document.getElementById('dialogo-confirmacion');
        const tituloEl = document.getElementById('dialogo-titulo');
        const mensajeEl = document.getElementById('dialogo-mensaje');
        const botonConfirmar = document.getElementById('dialogo-boton-confirmar');

        let accionPendiente = null;

        if (dialogo && typeof dialogo.showModal === 'function') {
            dialogo.addEventListener('close', () => {
                const confirmado = dialogo.returnValue === 'confirmar';
                dialogo.returnValue = '';

                const pendiente = accionPendiente;
                accionPendiente = null;
                if (!confirmado || !pendiente) {
                    return;
                }

                const { formulario, disparador } = pendiente;
                formulario.dataset.confirmadoDialogo = 'si';

                if (disparador && disparador.name && typeof formulario.requestSubmit === 'function') {
                    formulario.requestSubmit(disparador);
                } else if (typeof formulario.requestSubmit === 'function') {
                    formulario.requestSubmit();
                } else {
                    formulario.submit();
                }
            });
        }

        document.addEventListener('submit', (evento) => {
            const formulario = evento.target;
            if (!(formulario instanceof HTMLFormElement)) {
                return;
            }

            if (formulario.dataset.confirmadoDialogo === 'si') {
                delete formulario.dataset.confirmadoDialogo;
                return;
            }

            const disparador = evento.submitter instanceof HTMLElement ? evento.submitter : null;
            const mensaje = (
                (disparador && disparador.dataset && disparador.dataset.confirmar) ||
                (formulario.dataset && formulario.dataset.confirmar) ||
                ''
            ).trim();

            if (!mensaje) {
                return;
            }

            if (!dialogo || typeof dialogo.showModal !== 'function') {
                if (!window.confirm(mensaje)) {
                    evento.preventDefault();
                }
                return;
            }

            evento.preventDefault();

            const origen = disparador && disparador.dataset && disparador.dataset.confirmar
                ? disparador
                : formulario;

            if (tituloEl) {
                tituloEl.textContent = (origen.dataset && origen.dataset.confirmarTitulo) || 'Confirmar acción';
            }
            if (mensajeEl) {
                mensajeEl.textContent = mensaje;
            }
            if (botonConfirmar) {
                botonConfirmar.textContent = (origen.dataset && origen.dataset.confirmarBoton) || 'Confirmar';
            }

            dialogo.returnValue = '';
            accionPendiente = { formulario, disparador };
            dialogo.showModal();
        });
    }

    /**
     * Inicializa los botones incrementales - / + manteniendo la edición numérica manual.
     */
    function inicializarControlesCantidad() {
        document.addEventListener('click', (evento) => {
            const boton = evento.target instanceof Element
                ? evento.target.closest('.boton-cantidad')
                : null;
            if (!boton) {
                return;
            }

            const contenedor = boton.closest('[data-control-cantidad], .control-cantidad');
            const input = contenedor ? contenedor.querySelector('input[type="number"]') : null;
            if (!input || input.disabled || input.readOnly) {
                return;
            }

            const paso = Number.parseInt(boton.dataset.paso || boton.dataset.step || '0', 10);
            if (!paso) {
                return;
            }

            const minimo = input.min !== '' ? Number.parseInt(input.min, 10) : Number.NEGATIVE_INFINITY;
            const maximo = input.max !== '' ? Number.parseInt(input.max, 10) : Number.POSITIVE_INFINITY;
            const valorActual = Number.parseInt(input.value, 10);
            const base = Number.isNaN(valorActual) ? 0 : valorActual;

            let siguiente = base + paso;
            if (!Number.isNaN(minimo) && Number.isFinite(minimo)) {
                siguiente = Math.max(minimo, siguiente);
            }
            if (!Number.isNaN(maximo) && Number.isFinite(maximo)) {
                siguiente = Math.min(maximo, siguiente);
            }

            input.value = String(siguiente);
            input.dispatchEvent(new Event('input', { bubbles: true }));
            input.dispatchEvent(new Event('change', { bubbles: true }));
        });
    }

    /**
     * Inicializa búsqueda instantánea sin deshabilitar inputs y resumen en vivo en Abrir Pedido.
     */
    function inicializarAbrirPedido() {
        const formulario = document.querySelector('[data-abrir-pedido]');
        if (!formulario) {
            return;
        }

        const buscador = formulario.querySelector('[data-buscador-platos]');
        const botonLimpiar = formulario.querySelector('[data-limpiar-busqueda]');
        const filas = Array.from(formulario.querySelectorAll('[data-fila-plato]'));
        const filaVacia = formulario.querySelector('[data-sin-coincidencias]');
        const resumenItemsEl = formulario.querySelector('[data-resumen-items]');
        const resumenSubtotalEl = formulario.querySelector('[data-resumen-subtotal]');

        function formatearMoneda(centavos) {
            return `S/ ${(centavos / 100).toFixed(2).replace('.', ',')}`;
        }

        function actualizarResumen() {
            let totalItems = 0;
            let totalCentavos = 0;

            filas.forEach((fila) => {
                const input = fila.querySelector('input[type="number"]');
                if (!input) {
                    return;
                }
                const cantidad = Math.max(0, Number.parseInt(input.value, 10) || 0);
                if (!cantidad) {
                    return;
                }
                const precio = Number.parseFloat((fila.dataset.precio || '0').replace(',', '.')) || 0;
                const precioCentavos = Math.round(precio * 100);
                totalItems += cantidad;
                totalCentavos += cantidad * precioCentavos;
            });

            if (resumenItemsEl) {
                resumenItemsEl.textContent = String(totalItems);
            }
            if (resumenSubtotalEl) {
                resumenSubtotalEl.textContent = formatearMoneda(totalCentavos);
            }
        }

        function filtrarFilas() {
            if (!buscador) {
                return;
            }
            const termino = normalizarTexto(buscador.value);
            let visibles = 0;

            filas.forEach((fila) => {
                const nombre = normalizarTexto(fila.dataset.nombre || '');
                const coincide = !termino || nombre.includes(termino);
                fila.hidden = !coincide;
                if (coincide) {
                    visibles += 1;
                }
            });

            if (filaVacia) {
                filaVacia.hidden = visibles > 0 || !termino;
            }
            if (botonLimpiar) {
                botonLimpiar.hidden = !termino;
            }
        }

        formulario.addEventListener('input', (evento) => {
            if (evento.target === buscador) {
                filtrarFilas();
            } else if (evento.target instanceof HTMLInputElement && evento.target.type === 'number') {
                actualizarResumen();
            }
        });

        formulario.addEventListener('change', (evento) => {
            if (evento.target instanceof HTMLInputElement && evento.target.type === 'number') {
                actualizarResumen();
            }
        });

        if (botonLimpiar && buscador) {
            botonLimpiar.addEventListener('click', () => {
                buscador.value = '';
                filtrarFilas();
                buscador.focus();
            });
        }

        filtrarFilas();
        actualizarResumen();
    }

    function inicializarAplicacion() {
        document.body.classList.add('js-activa');
        inicializarNavegacion();
        inicializarPopovers();
        inicializarConfirmaciones();
        inicializarControlesCantidad();
        inicializarAbrirPedido();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', inicializarAplicacion);
    } else {
        inicializarAplicacion();
    }
})();
