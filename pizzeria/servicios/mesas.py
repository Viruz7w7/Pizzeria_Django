from django.db import IntegrityError, transaction

from Pizzeria_django.utilidades import normalizar_busqueda, resolver_orden
from pizzeria.models import ESTADOS_PEDIDO_ABIERTOS, EstadoMesa, Mesa, normalizar_texto_unico

from .excepciones import ErrorReglaNegocio

LONGITUD_MAXIMA_MESA = 30

COLUMNAS_ORDEN_MESAS = {
    'identificador': 'identificador',
    'capacidad': 'capacidad',
    'estado_operativo': 'estado_operativo',
    'activa': 'activa',
}


def _normalizar_identificador_mesa(identificador: str) -> str:
    """Limpia espacios múltiples y valida longitud del identificador de mesa."""
    identificador_limpio = ' '.join((identificador or '').split())
    if not identificador_limpio:
        raise ErrorReglaNegocio('El identificador de la mesa es obligatorio.')
    if len(identificador_limpio) > LONGITUD_MAXIMA_MESA:
        raise ErrorReglaNegocio(
            f'El identificador de la mesa no puede superar los {LONGITUD_MAXIMA_MESA} caracteres.'
        )
    return identificador_limpio


def _validar_capacidad(capacidad) -> int:
    """Valida que la capacidad sea un número entero mayor o igual a 1."""
    if isinstance(capacidad, bool) or not isinstance(capacidad, int) or capacidad < 1:
        raise ErrorReglaNegocio(
            'La capacidad de la mesa debe ser un número entero mayor o igual a 1.'
        )
    return capacidad


def _validar_unicidad_mesa(identificador_limpio: str, mesa_excluida_id: int | None = None) -> None:
    """Impide registrar mesas con identificadores equivalentes al normalizar."""
    normalizado = normalizar_texto_unico(identificador_limpio)
    consulta = Mesa.objects.filter(identificador_normalizado=normalizado)
    if mesa_excluida_id is not None:
        consulta = consulta.exclude(pk=mesa_excluida_id)
    if consulta.exists():
        raise ErrorReglaNegocio('Ya existe una mesa registrada con ese identificador.')


def _obtener_mesa_bloqueada(mesa_id: int) -> Mesa:
    """Obtiene una mesa bloqueada transaccionalmente o lanza error legible."""
    try:
        return Mesa.objects.select_for_update().get(pk=mesa_id)
    except Mesa.DoesNotExist as exc:
        raise ErrorReglaNegocio('La mesa solicitada no existe.') from exc


def _verificar_mesa_sin_pedido_abierto(mesa: Mesa, mensaje_error: str) -> None:
    """Bloquea operaciones sobre mesas que estén ocupadas o con pedido activo."""
    tiene_abierto = mesa.pedidos.filter(estado__in=ESTADOS_PEDIDO_ABIERTOS).exists()
    if mesa.estado_operativo == EstadoMesa.OCUPADA or tiene_abierto:
        raise ErrorReglaNegocio(mensaje_error)


@transaction.atomic
def crear_mesa(*, identificador: str, capacidad: int) -> Mesa:
    """Crea una nueva mesa activa en estado inicial Libre."""
    identificador_limpio = _normalizar_identificador_mesa(identificador)
    capacidad_valida = _validar_capacidad(capacidad)
    _validar_unicidad_mesa(identificador_limpio)

    try:
        return Mesa.objects.create(
            identificador=identificador_limpio,
            capacidad=capacidad_valida,
            estado_operativo=EstadoMesa.LIBRE,
            activa=True,
        )
    except IntegrityError as exc:
        raise ErrorReglaNegocio('Ya existe una mesa registrada con ese identificador.') from exc


