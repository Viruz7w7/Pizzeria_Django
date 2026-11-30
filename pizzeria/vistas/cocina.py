from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from cuentas.decoradores import requiere_rol
from cuentas.models import RolUsuario
from pizzeria.models import EstadoDetalle
from pizzeria.servicios import (
    ErrorReglaNegocio,
    avanzar_estado_plato,
    obtener_pedidos_cocina,
)


@requiere_rol(RolUsuario.COCINA)
def tablero_cocina(request):
    """Muestra los pedidos Pendiente y En preparación ordenados del más antiguo al más reciente."""
    pedidos = list(obtener_pedidos_cocina())
    return render(
        request,
        'pizzeria/cocina/tablero_cocina.html',
        {
            'pedidos': pedidos,
            'estado_no_preparado': EstadoDetalle.NO_PREPARADO,
            'estado_en_preparacion': EstadoDetalle.EN_PREPARACION,
            'estado_completado': EstadoDetalle.COMPLETADO,
        },
    )


@requiere_rol(RolUsuario.COCINA)
@require_POST
def avanzar_plato_cocina_vista(request, detalle_id):
    """Avanza un plato paso a paso validando el estado esperado frente a concurrencia."""
    estado_esperado = request.POST.get('estado_esperado', '')
    try:
        detalle = avanzar_estado_plato(
            detalle_id=detalle_id,
            estado_esperado=estado_esperado,
        )
    except ErrorReglaNegocio as error:
        messages.error(request, str(error))
    else:
        messages.success(
            request,
            f'"{detalle.nombre_producto}" pasó a {detalle.get_estado_display()}.',
        )
    return redirect('pizzeria:tablero_cocina')
