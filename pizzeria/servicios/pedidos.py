from decimal import Decimal

from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.utils import timezone

from pizzeria.models import (
    ESTADOS_PEDIDO_ABIERTOS,
    DetallePedido,
    EstadoDetalle,
    EstadoMesa,
    EstadoPedido,
    Mesa,
    MetodoPago,
    Pedido,
    Producto,
)

from .excepciones import ErrorReglaNegocio

ESTADOS_PEDIDO_NO_EDITABLES = (
    EstadoPedido.ENTREGADO,
    EstadoPedido.CERRADO,
    EstadoPedido.ANULADO,
)


def _validar_cantidad_entera(cantidad) -> int:
    """Valida que la cantidad de cada plato sea un entero positivo (>= 1)."""
    if isinstance(cantidad, bool) or not isinstance(cantidad, int) or cantidad < 1:
        raise ErrorReglaNegocio(
            'La cantidad de cada plato debe ser un número entero mayor o igual a 1.'
        )
    return cantidad


def _normalizar_items(items) -> dict[int, int]:
    """Agrupa ítems válidos por producto_id y verifica que exista al menos uno."""
    if not items:
        raise ErrorReglaNegocio('Debes seleccionar al menos un plato para el pedido.')

    cantidades_por_producto: dict[int, int] = {}
    for item in items:
        if isinstance(item, dict):
            producto_id = item.get('producto_id')
            cantidad = item.get('cantidad')
        elif isinstance(item, (tuple, list)) and len(item) == 2:
            producto_id, cantidad = item
        else:
            raise ErrorReglaNegocio('Formato de ítem de pedido inválido.')

        if isinstance(producto_id, bool) or not isinstance(producto_id, int):
            raise ErrorReglaNegocio('El identificador de producto es inválido.')

        cantidad_valida = _validar_cantidad_entera(cantidad)
        cantidades_por_producto[producto_id] = (
            cantidades_por_producto.get(producto_id, 0) + cantidad_valida
        )

    return cantidades_por_producto


def _validar_y_cargar_productos(items) -> tuple[dict[int, int], dict[int, Producto]]:
    """Valida las cantidades y verifica que todos los productos existan y estén activos."""
    cantidades_por_producto = _normalizar_items(items)
    productos_por_id = Producto.objects.in_bulk(cantidades_por_producto.keys())

    for producto_id in cantidades_por_producto:
        producto = productos_por_id.get(producto_id)
        if producto is None:
            raise ErrorReglaNegocio('Uno de los productos seleccionados no existe.')
        if not producto.activo:
            raise ErrorReglaNegocio(
                f'El producto "{producto.nombre}" no está disponible en la carta.'
            )

    return cantidades_por_producto, productos_por_id


def _obtener_pedido_bloqueado(pedido_id: int) -> Pedido:
    """Obtiene un pedido con bloqueo transaccional junto a su mesa."""
    try:
        return (
            Pedido.objects.select_for_update()
            .select_related('mesa')
            .get(pk=pedido_id)
        )
    except Pedido.DoesNotExist as exc:
        raise ErrorReglaNegocio('El pedido solicitado no existe.') from exc


def _obtener_detalle_editable(pedido_id: int, detalle_id: int) -> tuple[Pedido, DetallePedido]:
    """Verifica que el pedido esté abierto y que el plato siga en estado No preparado."""
    pedido = _obtener_pedido_bloqueado(pedido_id)
    if pedido.estado in ESTADOS_PEDIDO_NO_EDITABLES:
        raise ErrorReglaNegocio(
            f'No puedes modificar platos de un pedido en estado {pedido.get_estado_display()}.'
        )

    try:
        detalle = DetallePedido.objects.select_for_update().get(pk=detalle_id, pedido=pedido)
    except DetallePedido.DoesNotExist as exc:
        raise ErrorReglaNegocio('El plato indicado no pertenece a este pedido.') from exc

    if detalle.estado != EstadoDetalle.NO_PREPARADO:
        raise ErrorReglaNegocio(
            'No puedes modificar ni quitar este plato porque ya fue tomado por cocina.'
        )

    return pedido, detalle


