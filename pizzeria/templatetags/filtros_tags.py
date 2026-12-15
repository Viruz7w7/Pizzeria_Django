from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def query_actualizado(context, reiniciar_pagina=False, **kwargs):
    """Construye una cadena GET preservando los filtros activos y actualizando parámetros."""
    request = context.get('request')
    if request is None:
        return ''
    parametros = request.GET.copy()

    if reiniciar_pagina:
        parametros.pop('pagina', None)

    for clave, valor in kwargs.items():
        if valor is None or valor == '':
            parametros.pop(clave, None)
        else:
            parametros[clave] = str(valor)

    return parametros.urlencode()


@register.simple_tag(takes_context=True)
def url_ordenamiento(context, columna, orden_actual='', direccion_actual='asc'):
    """Genera la URL de ordenamiento alternando asc/desc y regresando a la página 1."""
    if orden_actual == columna and direccion_actual == 'asc':
        nueva_direccion = 'desc'
    else:
        nueva_direccion = 'asc'

    consulta = query_actualizado(
        context,
        reiniciar_pagina=True,
        ordenar=columna,
        direccion=nueva_direccion,
    )
    return f'?{consulta}' if consulta else ''


@register.simple_tag
def indicador_orden(columna, orden_actual='', direccion_actual='asc'):
    """Devuelve una flecha textual simple para mostrar el sentido activo de ordenamiento."""
    if orden_actual != columna:
        return ''
    return ' ↑' if direccion_actual == 'asc' else ' ↓'


CLASES_INSIGNIA_PEDIDO = {
    'PENDIENTE': 'insignia-pendiente',
    'EN_PREPARACION': 'insignia-preparacion',
    'COMPLETADO': 'insignia-completado',
    'ENTREGADO': 'insignia-entregado',
    'CERRADO': 'insignia-cerrado',
    'ANULADO': 'insignia-anulado',
}


@register.filter
def insignia_estado_pedido(estado: str) -> str:
    """Devuelve la clase CSS de insignia correspondiente al estado del pedido."""
    return CLASES_INSIGNIA_PEDIDO.get(estado, 'insignia-pendiente')
