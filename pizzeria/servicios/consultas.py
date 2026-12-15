from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.db.models import DecimalField, ExpressionWrapper, F, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from Pizzeria_django.utilidades import resolver_orden
from cuentas.models import RolUsuario
from pizzeria.models import EstadoPedido, Mesa, Pedido

from .excepciones import ErrorReglaNegocio

ESTADOS_VISIBLES_POR_ROL = {
    RolUsuario.ADMINISTRACION: tuple(EstadoPedido.values),
    RolUsuario.MOZO: tuple(EstadoPedido.values),
    RolUsuario.COCINA: (
        EstadoPedido.PENDIENTE,
        EstadoPedido.EN_PREPARACION,
    ),
    RolUsuario.CAJA: (
        EstadoPedido.ENTREGADO,
        EstadoPedido.CERRADO,
    ),
}

COLUMNAS_ORDEN_PEDIDOS = {
    'numero': 'id',
    'mesa': 'mesa__identificador',
    'mozo': 'mozo__username',
    'estado': 'estado',
    'creado_en': 'creado_en',
    'cerrado_en': 'cerrado_en',
    'metodo_pago': 'metodo_pago',
    'total': 'total_mostrado',
}


def validar_entero_positivo_opcional(
    valor,
    mensaje_invalido: str,
    mensaje_minimo: str,
) -> int | None:
    """Convierte un valor opcional a entero >= 1 o lanza ErrorReglaNegocio."""
    if valor is None:
        return None
    if isinstance(valor, bool):
        raise ErrorReglaNegocio(mensaje_invalido)
    if isinstance(valor, str):
        limpio = valor.strip()
        if not limpio:
            return None
        try:
            entero = int(limpio)
        except ValueError as exc:
            raise ErrorReglaNegocio(mensaje_invalido) from exc
    elif isinstance(valor, int):
        entero = valor
    else:
        raise ErrorReglaNegocio(mensaje_invalido)

    if entero < 1:
        raise ErrorReglaNegocio(mensaje_minimo)
    return entero


def convertir_fecha_opcional(valor, etiqueta: str) -> date | None:
    """Normaliza una fecha opcional (date, datetime o ISO YYYY-MM-DD)."""
    if valor is None:
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    if isinstance(valor, str):
        limpio = valor.strip()
        if not limpio:
            return None
        try:
            return date.fromisoformat(limpio)
        except ValueError as exc:
            raise ErrorReglaNegocio(
                f'La {etiqueta} no tiene un formato de fecha válido.'
            ) from exc
    raise ErrorReglaNegocio(f'La {etiqueta} no tiene un formato de fecha válido.')


def limites_rango_fechas_local(
    fecha_inicio: date | None,
    fecha_fin: date | None,
) -> tuple[datetime | None, datetime | None]:
    """Construye límites aware [00:00, día siguiente 00:00) en la zona horaria local."""
    if fecha_inicio is not None and fecha_fin is not None and fecha_inicio > fecha_fin:
        raise ErrorReglaNegocio('La fecha inicial no puede ser posterior a la fecha final.')

    zona_local = timezone.get_current_timezone()
    inicio_dt = (
        timezone.make_aware(datetime.combine(fecha_inicio, time.min), zona_local)
        if fecha_inicio is not None
        else None
    )
    fin_exclusivo_dt = (
        timezone.make_aware(
            datetime.combine(fecha_fin + timedelta(days=1), time.min),
            zona_local,
        )
        if fecha_fin is not None
        else None
    )
    return inicio_dt, fin_exclusivo_dt


def limpiar_selector_desactivado(
    valor_id: int | None,
    *,
    modelo,
    campo_activo: str,
    incluir_desactivados: bool,
    mensaje_limpieza: str,
    avisos: list[str],
    filtros_extra: dict | None = None,
) -> tuple[int | None, bool]:
    """Limpia un ID de filtro si incluir_desactivados=False y el registro está inactivo o no existe."""
    if valor_id is None or incluir_desactivados:
        return valor_id, False

    criterios = {'pk': valor_id, campo_activo: True}
    if filtros_extra:
        criterios.update(filtros_extra)

    if modelo.objects.filter(**criterios).exists():
        return valor_id, False

    avisos.append(mensaje_limpieza)
    return None, True