@transaction.atomic
def abrir_pedido(*, mesa_id: int, mozo: User, items) -> Pedido:
    """Abre un único pedido activo en una mesa libre y activa, pasándola a Ocupada."""
    if mozo is None or mozo.pk is None:
        raise ErrorReglaNegocio('Debe existir un mozo autenticado para abrir el pedido.')

    try:
        mesa = Mesa.objects.select_for_update().get(pk=mesa_id)
    except Mesa.DoesNotExist as exc:
        raise ErrorReglaNegocio('La mesa solicitada no existe.') from exc

    if not mesa.activa:
        raise ErrorReglaNegocio('No puedes abrir un pedido en una mesa desactivada.')

    if (
        mesa.estado_operativo == EstadoMesa.OCUPADA
        or mesa.pedidos.filter(estado__in=ESTADOS_PEDIDO_ABIERTOS).exists()
    ):
        raise ErrorReglaNegocio('La mesa ya cuenta con una comanda activa.')

    cantidades_por_producto, productos_por_id = _validar_y_cargar_productos(items)

    try:
        pedido = Pedido.objects.create(
            mesa=mesa,
            mozo=mozo,
            estado=EstadoPedido.PENDIENTE,
        )
    except IntegrityError as exc:
        raise ErrorReglaNegocio('La mesa ya cuenta con una comanda activa.') from exc

    detalles = [
        DetallePedido(
            pedido=pedido,
            producto=productos_por_id[producto_id],
            nombre_producto=productos_por_id[producto_id].nombre,
            precio_unitario=productos_por_id[producto_id].precio,
            cantidad=cantidad,
            estado=EstadoDetalle.NO_PREPARADO,
        )
        for producto_id, cantidad in cantidades_por_producto.items()
    ]
    DetallePedido.objects.bulk_create(detalles)

    mesa.estado_operativo = EstadoMesa.OCUPADA
    mesa.save(update_fields=['estado_operativo'])
    return pedido


@transaction.atomic
def agregar_platos(*, pedido_id: int, items) -> Pedido:
    """Agrega platos a un pedido abierto antes de Entregado, fusionando líneas No preparado."""
    pedido = _obtener_pedido_bloqueado(pedido_id)
    if pedido.estado in ESTADOS_PEDIDO_NO_EDITABLES:
        raise ErrorReglaNegocio(
            f'No se pueden agregar platos a un pedido en estado {pedido.get_estado_display()}.'
        )

    cantidades_por_producto, productos_por_id = _validar_y_cargar_productos(items)

    lineas_no_preparadas = {
        detalle.producto_id: detalle
        for detalle in DetallePedido.objects.select_for_update().filter(
            pedido=pedido,
            estado=EstadoDetalle.NO_PREPARADO,
        )
    }

    for producto_id, cantidad in cantidades_por_producto.items():
        linea_existente = lineas_no_preparadas.get(producto_id)
        if linea_existente is not None:
            linea_existente.cantidad += cantidad
            linea_existente.save(update_fields=['cantidad'])
        else:
            producto = productos_por_id[producto_id]
            DetallePedido.objects.create(
                pedido=pedido,
                producto=producto,
                nombre_producto=producto.nombre,
                precio_unitario=producto.precio,
                cantidad=cantidad,
                estado=EstadoDetalle.NO_PREPARADO,
            )

    if pedido.estado == EstadoPedido.COMPLETADO:
        pedido.estado = EstadoPedido.EN_PREPARACION
        pedido.save(update_fields=['estado'])

    return pedido


@transaction.atomic
def editar_cantidad_plato(*, pedido_id: int, detalle_id: int, nueva_cantidad: int) -> DetallePedido:
    """Modifica la cantidad de un plato siempre que continúe en estado No preparado."""
    cantidad_valida = _validar_cantidad_entera(nueva_cantidad)
    _, detalle = _obtener_detalle_editable(pedido_id, detalle_id)
    detalle.cantidad = cantidad_valida
    detalle.save(update_fields=['cantidad'])
    return detalle


@transaction.atomic
def quitar_plato(*, pedido_id: int, detalle_id: int) -> Pedido:
    """Elimina un plato en No preparado evitando dejar el pedido vacío."""
    pedido, detalle = _obtener_detalle_editable(pedido_id, detalle_id)

    if pedido.detalles.count() <= 1:
        raise ErrorReglaNegocio(
            'El pedido no puede quedar sin platos. Conserva al menos un plato o anula el pedido.'
        )

    detalle.delete()

    # Si se retiró el único plato no preparado y los restantes ya estaban completados, actualiza pedido
    if (
        pedido.estado == EstadoPedido.EN_PREPARACION
        and not pedido.detalles.exclude(estado=EstadoDetalle.COMPLETADO).exists()
    ):
        pedido.estado = EstadoPedido.COMPLETADO
        pedido.save(update_fields=['estado'])

    return pedido


