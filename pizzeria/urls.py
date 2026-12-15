from django.urls import path

from .vistas import administracion, caja, cocina, consultas, mozo

app_name = 'pizzeria'

urlpatterns = [
    path('administracion/mesas/', administracion.lista_mesas, name='lista_mesas'),
    path(
        'administracion/mesas/nueva/',
        administracion.crear_mesa_vista,
        name='crear_mesa',
    ),
    path(
        'administracion/mesas/<int:mesa_id>/editar/',
        administracion.editar_mesa_vista,
        name='editar_mesa',
    ),
    path(
        'administracion/mesas/<int:mesa_id>/retirar/',
        administracion.retirar_mesa_vista,
        name='retirar_mesa',
    ),
    path('administracion/carta/', administracion.lista_carta, name='lista_carta'),
    path(
        'administracion/carta/nuevo/',
        administracion.crear_producto_vista,
        name='crear_producto',
    ),
    path(
        'administracion/carta/<int:producto_id>/editar/',
        administracion.editar_producto_vista,
        name='editar_producto',
    ),
    path(
        'administracion/carta/<int:producto_id>/retirar/',
        administracion.retirar_producto_vista,
        name='retirar_producto',
    ),
    path(
        'administracion/reportes/',
        administracion.reportes_ventas,
        name='reportes_ventas',
    ),
    path(
        'administracion/reportes/exportar/',
        administracion.exportar_reporte_ventas,
        name='exportar_reporte_ventas',
    ),
    path('mozo/mesas/', mozo.tablero_mesas, name='tablero_mozo'),
    path(
        'mozo/mesas/<int:mesa_id>/abrir-pedido/',
        mozo.abrir_pedido_vista,
        name='abrir_pedido',
    ),
    path(
        'mozo/pedidos/<int:pedido_id>/',
        mozo.detalle_pedido_vista,
        name='detalle_pedido',
    ),
    path(
        'mozo/pedidos/<int:pedido_id>/agregar/',
        mozo.agregar_platos_vista,
        name='agregar_platos',
    ),
    path(
        'mozo/pedidos/<int:pedido_id>/platos/<int:detalle_id>/editar/',
        mozo.editar_cantidad_plato_vista,
        name='editar_cantidad_plato',
    ),
    path(
        'mozo/pedidos/<int:pedido_id>/platos/<int:detalle_id>/quitar/',
        mozo.quitar_plato_vista,
        name='quitar_plato',
    ),
    path(
        'mozo/pedidos/<int:pedido_id>/anular/',
        mozo.anular_pedido_vista,
        name='anular_pedido',
    ),
    path(
        'mozo/pedidos/<int:pedido_id>/entregar/',
        mozo.marcar_entregado_vista,
        name='marcar_entregado',
    ),
    path('cocina/', cocina.tablero_cocina, name='tablero_cocina'),
    path(
        'cocina/platos/<int:detalle_id>/avanzar/',
        cocina.avanzar_plato_cocina_vista,
        name='avanzar_plato_cocina',
    ),
    path('caja/', caja.tablero_caja, name='tablero_caja'),
    path(
        'caja/pedidos/<int:pedido_id>/cobrar/',
        caja.cobrar_pedido_vista,
        name='cobrar_pedido',
    ),
    path('pedidos/consulta/', consultas.consulta_pedidos, name='consulta_pedidos'),
    path(
        'pedidos/consulta/exportar/',
        consultas.exportar_consulta_pedidos,
        name='exportar_consulta_pedidos',
    ),
]