def _obtener_rol_autorizado(usuario: User) -> str:
    """Valida sesión activa y devuelve el rol autorizado o lanza ErrorReglaNegocio."""
    if usuario is None or not usuario.is_authenticated or not usuario.is_active:
        raise ErrorReglaNegocio('Debes iniciar sesión con una cuenta activa para consultar pedidos.')

    perfil = getattr(usuario, 'perfil', None)
    if perfil is None or perfil.rol not in ESTADOS_VISIBLES_POR_ROL:
        raise ErrorReglaNegocio('No cuentas con un rol autorizado para consultar pedidos.')
    return perfil.rol


def consultar_pedidos(
    *,
    usuario: User,
    numero_pedido=None,
    estado: str = '',
    mesa_id=None,
    mozo_id=None,
    fecha_inicio=None,
    fecha_fin=None,
    incluir_desactivados: bool = False,
    ordenar: str = '',
    direccion: str = 'asc',
) -> dict:
    """Consulta pedidos en modo solo lectura respetando visibilidad por rol y RF-6."""
    rol = _obtener_rol_autorizado(usuario)
    estados_permitidos = ESTADOS_VISIBLES_POR_ROL[rol]

    numero_val = validar_entero_positivo_opcional(
        numero_pedido,
        'El número de pedido debe ser un número entero válido.',
        'El número de pedido debe ser mayor o igual a 1.',
    )

    estado_limpio = (estado or '').strip()
    if estado_limpio:
        if estado_limpio not in EstadoPedido.values:
            raise ErrorReglaNegocio('El estado seleccionado no es válido.')
        if estado_limpio not in estados_permitidos:
            raise ErrorReglaNegocio('El estado seleccionado no está permitido para tu rol.')

    mesa_id_val = validar_entero_positivo_opcional(
        mesa_id,
        'La mesa seleccionada no es válida.',
        'La mesa seleccionada no es válida.',
    )
    mozo_id_val = None
    if rol != RolUsuario.MOZO:
        mozo_id_val = validar_entero_positivo_opcional(
            mozo_id,
            'El mozo seleccionado no es válido.',
            'El mozo seleccionado no es válido.',
        )

    inicio = convertir_fecha_opcional(fecha_inicio, 'fecha inicial')
    fin = convertir_fecha_opcional(fecha_fin, 'fecha final')
    inicio_dt, fin_exclusivo_dt = limites_rango_fechas_local(inicio, fin)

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

    consulta = Pedido.objects.select_related('mesa', 'mozo', 'cajero').filter(
        estado__in=estados_permitidos
    )

    if rol == RolUsuario.MOZO:
        consulta = consulta.filter(mozo=usuario)

    if numero_val is not None:
        consulta = consulta.filter(pk=numero_val)
    if estado_limpio:
        consulta = consulta.filter(estado=estado_limpio)
    if mesa_id_val is not None:
        consulta = consulta.filter(mesa_id=mesa_id_val)
    if mozo_id_val is not None:
        consulta = consulta.filter(mozo_id=mozo_id_val)
    if inicio_dt is not None:
        consulta = consulta.filter(creado_en__gte=inicio_dt)
    if fin_exclusivo_dt is not None:
        consulta = consulta.filter(creado_en__lt=fin_exclusivo_dt)

    monto_detalle_expr = ExpressionWrapper(
        F('detalles__cantidad') * F('detalles__precio_unitario'),
        output_field=DecimalField(max_digits=12, decimal_places=2),
    )
    consulta = consulta.annotate(
        total_mostrado=Coalesce(
            'total_cobrado',
            Sum(monto_detalle_expr),
            Value(Decimal('0.00'), output_field=DecimalField(max_digits=12, decimal_places=2)),
            output_field=DecimalField(max_digits=12, decimal_places=2),
        )
    )

    criterios_orden, orden_activo, direccion_activa = resolver_orden(
        ordenar=ordenar,
        direccion=direccion,
        columnas_validas=COLUMNAS_ORDEN_PEDIDOS,
        orden_defecto=('-creado_en', '-id'),
    )
    pedidos_ordenados = consulta.order_by(*criterios_orden)

    return {
        'pedidos': pedidos_ordenados,
        'rol': rol,
        'estados_permitidos': estados_permitidos,
        'avisos': avisos,
        'limpio_desactivados': mesa_limpiada or mozo_limpiado,
        'filtros_limpios': {
            'numero_pedido': numero_val,
            'estado': estado_limpio,
            'mesa_id': mesa_id_val,
            'mozo_id': mozo_id_val,
            'fecha_inicio': inicio,
            'fecha_fin': fin,
            'incluir_desactivados': incluir_flag,
        },
        'orden_actual': orden_activo,
        'direccion_actual': direccion_activa,
    }
