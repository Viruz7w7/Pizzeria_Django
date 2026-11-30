from django.contrib import admin

from .models import DetallePedido, Mesa, Pedido, Producto


@admin.register(Mesa)
class MesaAdmin(admin.ModelAdmin):
    """Visualización básica de mesas en el panel administrativo."""

    list_display = ('identificador', 'capacidad', 'estado_operativo', 'activa', 'creada_en')
    list_filter = ('estado_operativo', 'activa')
    search_fields = ('identificador',)


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    """Visualización básica de productos de la carta."""

    list_display = ('nombre', 'precio', 'activo', 'creado_en')
    list_filter = ('activo',)
    search_fields = ('nombre',)


@admin.register(Pedido)
class PedidoAdmin(admin.ModelAdmin):
    """Visualización básica de pedidos."""

    list_display = ('id', 'mesa', 'mozo', 'estado', 'metodo_pago', 'total_cobrado', 'creado_en')
    list_filter = ('estado', 'metodo_pago')


@admin.register(DetallePedido)
class DetallePedidoAdmin(admin.ModelAdmin):
    """Visualización básica de detalles de pedido."""

    list_display = ('pedido', 'nombre_producto', 'cantidad', 'precio_unitario', 'estado')
    list_filter = ('estado',)
