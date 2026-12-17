from decimal import Decimal

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from cuentas.decoradores import requiere_rol
from cuentas.models import RolUsuario
from pizzeria.forms import (
    FormularioAbrirPedido,
    FormularioAgregarPlato,
    FormularioEditarCantidadPlato,
)
from pizzeria.models import (
    ESTADOS_PEDIDO_ABIERTOS,
    EstadoDetalle,
    EstadoMesa,
    EstadoPedido,
    Mesa,
    Pedido,
    Producto,
)
from pizzeria.servicios import (
    ErrorReglaNegocio,
    abrir_pedido,
    agregar_platos,
    anular_pedido,
    editar_cantidad_plato,
    marcar_entregado,
    quitar_plato,
)


@requiere_rol(RolUsuario.MOZO)
def tablero_mesas(request):
    """Muestra las mesas activas con su estado, avance de platos y subtotal actual."""
    mesas = list(Mesa.objects.filter(activa=True).order_by('identificador'))
    pedidos_abiertos = {
        pedido.mesa_id: pedido
        for pedido in Pedido.objects.filter(
            estado__in=ESTADOS_PEDIDO_ABIERTOS
        ).prefetch_related('detalles')
    }

    tarjetas_mesas = []
    for mesa in mesas:
        pedido = pedidos_abiertos.get(mesa.pk)
        if pedido is not None:
            detalles = list(pedido.detalles.all())
            total_platos = len(detalles)
            platos_completados = sum(
                1 for d in detalles if d.estado == EstadoDetalle.COMPLETADO
            )
            subtotal = sum((d.subtotal for d in detalles), Decimal('0.00'))
        else:
            total_platos = 0
            platos_completados = 0
            subtotal = Decimal('0.00')

        tarjetas_mesas.append(
            {
                'mesa': mesa,
                'pedido': pedido,
                'total_platos': total_platos,
                'platos_completados': platos_completados,
                'subtotal': subtotal,
            }
        )

    return render(
        request,
        'pizzeria/mozo/tablero_mesas.html',
        {
            'tarjetas_mesas': tarjetas_mesas,
            'estado_libre': EstadoMesa.LIBRE,
        },
    )


@requiere_rol(RolUsuario.MOZO)
def abrir_pedido_vista(request, mesa_id):
    """Abre un pedido directamente sobre una mesa Libre y activa."""
    mesa = get_object_or_404(Mesa, pk=mesa_id)
    if request.method == 'GET':
        if not mesa.activa:
            messages.error(request, 'No puedes abrir un pedido en una mesa desactivada.')
            return redirect('pizzeria:tablero_mozo')
        if mesa.estado_operativo == EstadoMesa.OCUPADA:
            messages.error(request, 'La mesa ya cuenta con una comanda activa.')
            return redirect('pizzeria:tablero_mozo')

    productos_activos = list(Producto.objects.filter(activo=True).order_by('nombre'))
    formulario = FormularioAbrirPedido(
        request.POST or None,
        productos=productos_activos,
    )

    if request.method == 'POST' and formulario.is_valid():
        try:
            pedido = abrir_pedido(
                mesa_id=mesa.pk,
                mozo=request.user,
                items=formulario.cleaned_data['items_seleccionados'],
            )
        except ErrorReglaNegocio as error:
            formulario.add_error(None, str(error))
        else:
            messages.success(
                request,
                f'Pedido #{pedido.pk} abierto para {mesa.identificador}.',
            )
            return redirect('pizzeria:detalle_pedido', pedido_id=pedido.pk)

    return render(
        request,
        'pizzeria/mozo/abrir_pedido.html',
        {
            'mesa': mesa,
            'formulario': formulario,
            'productos_activos': productos_activos,
        },
    )


@requiere_rol(RolUsuario.MOZO)
def detalle_pedido_vista(request, pedido_id):
    """Muestra la comanda con líneas editables en No preparado, agregado, anulación y entrega."""
    pedido = get_object_or_404(
        Pedido.objects.select_related('mesa', 'mozo').prefetch_related('detalles'),
        pk=pedido_id,
    )
    detalles = list(pedido.detalles.all())
    es_editable = pedido.estado not in (
        EstadoPedido.ENTREGADO,
        EstadoPedido.CERRADO,
        EstadoPedido.ANULADO,
    )
    puede_anular = (
        pedido.estado == EstadoPedido.PENDIENTE
        and all(d.estado == EstadoDetalle.NO_PREPARADO for d in detalles)
    )
    puede_entregar = pedido.estado == EstadoPedido.COMPLETADO

    lineas = [
        {
            'detalle': detalle,
            'puede_editar': es_editable and detalle.estado == EstadoDetalle.NO_PREPARADO,
            'formulario_cantidad': FormularioEditarCantidadPlato(
                initial={'cantidad': detalle.cantidad},
                auto_id=f'id_linea_{detalle.pk}_%s',
            ),
        }
        for detalle in detalles
    ]

    return render(
        request,
        'pizzeria/mozo/detalle_pedido.html',
        {
            'pedido': pedido,
            'lineas': lineas,
            'es_editable': es_editable,
            'puede_anular': puede_anular,
            'puede_entregar': puede_entregar,
            'formulario_agregar': FormularioAgregarPlato(auto_id='id_agregar_%s'),
        },
    )


