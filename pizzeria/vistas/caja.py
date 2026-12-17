from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from cuentas.decoradores import requiere_rol
from cuentas.models import RolUsuario
from pizzeria.forms import FormularioCobro
from pizzeria.models import EstadoPedido, Pedido
from pizzeria.servicios import ErrorReglaNegocio, cobrar_y_cerrar, obtener_pedidos_caja


@requiere_rol(RolUsuario.CAJA)
def tablero_caja(request):
    """Muestra las comandas en estado Entregado pendientes de cobro y cierre."""
    pedidos = list(obtener_pedidos_caja())
    return render(
        request,
        'pizzeria/caja/tablero_caja.html',
        {'pedidos': pedidos},
    )


@requiere_rol(RolUsuario.CAJA)
def cobrar_pedido_vista(request, pedido_id):
    """Muestra el detalle de cuenta y procesa el cobro y cierre en Caja."""
    pedido = get_object_or_404(
        Pedido.objects.select_related('mesa', 'mozo').prefetch_related('detalles'),
        pk=pedido_id,
    )

    if pedido.estado != EstadoPedido.ENTREGADO:
        messages.error(
            request,
            f'Solo se pueden cobrar pedidos en estado Entregado '
            f'(estado actual: {pedido.get_estado_display()}).',
        )
        return redirect('pizzeria:tablero_caja')

    formulario = FormularioCobro(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and formulario.is_valid():
        try:
            pedido_cerrado = cobrar_y_cerrar(
                pedido_id=pedido.pk,
                cajero=request.user,
                metodo_pago=formulario.cleaned_data['metodo_pago'],
            )
        except ErrorReglaNegocio as error:
            messages.error(request, str(error))
            return redirect('pizzeria:tablero_caja')
        else:
            messages.success(
                request,
                f'Comanda #{pedido_cerrado.pk} cobrada por S/ {pedido_cerrado.total_cobrado:.2f} '
                f'({pedido_cerrado.get_metodo_pago_display()}). '
                f'Mesa {pedido_cerrado.mesa.identificador} liberada.',
            )
            return redirect('pizzeria:tablero_caja')

    return render(
        request,
        'pizzeria/caja/cobrar_pedido.html',
        {
            'pedido': pedido,
            'formulario': formulario,
        },
    )
