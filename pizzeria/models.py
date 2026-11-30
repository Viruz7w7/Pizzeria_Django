from decimal import Decimal

from django.contrib.auth.models import User
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q


def normalizar_texto_unico(valor: str) -> str:
    """Colapsa espacios múltiples, recorta extremos y convierte a minúsculas."""
    return ' '.join((valor or '').split()).lower()


class EstadoMesa(models.TextChoices):
    """Estados operativos automáticos de una mesa del salón."""

    LIBRE = 'LIBRE', 'Libre'
    OCUPADA = 'OCUPADA', 'Ocupada'


class EstadoPedido(models.TextChoices):
    """Estados del ciclo de vida de un pedido en mesa."""

    PENDIENTE = 'PENDIENTE', 'Pendiente'
    EN_PREPARACION = 'EN_PREPARACION', 'En preparación'
    COMPLETADO = 'COMPLETADO', 'Completado'
    ENTREGADO = 'ENTREGADO', 'Entregado'
    CERRADO = 'CERRADO', 'Cerrado'
    ANULADO = 'ANULADO', 'Anulado'


ESTADOS_PEDIDO_ABIERTOS = (
    EstadoPedido.PENDIENTE,
    EstadoPedido.EN_PREPARACION,
    EstadoPedido.COMPLETADO,
    EstadoPedido.ENTREGADO,
)


class EstadoDetalle(models.TextChoices):
    """Estados de preparación individual por cada línea de plato."""

    NO_PREPARADO = 'NO_PREPARADO', 'No preparado'
    EN_PREPARACION = 'EN_PREPARACION', 'En preparación'
    COMPLETADO = 'COMPLETADO', 'Completado'


class MetodoPago(models.TextChoices):
    """Lista fija inicial de métodos de pago admitidos en Caja."""

    EFECTIVO = 'EFECTIVO', 'Efectivo'
    TARJETA = 'TARJETA', 'Tarjeta'
    YAPE_PLIN = 'YAPE_PLIN', 'Yape/Plin'
    TRANSFERENCIA = 'TRANSFERENCIA', 'Transferencia'


class Mesa(models.Model):
    """Representa una mesa física del salón de la pizzería."""

    identificador = models.CharField(
        max_length=30,
        verbose_name='Identificador',
    )
    identificador_normalizado = models.CharField(
        max_length=30,
        unique=True,
        editable=False,
        verbose_name='Identificador normalizado',
    )
    capacidad = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
        verbose_name='Capacidad',
    )
    estado_operativo = models.CharField(
        max_length=15,
        choices=EstadoMesa.choices,
        default=EstadoMesa.LIBRE,
        verbose_name='Estado operativo',
    )
    activa = models.BooleanField(
        default=True,
        verbose_name='Activa',
    )
    creada_en = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Fecha de creación',
    )

    class Meta:
        verbose_name = 'Mesa'
        verbose_name_plural = 'Mesas'
        ordering = ['identificador']

    def save(self, *args, **kwargs):
        self.identificador = ' '.join((self.identificador or '').split())
        self.identificador_normalizado = normalizar_texto_unico(self.identificador)
        update_fields = kwargs.get('update_fields')
        if update_fields is not None and 'identificador' in update_fields:
            kwargs['update_fields'] = set(update_fields) | {'identificador_normalizado'}
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.identificador} ({self.get_estado_operativo_display()})'


class Producto(models.Model):
    """Representa un producto disponible en la carta de la pizzería."""

    nombre = models.CharField(
        max_length=100,
        verbose_name='Nombre',
    )
    nombre_normalizado = models.CharField(
        max_length=100,
        unique=True,
        editable=False,
        verbose_name='Nombre normalizado',
    )
    precio = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
        verbose_name='Precio unitario',
    )
    activo = models.BooleanField(
        default=True,
        verbose_name='Disponible',
    )
    creado_en = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Fecha de creación',
    )

    class Meta:
        verbose_name = 'Producto'
        verbose_name_plural = 'Productos'
        ordering = ['nombre']

    def save(self, *args, **kwargs):
        self.nombre = ' '.join((self.nombre or '').split())
        self.nombre_normalizado = normalizar_texto_unico(self.nombre)
        update_fields = kwargs.get('update_fields')
        if update_fields is not None and 'nombre' in update_fields:
            kwargs['update_fields'] = set(update_fields) | {'nombre_normalizado'}
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.nombre} (S/ {self.precio})'