@requiere_rol(RolUsuario.MOZO)
@require_POST
def agregar_platos_vista(request, pedido_id):
    """Agrega un producto activo al pedido abierto desde detalle_pedido."""
    pedido = get_object_or_404(Pedido, pk=pedido_id)
    formulario = FormularioAgregarPlato(request.POST)
    if not formulario.is_valid():
        for errores in formulario.errors.values():
            for mensaje in errores:
                messages.error(request, mensaje)
        return redirect('pizzeria:detalle_pedido', pedido_id=pedido.pk)

    datos = formulario.cleaned_data
    try:
        agregar_platos(
            pedido_id=pedido.pk,
            items=[{'producto_id': datos['producto'].pk, 'cantidad': datos['cantidad']}],
        )
    except ErrorReglaNegocio as error:
        messages.error(request, str(error))
    else:
        messages.success(
            request,
            f'Se agregó "{datos["producto"].nombre}" al pedido.',
        )
    return redirect('pizzeria:detalle_pedido', pedido_id=pedido.pk)


@requiere_rol(RolUsuario.MOZO)
@require_POST
def editar_cantidad_plato_vista(request, pedido_id, detalle_id):
    """Actualiza la cantidad de una línea de plato si continúa en estado No preparado."""
    pedido = get_object_or_404(Pedido, pk=pedido_id)
    formulario = FormularioEditarCantidadPlato(request.POST)
    if not formulario.is_valid():
        for errores in formulario.errors.values():
            for mensaje in errores:
                messages.error(request, mensaje)
        return redirect('pizzeria:detalle_pedido', pedido_id=pedido.pk)

    try:
        editar_cantidad_plato(
            pedido_id=pedido.pk,
            detalle_id=detalle_id,
            nueva_cantidad=formulario.cleaned_data['cantidad'],
        )
    except ErrorReglaNegocio as error:
        messages.error(request, str(error))
    else:
        messages.success(request, 'Cantidad actualizada correctamente.')
    return redirect('pizzeria:detalle_pedido', pedido_id=pedido.pk)


@requiere_rol(RolUsuario.MOZO)
@require_POST
def quitar_plato_vista(request, pedido_id, detalle_id):
    """Retira un plato en No preparado evitando dejar vacío el pedido."""
    pedido = get_object_or_404(Pedido, pk=pedido_id)
    try:
        quitar_plato(pedido_id=pedido.pk, detalle_id=detalle_id)
    except ErrorReglaNegocio as error:
        messages.error(request, str(error))
    else:
        messages.success(request, 'Plato retirado del pedido.')
    return redirect('pizzeria:detalle_pedido', pedido_id=pedido.pk)


@requiere_rol(RolUsuario.MOZO)
@require_POST
def anular_pedido_vista(request, pedido_id):
    """Anula un pedido sin platos en preparación y libera la mesa."""
    pedido = get_object_or_404(Pedido, pk=pedido_id)
    try:
        anular_pedido(pedido_id=pedido.pk)
    except ErrorReglaNegocio as error:
        messages.error(request, str(error))
        return redirect('pizzeria:detalle_pedido', pedido_id=pedido.pk)

    messages.info(request, f'Pedido #{pedido.pk} anulado y mesa liberada.')
    return redirect('pizzeria:tablero_mozo')


@requiere_rol(RolUsuario.MOZO)
@require_POST
def marcar_entregado_vista(request, pedido_id):
    """Confirma la entrega en mesa de un pedido completado para habilitar su cobro en Caja."""
    pedido = get_object_or_404(Pedido, pk=pedido_id)
    try:
        marcar_entregado(pedido_id=pedido.pk)
    except ErrorReglaNegocio as error:
        messages.error(request, str(error))
    else:
        messages.success(
            request,
            f'Pedido #{pedido.pk} marcado como entregado. Listo para cobro en Caja.',
        )
    return redirect('pizzeria:detalle_pedido', pedido_id=pedido.pk)