@transaction.atomic
def anular_pedido(*, pedido_id: int) -> Pedido:
    """Anula un pedido únicamente cuando ningún plato ha entrado aún en preparación."""
    pedido = _obtener_pedido_bloqueado(pedido_id)
    mesa = Mesa.objects.select_for_update().get(pk=pedido.mesa_id)

    if pedido.estado in ESTADOS_PEDIDO_NO_EDITABLES:
        raise ErrorReglaNegocio(
            f'No es posible anular un pedido en estado {pedido.get_estado_display()}.'
        )

    if (
        pedido.estado != EstadoPedido.PENDIENTE
        or pedido.detalles.exclude(estado=EstadoDetalle.NO_PREPARADO).exists()
    ):
        raise ErrorReglaNegocio(
            'No es posible anular el pedido porque al menos un plato ya entró en preparación.'
        )

    pedido.estado = EstadoPedido.ANULADO
    pedido.anulado_en = timezone.now()
    pedido.save(update_fields=['estado', 'anulado_en'])

    mesa.estado_operativo = EstadoMesa.LIBRE
    mesa.save(update_fields=['estado_operativo'])
    return pedido


@transaction.atomic
def marcar_entregado(*, pedido_id: int) -> Pedido:
    """Confirma la entrega física en mesa de un pedido que se encuentra Completado."""
    pedido = _obtener_pedido_bloqueado(pedido_id)

    if pedido.estado != EstadoPedido.COMPLETADO:
        raise ErrorReglaNegocio(
            f'Solo se pueden marcar como entregados los pedidos en estado Completado '
            f'(estado actual: {pedido.get_estado_display()}).'
        )

    pedido.estado = EstadoPedido.ENTREGADO
    pedido.save(update_fields=['estado'])
    return pedido


def obtener_pedidos_cocina():
    """Retorna pedidos Pendiente y En preparación ordenados del más antiguo al más reciente."""
    return (
        Pedido.objects.filter(
            estado__in=(EstadoPedido.PENDIENTE, EstadoPedido.EN_PREPARACION)
        )
        .select_related('mesa', 'mozo')
        .prefetch_related('detalles')
        .order_by('creado_en', 'id')
    )


def _transicionar_plato_cocina(
    *,
    detalle_id: int,
    estado_origen_esperado: str,
    estado_destino: str,
    mensajes_error_por_estado: dict[str, str],
) -> DetallePedido:
    """Ejecuta una transición paso a paso en Cocina validando estado vigente y concurrencia."""
    try:
        detalle = (
            DetallePedido.objects.select_for_update()
            .select_related('pedido')
            .get(pk=detalle_id)
        )
    except DetallePedido.DoesNotExist as exc:
        raise ErrorReglaNegocio('El plato solicitado no existe.') from exc

    pedido = Pedido.objects.select_for_update().get(pk=detalle.pedido_id)
    if pedido.estado in ESTADOS_PEDIDO_NO_EDITABLES:
        raise ErrorReglaNegocio(
            f'No puedes actualizar platos de un pedido en estado {pedido.get_estado_display()}.'
        )

    if detalle.estado != estado_origen_esperado:
        mensaje = mensajes_error_por_estado.get(
            detalle.estado,
            'La transición de estado solicitada no está permitida.',
        )
        raise ErrorReglaNegocio(mensaje)

    detalle.estado = estado_destino
    detalle.save(update_fields=['estado'])

    if (
        estado_destino == EstadoDetalle.EN_PREPARACION
        and pedido.estado == EstadoPedido.PENDIENTE
    ):
        pedido.estado = EstadoPedido.EN_PREPARACION
        pedido.save(update_fields=['estado'])
    elif (
        estado_destino == EstadoDetalle.COMPLETADO
        and not pedido.detalles.exclude(estado=EstadoDetalle.COMPLETADO).exists()
    ):
        pedido.estado = EstadoPedido.COMPLETADO
        pedido.save(update_fields=['estado'])

    return detalle


