from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.db.models import Count, DecimalField, ExpressionWrapper, F, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from Pizzeria_django.utilidades import resolver_orden
from pizzeria.models import DetallePedido, EstadoPedido, Mesa, MetodoPago, Pedido, Producto

from .consultas import (
    convertir_fecha_opcional,
    limites_rango_fechas_local,
    limpiar_selector_desactivado,
    validar_entero_positivo_opcional,
)
from .excepciones import ErrorReglaNegocio

COLUMNAS_ORDEN_REPORTE = {
    'producto': 'producto__nombre',
    'unidades': 'unidades_vendidas',
    'monto': 'monto_recaudado',
}


def generar_reporte_ventas(
    *,
    fecha_inicio: date | str | None = None,
    fecha_fin: date | str | None = None,
    metodo_pago: str = '',
    mesa_id=None,
    mozo_id=None,
    producto_id=None,
    incluir_desactivados: bool = False,
    ordenar: str = '',
    direccion: str = 'desc',
) -> dict:
    """Genera resumen de ventas cerradas con filtros avanzados, cálculo por producto y orden seguro."""
    hoy = timezone.localdate()
    inicio = convertir_fecha_opcional(fecha_inicio, 'fecha inicial')
    fin = convertir_fecha_opcional(fecha_fin, 'fecha final')
    if inicio is None and fin is None:
        inicio = hoy
        fin = hoy

    inicio_dt, fin_exclusivo_dt = limites_rango_fechas_local(inicio, fin)

    metodo_limpio = (metodo_pago or '').strip()
    if metodo_limpio and metodo_limpio not in MetodoPago.values:
        raise ErrorReglaNegocio('Debes seleccionar un método de pago válido.')

    mesa_id_val = validar_entero_positivo_opcional(
        mesa_id,
        'La mesa seleccionada no es válida.',
        'La mesa seleccionada no es válida.',
    )
    mozo_id_val = validar_entero_positivo_opcional(
        mozo_id,
        'El mozo seleccionado no es válido.',
        'El mozo seleccionado no es válido.',
    )
    producto_id_val = validar_entero_positivo_opcional(
        producto_id,
        'El producto seleccionado no es válido.',
        'El producto seleccionado no es válido.',
    )

    avisos: list[str] = []
    incluir_flag = bool(incluir_desactivados)

    mesa_id_val, mesa_limpiada = limpiar_selector_desactivado(
        mesa_id_val,
        modelo=Mesa,
        campo_activo='activa',
        incluir_desactivados=incluir_flag,
        mensaje_limpieza=(
            'Se limpió el filtro de mesa porque corresponde a una mesa desactivada '
            'y la opción para incluir desactivados está desmarcada.'
        ),
        avisos=avisos,
    )
    mozo_id_val, mozo_limpiado = limpiar_selector_desactivado(
        mozo_id_val,
        modelo=User,
        campo_activo='is_active',
        incluir_desactivados=incluir_flag,
        mensaje_limpieza=(
            'Se limpió el filtro de mozo porque corresponde a un usuario desactivado '
            'y la opción para incluir desactivados está desmarcada.'
        ),
        avisos=avisos,
    )
    producto_id_val, prod_limpiado = limpiar_selector_desactivado(
        producto_id_val,
        modelo=Producto,
        campo_activo='activo',
        incluir_desactivados=incluir_flag,
        mensaje_limpieza=(
            'Se limpió el filtro de producto porque corresponde a un producto desactivado '
            'y la opción para incluir desactivados está desmarcada.'
        ),
        avisos=avisos,
    )

    pedidos_cerrados = Pedido.objects.filter(estado=EstadoPedido.CERRADO)
    if inicio_dt is not None:
        pedidos_cerrados = pedidos_cerrados.filter(cerrado_en__gte=inicio_dt)
    if fin_exclusivo_dt is not None:
        pedidos_cerrados = pedidos_cerrados.filter(cerrado_en__lt=fin_exclusivo_dt)
    if metodo_limpio:
        pedidos_cerrados = pedidos_cerrados.filter(metodo_pago=metodo_limpio)
    if mesa_id_val is not None:
        pedidos_cerrados = pedidos_cerrados.filter(mesa_id=mesa_id_val)
    if mozo_id_val is not None:
        pedidos_cerrados = pedidos_cerrados.filter(mozo_id=mozo_id_val)

    decimal_cero = Value(Decimal('0.00'), output_field=DecimalField(max_digits=12, decimal_places=2))
    monto_linea_expr = ExpressionWrapper(
        F('cantidad') * F('precio_unitario'),
        output_field=DecimalField(max_digits=12, decimal_places=2),
    )

    producto_filtrado = None
    if producto_id_val is not None:
        pedidos_cerrados = pedidos_cerrados.filter(detalles__producto_id=producto_id_val).distinct()
        cantidad_comandas = pedidos_cerrados.count()
        detalles_base = DetallePedido.objects.filter(
            pedido__in=pedidos_cerrados,
            producto_id=producto_id_val,
        )
        resumen_prod = detalles_base.aggregate(
            total_vendido=Coalesce(
                Sum(monto_linea_expr),
                decimal_cero,
                output_field=DecimalField(max_digits=12, decimal_places=2),
            )
        )
        total_vendido = resumen_prod['total_vendido'].quantize(Decimal('0.01'))
        producto_obj = Producto.objects.filter(pk=producto_id_val).first()
        if producto_obj is not None:
            producto_filtrado = producto_obj.nombre
    else:
        resumen = pedidos_cerrados.aggregate(
            total_vendido=Coalesce(
                Sum('total_cobrado'),
                decimal_cero,
                output_field=DecimalField(max_digits=12, decimal_places=2),
            ),
            cantidad_comandas=Count('id'),
        )
        total_vendido = resumen['total_vendido'].quantize(Decimal('0.01'))
        cantidad_comandas = resumen['cantidad_comandas']
        detalles_base = DetallePedido.objects.filter(pedido__in=pedidos_cerrados)

    criterios_orden, orden_activo, direccion_activa = resolver_orden(
        ordenar=ordenar,
        direccion=direccion,
        columnas_validas=COLUMNAS_ORDEN_REPORTE,
        orden_defecto=('-unidades_vendidas', '-monto_recaudado', 'producto__nombre'),
        desempate='producto_id',
    )

    platos_vendidos = list(
        detalles_base.values('producto_id', 'producto__nombre', 'producto__activo')
        .annotate(
            unidades_vendidas=Sum('cantidad'),
            monto_recaudado=Sum(monto_linea_expr),
        )
        .filter(unidades_vendidas__gt=0)
        .order_by(*criterios_orden)
    )

    return {
        'fecha_inicio': inicio,
        'fecha_fin': fin,
        'total_vendido': total_vendido,
        'cantidad_comandas': cantidad_comandas,
        'platos_vendidos': platos_vendidos,
        'producto_filtrado': producto_filtrado,
        'avisos': avisos,
        'limpio_desactivados': mesa_limpiada or mozo_limpiado or prod_limpiado,
        'filtros_limpios': {
            'fecha_inicio': inicio,
            'fecha_fin': fin,
            'metodo_pago': metodo_limpio,
            'mesa_id': mesa_id_val,
            'mozo_id': mozo_id_val,
            'producto_id': producto_id_val,
            'incluir_desactivados': incluir_flag,
        },
        'orden_actual': orden_activo,
        'direccion_actual': direccion_activa,
    }