@transaction.atomic
def editar_mesa(*, mesa_id: int, identificador: str, capacidad: int) -> Mesa:
    """Edita identificador y capacidad únicamente mientras la mesa está Libre."""
    mesa = _obtener_mesa_bloqueada(mesa_id)
    _verificar_mesa_sin_pedido_abierto(
        mesa,
        'No puedes editar una mesa mientras está ocupada con un pedido abierto.',
    )

    identificador_limpio = _normalizar_identificador_mesa(identificador)
    capacidad_valida = _validar_capacidad(capacidad)
    _validar_unicidad_mesa(identificador_limpio, mesa_excluida_id=mesa.pk)

    mesa.identificador = identificador_limpio
    mesa.capacidad = capacidad_valida
    try:
        mesa.save(update_fields=['identificador', 'capacidad'])
    except IntegrityError as exc:
        raise ErrorReglaNegocio('Ya existe una mesa registrada con ese identificador.') from exc

    return mesa


@transaction.atomic
def retirar_o_eliminar_mesa(*, mesa_id: int) -> str:
    """Desactiva una mesa con historial previo o la elimina físicamente si nunca tuvo pedidos."""
    mesa = _obtener_mesa_bloqueada(mesa_id)
    _verificar_mesa_sin_pedido_abierto(
        mesa,
        'No puedes retirar ni eliminar una mesa mientras tiene un pedido abierto.',
    )

    if mesa.pedidos.exists():
        mesa.activa = False
        mesa.save(update_fields=['activa'])
        return 'desactivada'

    mesa.delete()
    return 'eliminada'


def _validar_capacidad_filtro(valor, etiqueta: str) -> int | None:
    """Valida que un límite opcional de capacidad sea entero mayor o igual a 1."""
    if valor is None:
        return None
    if isinstance(valor, bool):
        raise ErrorReglaNegocio(f'La {etiqueta} debe ser un número entero válido.')
    if isinstance(valor, str):
        limpio = valor.strip()
        if not limpio:
            return None
        try:
            entero = int(limpio)
        except ValueError as exc:
            raise ErrorReglaNegocio(f'La {etiqueta} debe ser un número entero válido.') from exc
    elif isinstance(valor, int):
        entero = valor
    else:
        raise ErrorReglaNegocio(f'La {etiqueta} debe ser un número entero válido.')

    if entero < 1:
        raise ErrorReglaNegocio(f'La {etiqueta} debe ser mayor o igual a 1.')
    return entero


def listar_mesas_filtradas(
    *,
    busqueda: str = '',
    estado_operativo: str = '',
    disponibilidad: str = '',
    capacidad_min=None,
    capacidad_max=None,
    ordenar: str = '',
    direccion: str = 'asc',
):
    """Filtra mesas con lógica Y y las ordena por lista blanca segura."""
    cap_min = _validar_capacidad_filtro(capacidad_min, 'capacidad mínima')
    cap_max = _validar_capacidad_filtro(capacidad_max, 'capacidad máxima')
    if cap_min is not None and cap_max is not None and cap_min > cap_max:
        raise ErrorReglaNegocio('La capacidad mínima no puede ser mayor que la capacidad máxima.')

    consulta = Mesa.objects.all()

    busqueda_limpia = normalizar_busqueda(busqueda)
    if busqueda_limpia:
        consulta = consulta.filter(identificador_normalizado__icontains=busqueda_limpia.lower())

    if estado_operativo:
        if estado_operativo not in EstadoMesa.values:
            raise ErrorReglaNegocio('El estado operativo seleccionado no es válido.')
        consulta = consulta.filter(estado_operativo=estado_operativo)

    if disponibilidad:
        if disponibilidad not in ('ACTIVA', 'DESACTIVADA'):
            raise ErrorReglaNegocio('La disponibilidad seleccionada no es válida.')
        consulta = consulta.filter(activa=(disponibilidad == 'ACTIVA'))

    if cap_min is not None:
        consulta = consulta.filter(capacidad__gte=cap_min)
    if cap_max is not None:
        consulta = consulta.filter(capacidad__lte=cap_max)

    criterios_orden, orden_activo, direccion_activa = resolver_orden(
        ordenar=ordenar,
        direccion=direccion,
        columnas_validas=COLUMNAS_ORDEN_MESAS,
        orden_defecto=('-activa', 'identificador', 'id'),
    )
    return consulta.order_by(*criterios_orden), orden_activo, direccion_activa