@transaction.atomic
def iniciar_preparacion_plato(*, detalle_id: int) -> DetallePedido:
    """Avanza una línea de plato de No preparado a En preparación."""
    return _transicionar_plato_cocina(
        detalle_id=detalle_id,
        estado_origen_esperado=EstadoDetalle.NO_PREPARADO,
        estado_destino=EstadoDetalle.EN_PREPARACION,
        mensajes_error_por_estado={
            EstadoDetalle.EN_PREPARACION: 'Este plato ya se encuentra en preparación.',
            EstadoDetalle.COMPLETADO: 'No se permite retroceder el estado de un plato completado.',
        },
    )


@transaction.atomic
def completar_plato(*, detalle_id: int) -> DetallePedido:
    """Avanza una línea de plato de En preparación a Completado."""
    return _transicionar_plato_cocina(
        detalle_id=detalle_id,
        estado_origen_esperado=EstadoDetalle.EN_PREPARACION,
        estado_destino=EstadoDetalle.COMPLETADO,
        mensajes_error_por_estado={
            EstadoDetalle.NO_PREPARADO: (
                'No puedes completar un plato sin iniciarlo primero en preparación.'
            ),
            EstadoDetalle.COMPLETADO: 'Este plato ya fue completado previamente.',
        },
    )


def avanzar_estado_plato(*, detalle_id: int, estado_esperado: str) -> DetallePedido:
    """Despacha la transición paso a paso verificando el estado esperado en pantalla."""
    if estado_esperado == EstadoDetalle.NO_PREPARADO:
        return iniciar_preparacion_plato(detalle_id=detalle_id)
    if estado_esperado == EstadoDetalle.EN_PREPARACION:
        return completar_plato(detalle_id=detalle_id)
    if estado_esperado == EstadoDetalle.COMPLETADO:
        raise ErrorReglaNegocio('Este plato ya alcanzó su estado final de preparación.')
    raise ErrorReglaNegocio('El estado de transición solicitado no es válido.')


def obtener_pedidos_caja():
    """Retorna los pedidos en estado Entregado listos para cobro en Caja."""
    return (
        Pedido.objects.filter(estado=EstadoPedido.ENTREGADO)
        .select_related('mesa', 'mozo')
        .prefetch_related('detalles')
        .order_by('creado_en', 'id')
    )


@transaction.atomic
def cobrar_y_cerrar(*, pedido_id: int, cajero: User, metodo_pago: str) -> Pedido:
    """Cobra y cierra un pedido Entregado, dejándolo inmutable y liberando la mesa."""
    if cajero is None or cajero.pk is None:
        raise ErrorReglaNegocio(
            'Debe existir un usuario de Caja autenticado para cerrar la cuenta.'
        )

    pedido = _obtener_pedido_bloqueado(pedido_id)
    mesa = Mesa.objects.select_for_update().get(pk=pedido.mesa_id)

    if pedido.estado != EstadoPedido.ENTREGADO:
        if pedido.estado == EstadoPedido.CERRADO:
            raise ErrorReglaNegocio('Este pedido ya fue cobrado y cerrado previamente.')
        if pedido.estado == EstadoPedido.ANULADO:
            raise ErrorReglaNegocio('No se puede cobrar un pedido en estado Anulado.')
        raise ErrorReglaNegocio(
            f'Solo se pueden cobrar pedidos en estado Entregado '
            f'(estado actual: {pedido.get_estado_display()}).'
        )

    if metodo_pago not in MetodoPago.values:
        raise ErrorReglaNegocio('Debes seleccionar un método de pago válido.')

    detalles = list(DetallePedido.objects.select_for_update().filter(pedido=pedido))
    if not detalles:
        raise ErrorReglaNegocio('El pedido no tiene platos registrados para cobrar.')

    total_calculado = sum(
        (detalle.subtotal for detalle in detalles),
        Decimal('0.00'),
    ).quantize(Decimal('0.01'))

    pedido.total_cobrado = total_calculado
    pedido.metodo_pago = metodo_pago
    pedido.cajero = cajero
    pedido.cerrado_en = timezone.now()
    pedido.estado = EstadoPedido.CERRADO
    pedido.save(
        update_fields=['total_cobrado', 'metodo_pago', 'cajero', 'cerrado_en', 'estado']
    )

    mesa.estado_operativo = EstadoMesa.LIBRE
    mesa.save(update_fields=['estado_operativo'])
    return pedido


