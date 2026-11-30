from django.db import IntegrityError, transaction

from pizzeria.models import ESTADOS_PEDIDO_ABIERTOS, EstadoMesa, Mesa, normalizar_texto_unico

from .excepciones import ErrorReglaNegocio

LONGITUD_MAXIMA_MESA = 30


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
