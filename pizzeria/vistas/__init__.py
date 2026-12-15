from .administracion import (
    crear_mesa_vista,
    crear_producto_vista,
    editar_mesa_vista,
    editar_producto_vista,
    exportar_reporte_ventas,
    lista_carta,
    lista_mesas,
    reportes_ventas,
    retirar_mesa_vista,
    retirar_producto_vista,
)
from .caja import cobrar_pedido_vista, tablero_caja
from .cocina import avanzar_plato_cocina_vista, tablero_cocina
from .consultas import consulta_pedidos, exportar_consulta_pedidos
from .mozo import (
    abrir_pedido_vista,
    agregar_platos_vista,
    anular_pedido_vista,
    detalle_pedido_vista,
    editar_cantidad_plato_vista,
    marcar_entregado_vista,
    quitar_plato_vista,
    tablero_mesas,
)

__all__ = [
    'abrir_pedido_vista',
    'agregar_platos_vista',
    'anular_pedido_vista',
    'avanzar_plato_cocina_vista',
    'cobrar_pedido_vista',
    'consulta_pedidos',
    'crear_mesa_vista',
    'crear_producto_vista',
    'detalle_pedido_vista',
    'editar_cantidad_plato_vista',
    'editar_mesa_vista',
    'editar_producto_vista',
    'exportar_consulta_pedidos',
    'exportar_reporte_ventas',
    'lista_carta',
    'lista_mesas',
    'marcar_entregado_vista',
    'quitar_plato_vista',
    'reportes_ventas',
    'retirar_mesa_vista',
    'retirar_producto_vista',
    'tablero_caja',
    'tablero_cocina',
    'tablero_mesas',
]
