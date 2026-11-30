from decimal import Decimal, InvalidOperation

from django.db import IntegrityError, transaction

from pizzeria.models import Producto, normalizar_texto_unico

from .excepciones import ErrorReglaNegocio

LONGITUD_MAXIMA_PRODUCTO = 100
PRECIO_MAXIMO = Decimal('999999.99')


def _normalizar_nombre_producto(nombre: str) -> str:
    """Limpia espacios múltiples y valida longitud del nombre del producto."""
    nombre_limpio = ' '.join((nombre or '').split())
    if not nombre_limpio:
        raise ErrorReglaNegocio('El nombre del producto es obligatorio.')
    if len(nombre_limpio) > LONGITUD_MAXIMA_PRODUCTO:
        raise ErrorReglaNegocio(
            f'El nombre del producto no puede superar los {LONGITUD_MAXIMA_PRODUCTO} caracteres.'
        )
    return nombre_limpio


def _validar_precio(precio) -> Decimal:
    """Valida que el precio sea un Decimal positivo con hasta 2 decimales."""
    if isinstance(precio, (bool, float)) or precio is None:
        raise ErrorReglaNegocio('El precio debe ingresarse como un valor decimal válido.')

    try:
        precio_decimal = precio if isinstance(precio, Decimal) else Decimal(str(precio))
    except (InvalidOperation, ValueError) as exc:
        raise ErrorReglaNegocio('El precio ingresado no tiene un formato numérico válido.') from exc

    if not precio_decimal.is_finite():
        raise ErrorReglaNegocio('El precio ingresado no es válido.')

    exponente = precio_decimal.as_tuple().exponent
    if isinstance(exponente, int) and exponente < -2:
        raise ErrorReglaNegocio('El precio solo admite hasta 2 decimales.')

    if precio_decimal <= Decimal('0.00'):
        raise ErrorReglaNegocio('El precio debe ser mayor que cero.')

    if precio_decimal > PRECIO_MAXIMO:
        raise ErrorReglaNegocio('El precio supera el límite máximo permitido.')

    return precio_decimal.quantize(Decimal('0.01'))


def _validar_unicidad_producto(nombre_limpio: str, producto_excluido_id: int | None = None) -> None:
    """Impide registrar productos con nombres equivalentes al normalizar."""
    normalizado = normalizar_texto_unico(nombre_limpio)
    consulta = Producto.objects.filter(nombre_normalizado=normalizado)
    if producto_excluido_id is not None:
        consulta = consulta.exclude(pk=producto_excluido_id)
    if consulta.exists():
        raise ErrorReglaNegocio('Ya existe un producto registrado con ese nombre.')


def _obtener_producto_bloqueado(producto_id: int) -> Producto:
    """Obtiene un producto bloqueado transaccionalmente o lanza error legible."""
    try:
        return Producto.objects.select_for_update().get(pk=producto_id)
    except Producto.DoesNotExist as exc:
        raise ErrorReglaNegocio('El producto solicitado no existe.') from exc


@transaction.atomic
def crear_producto(*, nombre: str, precio: Decimal, activo: bool = True) -> Producto:
    """Registra un nuevo producto de la carta validando nombre único y precio."""
    nombre_limpio = _normalizar_nombre_producto(nombre)
    precio_valido = _validar_precio(precio)
    _validar_unicidad_producto(nombre_limpio)

    try:
        return Producto.objects.create(
            nombre=nombre_limpio,
            precio=precio_valido,
            activo=bool(activo),
        )
    except IntegrityError as exc:
        raise ErrorReglaNegocio('Ya existe un producto registrado con ese nombre.') from exc


@transaction.atomic
def editar_producto(
    *,
    producto_id: int,
    nombre: str,
    precio: Decimal,
    activo: bool = True,
) -> Producto:
    """Actualiza el producto en carta sin alterar precios capturados en pedidos previos."""
    producto = _obtener_producto_bloqueado(producto_id)
    nombre_limpio = _normalizar_nombre_producto(nombre)
    precio_valido = _validar_precio(precio)
    _validar_unicidad_producto(nombre_limpio, producto_excluido_id=producto.pk)

    producto.nombre = nombre_limpio
    producto.precio = precio_valido
    producto.activo = bool(activo)
    try:
        producto.save(update_fields=['nombre', 'precio', 'activo'])
    except IntegrityError as exc:
        raise ErrorReglaNegocio('Ya existe un producto registrado con ese nombre.') from exc

    return producto


@transaction.atomic
def retirar_o_eliminar_producto(*, producto_id: int) -> str:
    """Desactiva el producto si tiene pedidos asociados o lo elimina si nunca fue usado."""
    producto = _obtener_producto_bloqueado(producto_id)
    if producto.detalles_pedido.exists():
        producto.activo = False
        producto.save(update_fields=['activo'])
        return 'desactivado'

    producto.delete()
    return 'eliminado'