class Pedido(models.Model):
    """Representa una comanda asociada a una mesa."""

    mesa = models.ForeignKey(
        Mesa,
        on_delete=models.PROTECT,
        related_name='pedidos',
        verbose_name='Mesa',
    )
    mozo = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='pedidos_tomados',
        verbose_name='Mozo',
    )
    cajero = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='pedidos_cobrados',
        null=True,
        blank=True,
        verbose_name='Cajero',
    )
    estado = models.CharField(
        max_length=20,
        choices=EstadoPedido.choices,
        default=EstadoPedido.PENDIENTE,
        verbose_name='Estado',
    )
    metodo_pago = models.CharField(
        max_length=20,
        choices=MetodoPago.choices,
        blank=True,
        default='',
        verbose_name='Método de pago',
    )
    total_cobrado = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name='Total cobrado',
    )
    creado_en = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Fecha de creación',
    )
    cerrado_en = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name='Fecha de cierre',
    )
    anulado_en = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name='Fecha de anulación',
    )

    class Meta:
        verbose_name = 'Pedido'
        verbose_name_plural = 'Pedidos'
        ordering = ['creado_en', 'id']
        constraints = [
            models.UniqueConstraint(
                fields=['mesa'],
                condition=Q(estado__in=ESTADOS_PEDIDO_ABIERTOS),
                name='unico_pedido_abierto_por_mesa',
            ),
        ]
        indexes = [
            models.Index(fields=['estado', 'cerrado_en'], name='idx_pedido_estado_cerrado'),
        ]

    @property
    def esta_abierto(self) -> bool:
        """Indica si el pedido sigue activo antes de su cierre o anulación."""
        return self.estado in ESTADOS_PEDIDO_ABIERTOS

    @property
    def total_actual(self) -> Decimal:
        """Calcula con precisión decimal exacta la suma de todos los subtotales del pedido."""
        return sum(
            (detalle.subtotal for detalle in self.detalles.all()),
            Decimal('0.00'),
        )

    def __str__(self):
        return f'Pedido #{self.pk} — {self.mesa.identificador} ({self.get_estado_display()})'


class DetallePedido(models.Model):
    """Representa una línea de producto dentro de un pedido con su instantánea de precio."""

    pedido = models.ForeignKey(
        Pedido,
        on_delete=models.CASCADE,
        related_name='detalles',
        verbose_name='Pedido',
    )
    producto = models.ForeignKey(
        Producto,
        on_delete=models.PROTECT,
        related_name='detalles_pedido',
        verbose_name='Producto',
    )
    nombre_producto = models.CharField(
        max_length=100,
        verbose_name='Nombre del producto',
    )
    precio_unitario = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
        verbose_name='Precio unitario',
    )
    cantidad = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
        verbose_name='Cantidad',
    )
    estado = models.CharField(
        max_length=20,
        choices=EstadoDetalle.choices,
        default=EstadoDetalle.NO_PREPARADO,
        verbose_name='Estado',
    )
    creado_en = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Fecha de registro',
    )

    class Meta:
        verbose_name = 'Detalle de pedido'
        verbose_name_plural = 'Detalles de pedido'
        ordering = ['creado_en', 'id']

    def save(self, *args, **kwargs):
        if self.producto_id:
            if not self.nombre_producto:
                self.nombre_producto = self.producto.nombre
            if self.precio_unitario is None:
                self.precio_unitario = self.producto.precio
        super().save(*args, **kwargs)

    @property
    def subtotal(self) -> Decimal:
        """Calcula el subtotal exacto de la línea (cantidad por precio capturado)."""
        return self.precio_unitario * self.cantidad

    def __str__(self):
        return f'{self.cantidad}x {self.nombre_producto} ({self.get_estado_display()})'
