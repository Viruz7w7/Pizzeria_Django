from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db.models import Count, DecimalField, ExpressionWrapper, F, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from pizzeria.models import DetallePedido, EstadoPedido, Pedido

from .excepciones import ErrorReglaNegocio


def _convertir_a_fecha(valor) -> date:
    """Normaliza valores date/datetime o lanza error de negocio si no es fecha válida."""
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    raise ErrorReglaNegocio('Las fechas del reporte deben tener un formato válido.')


def generar_reporte_ventas(
    *,
    fecha_inicio: date | None = None,
    fecha_fin: date | None = None,
) -> dict:
    """Genera resumen de ventas cerradas y ranking de platos en un rango de fechas local."""
    hoy = timezone.localdate()

    if fecha_inicio is None and fecha_fin is None:
        inicio = hoy
        fin = hoy
    elif fecha_inicio is None:
        fin = _convertir_a_fecha(fecha_fin)
        inicio = fin
    elif fecha_fin is None:
        inicio = _convertir_a_fecha(fecha_inicio)
        fin = inicio
    else:
        inicio = _convertir_a_fecha(fecha_inicio)
        fin = _convertir_a_fecha(fecha_fin)

    if inicio > fin:
        raise ErrorReglaNegocio('La fecha inicial no puede ser posterior a la fecha final.')

    zona_local = timezone.get_current_timezone()
    inicio_dt = timezone.make_aware(datetime.combine(inicio, time.min), zona_local)
    fin_exclusivo_dt = timezone.make_aware(
        datetime.combine(fin + timedelta(days=1), time.min),
        zona_local,
    )

    pedidos_cerrados = Pedido.objects.filter(
        estado=EstadoPedido.CERRADO,
        cerrado_en__gte=inicio_dt,
        cerrado_en__lt=fin_exclusivo_dt,
    )

    resumen = pedidos_cerrados.aggregate(
        total_vendido=Coalesce(Sum('total_cobrado'), Decimal('0.00')),
        cantidad_comandas=Count('id'),
    )

    monto_linea_expr = ExpressionWrapper(
        F('cantidad') * F('precio_unitario'),
        output_field=DecimalField(max_digits=12, decimal_places=2),
    )
    platos_vendidos = list(
        DetallePedido.objects.filter(pedido__in=pedidos_cerrados)
        .values('producto_id', 'producto__nombre', 'producto__activo')
        .annotate(
            unidades_vendidas=Sum('cantidad'),
            monto_recaudado=Sum(monto_linea_expr),
        )
        .filter(unidades_vendidas__gt=0)
        .order_by('-unidades_vendidas', '-monto_recaudado', 'producto__nombre')
    )

    return {
        'fecha_inicio': inicio,
        'fecha_fin': fin,
        'total_vendido': resumen['total_vendido'].quantize(Decimal('0.01')),
        'cantidad_comandas': resumen['cantidad_comandas'],
        'platos_vendidos': platos_vendidos,
    }
