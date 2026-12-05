from decimal import Decimal, InvalidOperation

from django.db import IntegrityError, transaction
from django.db.models import Exists, OuterRef

from Pizzeria_django.utilidades import normalizar_busqueda, resolver_orden
from pizzeria.models import DetallePedido, Producto, normalizar_texto_unico

from .excepciones import ErrorReglaNegocio

LONGITUD_MAXIMA_PRODUCTO = 100
PRECIO_MAXIMO = Decimal('999999.99')

COLUMNAS_ORDEN_CARTA = {
    'nombre': 'nombre',
    'precio': 'precio',
    'activo': 'activo',
}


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


def _validar_precio(precio, etiqueta: str = 'precio') -> Decimal:
    """Valida que el precio sea un Decimal positivo con hasta 2 decimales."""
    if isinstance(precio, (bool, float)) or precio is None:
        raise ErrorReglaNegocio(f'El {etiqueta} debe ingresarse como un valor decimal válido.')

    try:
        precio_decimal = precio if isinstance(precio, Decimal) else Decimal(str(precio))
    except (InvalidOperation, ValueError) as exc:
        raise ErrorReglaNegocio(
            f'El {etiqueta} ingresado no tiene un formato numérico válido.'
        ) from exc

    if not precio_decimal.is_finite():
        raise ErrorReglaNegocio(f'El {etiqueta} ingresado no es válido.')

    exponente = precio_decimal.as_tuple().exponent
    if isinstance(exponente, int) and exponente < -2:
        raise ErrorReglaNegocio(f'El {etiqueta} solo admite hasta 2 decimales.')

    if precio_decimal <= Decimal('0.00'):
        raise ErrorReglaNegocio(f'El {etiqueta} debe ser mayor que cero.')

    if precio_decimal > PRECIO_MAXIMO:
        raise ErrorReglaNegocio(f'El {etiqueta} supera el límite máximo permitido.')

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


def _validar_precio_filtro(valor, etiqueta: str) -> Decimal | None:
    """Valida un límite opcional de precio (> 0 y hasta 2 decimales) para filtros."""
    if valor is None:
        return None
    if isinstance(valor, str):
        limpio = valor.strip()
        if not limpio:
            return None
        valor = limpio
    return _validar_precio(valor, etiqueta=etiqueta)


def listar_productos_filtrados(
    *,
    busqueda: str = '',
    disponibilidad: str = '',
    precio_min=None,
    precio_max=None,
    ordenar: str = '',
    direccion: str = 'asc',
):
    """Filtra productos de carta con lógica Y y ordena por lista blanca segura."""
    p_min = _validar_precio_filtro(precio_min, 'precio mínimo')
    p_max = _validar_precio_filtro(precio_max, 'precio máximo')
    if p_min is not None and p_max is not None and p_min > p_max:
        raise ErrorReglaNegocio('El precio mínimo no puede ser mayor que el precio máximo.')

    consulta = Producto.objects.annotate(
        tiene_pedidos=Exists(DetallePedido.objects.filter(producto_id=OuterRef('pk')))
    )

    busqueda_limpia = normalizar_busqueda(busqueda)
    if busqueda_limpia:
        consulta = consulta.filter(nombre_normalizado__icontains=busqueda_limpia.lower())

    if disponibilidad:
        if disponibilidad not in ('ACTIVO', 'DESACTIVADO'):
            raise ErrorReglaNegocio('La disponibilidad seleccionada no es válida.')
        consulta = consulta.filter(activo=(disponibilidad == 'ACTIVO'))

    if p_min is not None:
        consulta = consulta.filter(precio__gte=p_min)
    if p_max is not None:
        consulta = consulta.filter(precio__lte=p_max)

    criterios_orden, orden_activo, direccion_activa = resolver_orden(
        ordenar=ordenar,
        direccion=direccion,
        columnas_validas=COLUMNAS_ORDEN_CARTA,
        orden_defecto=('-activo', 'nombre', 'id'),
    )
    return consulta.order_by(*criterios_orden), orden_activo, direccion_activa
