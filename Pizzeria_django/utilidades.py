from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import reverse


def normalizar_busqueda(texto: str) -> str:
    """Colapsa espacios múltiples y recorta extremos; solo espacios devuelve cadena vacía."""
    return ' '.join((texto or '').split())


def resolver_orden(
    ordenar: str,
    direccion: str,
    columnas_validas: dict[str, str],
    orden_defecto: tuple[str, ...],
    desempate: str = 'id',
) -> tuple[tuple[str, ...], str, str]:
    """Valida columna y sentido contra una lista blanca evitando ordenamientos inseguros."""
    clave = (ordenar or '').strip()
    sentido = 'desc' if (direccion or '').strip().lower() == 'desc' else 'asc'

    campo_orm = columnas_validas.get(clave)
    if not campo_orm:
        return orden_defecto, '', 'asc'

    prefijo = '-' if sentido == 'desc' else ''
    criterio = f'{prefijo}{campo_orm}'
    criterio_desempate = f'-{desempate}' if sentido == 'desc' else desempate
    return (criterio, criterio_desempate), clave, sentido


def paginar_consulta(objetos, pagina_solicitada: str | int | None, por_pagina: int = 10):
    """Pagina resultados de forma segura y reporta aviso en español si la página fue ajustada."""
    paginador = Paginator(objetos, por_pagina)

    aviso = None
    pagina_destino: int = 1
    if pagina_solicitada is not None:
        crudo = str(pagina_solicitada).strip()
        if crudo:
            try:
                numero = int(crudo)
            except ValueError:
                aviso = 'El número de página solicitado no es válido; se muestra la página 1.'
                pagina_destino = 1
            else:
                if numero < 1:
                    aviso = 'El número de página debe ser mayor o igual a 1; se muestra la página 1.'
                    pagina_destino = 1
                elif numero > paginador.num_pages:
                    pagina_destino = paginador.num_pages
                    aviso = (
                        f'La página solicitada ({numero}) supera el total disponible; '
                        f'se muestra la página {pagina_destino}.'
                    )
                else:
                    pagina_destino = numero

    pagina_obj = paginador.get_page(pagina_destino)
    return pagina_obj, aviso


def limpiar_get_desactivados(
    request,
    filtros_limpios: dict,
    mapeo_parametros: dict[str, str],
):
    """Retira parámetros desactivados limpiados de request.GET y devuelve una copia mutable."""
    parametros = request.GET.copy()
    for param_get, clave_filtro in mapeo_parametros.items():
        if filtros_limpios.get(clave_filtro) is None:
            parametros.pop(param_get, None)
    parametros.pop('pagina', None)
    request.GET = parametros
    return parametros


def respuesta_archivo_descargable(
    contenido: bytes,
    content_type: str,
    nombre_archivo: str,
) -> HttpResponse:
    """Construye una HttpResponse binaria de descarga adjunta."""
    respuesta = HttpResponse(contenido, content_type=content_type)
    respuesta['Content-Disposition'] = f'attachment; filename="{nombre_archivo}"'
    return respuesta


def redirigir_error_exportacion(
    request,
    nombre_ruta: str,
    mensajes_error: list[str],
):
    """Registra errores en messages.error y redirige conservando los filtros GET sin formato."""
    for mensaje in mensajes_error:
        messages.error(request, mensaje)
    parametros = request.GET.copy()
    parametros.pop('formato', None)
    url_destino = reverse(nombre_ruta)
    consulta = parametros.urlencode()
    return redirect(f'{url_destino}?{consulta}' if consulta else url_destino)
