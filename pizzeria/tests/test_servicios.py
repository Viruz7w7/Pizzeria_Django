from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from pizzeria.models import (
    DetallePedido,
    EstadoDetalle,
    EstadoMesa,
    EstadoPedido,
    Mesa,
    MetodoPago,
    Pedido,
    Producto,
)
from pizzeria.servicios import (
    ErrorReglaNegocio,
    abrir_pedido,
    agregar_platos,
    anular_pedido,
    avanzar_estado_plato,
    cobrar_y_cerrar,
    completar_plato,
    crear_mesa,
    crear_producto,
    editar_cantidad_plato,
    editar_mesa,
    editar_producto,
    generar_reporte_ventas,
    iniciar_preparacion_plato,
    marcar_entregado,
    obtener_pedidos_caja,
    obtener_pedidos_cocina,
    quitar_plato,
    retirar_o_eliminar_mesa,
    retirar_o_eliminar_producto,
    listar_mesas_filtradas,
    listar_productos_filtrados,
)


class ServiciosMesasTests(TestCase):
    """Pruebas de reglas de negocio para el CRUD de mesas (RF-3)."""

    def setUp(self):
        self.mozo = User.objects.create_user(username='mozo_mesas', password='password123')

    def test_crear_mesa_valida_y_rechaza_duplicados_normalizados(self):
        mesa = crear_mesa(identificador='  Mesa   1 ', capacidad=4)
        self.assertEqual(mesa.identificador, 'Mesa 1')
        self.assertEqual(mesa.capacidad, 4)
        self.assertEqual(mesa.estado_operativo, EstadoMesa.LIBRE)
        self.assertTrue(mesa.activa)

        for duplicado in ('mesa 1', 'MESA  1', ' mesa 1 '):
            with self.assertRaises(ErrorReglaNegocio):
                crear_mesa(identificador=duplicado, capacidad=2)

    def test_crear_mesa_rechaza_identificador_vacio_o_capacidad_invalida(self):
        with self.assertRaises(ErrorReglaNegocio):
            crear_mesa(identificador='   ', capacidad=4)

        for capacidad_invalida in (0, -2, 2.5, '4', True):
            with self.assertRaises(ErrorReglaNegocio):
                crear_mesa(identificador='Mesa X', capacidad=capacidad_invalida)

    def test_editar_mesa_libre_y_bloquear_mesa_ocupada(self):
        mesa = crear_mesa(identificador='Mesa 2', capacidad=4)
        otra = crear_mesa(identificador='Mesa 3', capacidad=6)

        actualizada = editar_mesa(mesa_id=mesa.pk, identificador='Terraza 2', capacidad=8)
        self.assertEqual(actualizada.identificador, 'Terraza 2')
        self.assertEqual(actualizada.capacidad, 8)

        with self.assertRaises(ErrorReglaNegocio):
            editar_mesa(mesa_id=mesa.pk, identificador='mesa 3', capacidad=4)

        # Mesa pasa a ocupada con un pedido abierto
        Pedido.objects.create(mesa=actualizada, mozo=self.mozo, estado=EstadoPedido.PENDIENTE)
        actualizada.estado_operativo = EstadoMesa.OCUPADA
        actualizada.save(update_fields=['estado_operativo'])

        with self.assertRaises(ErrorReglaNegocio):
            editar_mesa(mesa_id=actualizada.pk, identificador='Terraza Editada', capacidad=6)

        self.assertEqual(otra.identificador, 'Mesa 3')

    def test_retirar_o_eliminar_mesa_segun_estado_e_historial(self):
        mesa_sin_historial = crear_mesa(identificador='Mesa Temporal', capacidad=2)
        resultado_borrado = retirar_o_eliminar_mesa(mesa_id=mesa_sin_historial.pk)
        self.assertEqual(resultado_borrado, 'eliminada')
        self.assertFalse(Mesa.objects.filter(pk=mesa_sin_historial.pk).exists())

        mesa_ocupada = crear_mesa(identificador='Mesa Ocupada', capacidad=4)
        pedido = Pedido.objects.create(
            mesa=mesa_ocupada,
            mozo=self.mozo,
            estado=EstadoPedido.PENDIENTE,
        )
        mesa_ocupada.estado_operativo = EstadoMesa.OCUPADA
        mesa_ocupada.save(update_fields=['estado_operativo'])

        with self.assertRaises(ErrorReglaNegocio):
            retirar_o_eliminar_mesa(mesa_id=mesa_ocupada.pk)

        # Al cerrar el pedido, la mesa queda libre con historial y solo se desactiva
        pedido.estado = EstadoPedido.CERRADO
        pedido.save(update_fields=['estado'])
        mesa_ocupada.estado_operativo = EstadoMesa.LIBRE
        mesa_ocupada.save(update_fields=['estado_operativo'])

        resultado_desactivado = retirar_o_eliminar_mesa(mesa_id=mesa_ocupada.pk)
        self.assertEqual(resultado_desactivado, 'desactivada')
        mesa_ocupada.refresh_from_db()
        self.assertFalse(mesa_ocupada.activa)
        self.assertTrue(Pedido.objects.filter(pk=pedido.pk, mesa=mesa_ocupada).exists())


class ServiciosCartaTests(TestCase):
    """Pruebas de reglas de negocio para la carta de productos (RF-4)."""

    def setUp(self):
        self.mozo = User.objects.create_user(username='mozo_carta', password='password123')

    def test_crear_producto_valido_y_rechaza_duplicados_y_precios_invalidos(self):
        producto = crear_producto(nombre='  Pizza   Americana ', precio=Decimal('34.90'))
        self.assertEqual(producto.nombre, 'Pizza Americana')
        self.assertEqual(producto.precio, Decimal('34.90'))
        self.assertTrue(producto.activo)

        for duplicado in ('pizza americana', 'PIZZA  AMERICANA', ' pizza americana '):
            with self.assertRaises(ErrorReglaNegocio):
                crear_producto(nombre=duplicado, precio=Decimal('35.00'))

        for precio_invalido in (
            Decimal('0.00'),
            Decimal('-10.00'),
            Decimal('12.345'),
            15.5,
            True,
            'abc',
        ):
            with self.assertRaises(ErrorReglaNegocio):
                crear_producto(nombre='Producto Inválido', precio=precio_invalido)

        with self.assertRaises(ErrorReglaNegocio):
            crear_producto(nombre='   ', precio=Decimal('10.00'))

    def test_editar_producto_conserva_precio_capturado_en_pedidos_abiertos_y_cerrados(self):
        pizza = crear_producto(nombre='Pizza Pepperoni', precio=Decimal('38.00'))
        mesa1 = crear_mesa(identificador='Mesa A', capacidad=4)
        mesa2 = crear_mesa(identificador='Mesa B', capacidad=4)

        pedido_abierto = Pedido.objects.create(
            mesa=mesa1,
            mozo=self.mozo,
            estado=EstadoPedido.EN_PREPARACION,
        )
        detalle_abierto = DetallePedido.objects.create(
            pedido=pedido_abierto,
            producto=pizza,
            nombre_producto=pizza.nombre,
            precio_unitario=pizza.precio,
            cantidad=2,
        )

        pedido_cerrado = Pedido.objects.create(
            mesa=mesa2,
            mozo=self.mozo,
            estado=EstadoPedido.CERRADO,
            total_cobrado=Decimal('38.00'),
        )
        detalle_cerrado = DetallePedido.objects.create(
            pedido=pedido_cerrado,
            producto=pizza,
            nombre_producto=pizza.nombre,
            precio_unitario=pizza.precio,
            cantidad=1,
        )

        # Administración cambia nombre y precio en la carta
        actualizado = editar_producto(
            producto_id=pizza.pk,
            nombre='Pizza Pepperoni Grande',
            precio=Decimal('45.50'),
            activo=True,
        )
        self.assertEqual(actualizado.nombre, 'Pizza Pepperoni Grande')
        self.assertEqual(actualizado.precio, Decimal('45.50'))

        # Ni el pedido abierto ni el cerrado alteran su precio o nombre capturados
        detalle_abierto.refresh_from_db()
        detalle_cerrado.refresh_from_db()
        pedido_cerrado.refresh_from_db()
        self.assertEqual(detalle_abierto.precio_unitario, Decimal('38.00'))
        self.assertEqual(detalle_abierto.nombre_producto, 'Pizza Pepperoni')
        self.assertEqual(detalle_cerrado.precio_unitario, Decimal('38.00'))
        self.assertEqual(pedido_cerrado.total_cobrado, Decimal('38.00'))

    def test_retirar_o_eliminar_producto_con_y_sin_historial(self):
        sin_uso = crear_producto(nombre='Postre Nuevo', precio=Decimal('15.00'))
        res_eliminado = retirar_o_eliminar_producto(producto_id=sin_uso.pk)
        self.assertEqual(res_eliminado, 'eliminado')
        self.assertFalse(Producto.objects.filter(pk=sin_uso.pk).exists())

        usado = crear_producto(nombre='Pizza Hawaiana', precio=Decimal('32.00'))
        mesa = crear_mesa(identificador='Mesa C', capacidad=4)
        pedido = Pedido.objects.create(mesa=mesa, mozo=self.mozo, estado=EstadoPedido.PENDIENTE)
        detalle = DetallePedido.objects.create(
            pedido=pedido,
            producto=usado,
            nombre_producto=usado.nombre,
            precio_unitario=usado.precio,
            cantidad=1,
        )

        res_desactivado = retirar_o_eliminar_producto(producto_id=usado.pk)
        self.assertEqual(res_desactivado, 'desactivado')
        usado.refresh_from_db()
        self.assertFalse(usado.activo)
        self.assertTrue(DetallePedido.objects.filter(pk=detalle.pk).exists())


class ServiciosPedidosMozoTests(TestCase):
    """Pruebas unitarias y de concurrencia para RF-5, RF-6 y RF-8."""

    def setUp(self):
        self.mozo = User.objects.create_user(username='mozo_pedidos', password='password123')
        self.mesa_libre = crear_mesa(identificador='Mesa P1', capacidad=4)
        self.pizza = crear_producto(nombre='Pizza Americana', precio=Decimal('35.00'))
        self.bebida = crear_producto(nombre='Limonada', precio=Decimal('10.00'))
        self.inactivo = crear_producto(
            nombre='Producto Agotado',
            precio=Decimal('20.00'),
            activo=False,
        )

    def test_abrir_pedido_valido_ocupa_mesa_y_captura_instantanea(self):
        pedido = abrir_pedido(
            mesa_id=self.mesa_libre.pk,
            mozo=self.mozo,
            items=[
                {'producto_id': self.pizza.pk, 'cantidad': 2},
                {'producto_id': self.bebida.pk, 'cantidad': 1},
            ],
        )

        self.mesa_libre.refresh_from_db()
        self.assertEqual(self.mesa_libre.estado_operativo, EstadoMesa.OCUPADA)
        self.assertEqual(pedido.estado, EstadoPedido.PENDIENTE)
        self.assertEqual(pedido.total_actual, Decimal('80.00'))
        detalles = list(pedido.detalles.order_by('id'))
        self.assertEqual(len(detalles), 2)
        self.assertTrue(all(d.estado == EstadoDetalle.NO_PREPARADO for d in detalles))
        self.assertEqual(detalles[0].precio_unitario, Decimal('35.00'))

    def test_abrir_pedido_rechaza_errores_de_validacion_y_doble_apertura(self):
        # Pedido vacío
        with self.assertRaises(ErrorReglaNegocio):
            abrir_pedido(mesa_id=self.mesa_libre.pk, mozo=self.mozo, items=[])

        # Cantidades inválidas
        for cantidad_invalida in (0, -3, 1.5, True, '2'):
            with self.assertRaises(ErrorReglaNegocio):
                abrir_pedido(
                    mesa_id=self.mesa_libre.pk,
                    mozo=self.mozo,
                    items=[{'producto_id': self.pizza.pk, 'cantidad': cantidad_invalida}],
                )

        # Producto inactivo
        with self.assertRaises(ErrorReglaNegocio):
            abrir_pedido(
                mesa_id=self.mesa_libre.pk,
                mozo=self.mozo,
                items=[{'producto_id': self.inactivo.pk, 'cantidad': 1}],
            )

        # Mesa desactivada
        mesa_inactiva = crear_mesa(identificador='Mesa Inactiva', capacidad=2)
        mesa_inactiva.activa = False
        mesa_inactiva.save(update_fields=['activa'])
        with self.assertRaises(ErrorReglaNegocio):
            abrir_pedido(
                mesa_id=mesa_inactiva.pk,
                mozo=self.mozo,
                items=[{'producto_id': self.pizza.pk, 'cantidad': 1}],
            )

        # Doble apertura en mesa ya ocupada
        abrir_pedido(
            mesa_id=self.mesa_libre.pk,
            mozo=self.mozo,
            items=[{'producto_id': self.pizza.pk, 'cantidad': 1}],
        )
        with self.assertRaises(ErrorReglaNegocio):
            abrir_pedido(
                mesa_id=self.mesa_libre.pk,
                mozo=self.mozo,
                items=[{'producto_id': self.bebida.pk, 'cantidad': 1}],
            )

    def test_agregar_platos_fusiona_no_preparado_y_crea_linea_nueva_si_ya_en_cocina(self):
        pedido = abrir_pedido(
            mesa_id=self.mesa_libre.pk,
            mozo=self.mozo,
            items=[{'producto_id': self.pizza.pk, 'cantidad': 1}],
        )

        # Sube precio de carta; al sumar a la línea aún NO_PREPARADO conserva el precio capturado
        editar_producto(
            producto_id=self.pizza.pk,
            nombre=self.pizza.nombre,
            precio=Decimal('40.00'),
            activo=True,
        )
        agregar_platos(
            pedido_id=pedido.pk,
            items=[{'producto_id': self.pizza.pk, 'cantidad': 2}],
        )
        self.assertEqual(pedido.detalles.count(), 1)
        linea_1 = pedido.detalles.first()
        self.assertEqual(linea_1.cantidad, 3)
        self.assertEqual(linea_1.precio_unitario, Decimal('35.00'))

        # Cocina toma la línea 1; agregar el mismo producto ahora crea línea nueva con precio vigente
        linea_1.estado = EstadoDetalle.EN_PREPARACION
        linea_1.save(update_fields=['estado'])
        pedido.estado = EstadoPedido.EN_PREPARACION
        pedido.save(update_fields=['estado'])

        agregar_platos(
            pedido_id=pedido.pk,
            items=[{'producto_id': self.pizza.pk, 'cantidad': 1}],
        )
        self.assertEqual(pedido.detalles.count(), 2)
        linea_2 = pedido.detalles.order_by('id').last()
        self.assertEqual(linea_2.estado, EstadoDetalle.NO_PREPARADO)
        self.assertEqual(linea_2.precio_unitario, Decimal('40.00'))
        self.assertEqual(pedido.total_actual, Decimal('145.00'))

    def test_agregar_plato_a_pedido_completado_regresa_a_en_preparacion(self):
        pedido = abrir_pedido(
            mesa_id=self.mesa_libre.pk,
            mozo=self.mozo,
            items=[{'producto_id': self.pizza.pk, 'cantidad': 1}],
        )
        linea = pedido.detalles.first()
        linea.estado = EstadoDetalle.COMPLETADO
        linea.save(update_fields=['estado'])
        pedido.estado = EstadoPedido.COMPLETADO
        pedido.save(update_fields=['estado'])

        agregar_platos(
            pedido_id=pedido.pk,
            items=[{'producto_id': self.bebida.pk, 'cantidad': 1}],
        )
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, EstadoPedido.EN_PREPARACION)

        # Si el pedido ya pasó a ENTREGADO/CERRADO/ANULADO no permite agregar platos
        for estado_bloqueado in (
            EstadoPedido.ENTREGADO,
            EstadoPedido.CERRADO,
            EstadoPedido.ANULADO,
        ):
            pedido.estado = estado_bloqueado
            pedido.save(update_fields=['estado'])
            with self.assertRaises(ErrorReglaNegocio):
                agregar_platos(
                    pedido_id=pedido.pk,
                    items=[{'producto_id': self.bebida.pk, 'cantidad': 1}],
                )

    def test_editar_y_quitar_plato_solo_en_no_preparado_y_sin_dejar_vacio(self):
        pedido = abrir_pedido(
            mesa_id=self.mesa_libre.pk,
            mozo=self.mozo,
            items=[
                {'producto_id': self.pizza.pk, 'cantidad': 1},
                {'producto_id': self.bebida.pk, 'cantidad': 2},
            ],
        )
        d_pizza, d_bebida = list(pedido.detalles.order_by('id'))

        # Edición válida (y con misma cantidad)
        editado = editar_cantidad_plato(
            pedido_id=pedido.pk,
            detalle_id=d_pizza.pk,
            nueva_cantidad=3,
        )
        self.assertEqual(editado.cantidad, 3)
        editar_cantidad_plato(pedido_id=pedido.pk, detalle_id=d_pizza.pk, nueva_cantidad=3)

        # Si cocina ya tomó la pizza, rechaza edición y retiro
        d_pizza.estado = EstadoDetalle.EN_PREPARACION
        d_pizza.save(update_fields=['estado'])
        pedido.estado = EstadoPedido.EN_PREPARACION
        pedido.save(update_fields=['estado'])

        with self.assertRaises(ErrorReglaNegocio):
            editar_cantidad_plato(
                pedido_id=pedido.pk,
                detalle_id=d_pizza.pk,
                nueva_cantidad=2,
            )
        with self.assertRaises(ErrorReglaNegocio):
            quitar_plato(pedido_id=pedido.pk, detalle_id=d_pizza.pk)

        # Si la pizza ya estaba COMPLETADO y se quita el único plato NO_PREPARADO, pasa a COMPLETADO
        d_pizza.estado = EstadoDetalle.COMPLETADO
        d_pizza.save(update_fields=['estado'])
        quitar_plato(pedido_id=pedido.pk, detalle_id=d_bebida.pk)
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, EstadoPedido.COMPLETADO)

        # Impide quitar el último plato restante aunque esté NO_PREPARADO
        mesa_2 = crear_mesa(identificador='Mesa P2', capacidad=2)
        pedido_uno = abrir_pedido(
            mesa_id=mesa_2.pk,
            mozo=self.mozo,
            items=[{'producto_id': self.bebida.pk, 'cantidad': 1}],
        )
        unico = pedido_uno.detalles.first()
        with self.assertRaises(ErrorReglaNegocio):
            quitar_plato(pedido_id=pedido_uno.pk, detalle_id=unico.pk)

    def test_anular_pedido_solo_antes_de_preparacion_y_libera_mesa(self):
        pedido = abrir_pedido(
            mesa_id=self.mesa_libre.pk,
            mozo=self.mozo,
            items=[{'producto_id': self.pizza.pk, 'cantidad': 1}],
        )
        anulado = anular_pedido(pedido_id=pedido.pk)
        self.mesa_libre.refresh_from_db()
        self.assertEqual(anulado.estado, EstadoPedido.ANULADO)
        self.assertIsNotNone(anulado.anulado_en)
        self.assertEqual(self.mesa_libre.estado_operativo, EstadoMesa.LIBRE)

        # No permite volver a anular ni anular si ya entró en preparación
        with self.assertRaises(ErrorReglaNegocio):
            anular_pedido(pedido_id=pedido.pk)

        pedido_2 = abrir_pedido(
            mesa_id=self.mesa_libre.pk,
            mozo=self.mozo,
            items=[{'producto_id': self.pizza.pk, 'cantidad': 1}],
        )
        linea = pedido_2.detalles.first()
        linea.estado = EstadoDetalle.EN_PREPARACION
        linea.save(update_fields=['estado'])
        with self.assertRaises(ErrorReglaNegocio):
            anular_pedido(pedido_id=pedido_2.pk)

    def test_marcar_entregado_solo_desde_completado(self):
        pedido = abrir_pedido(
            mesa_id=self.mesa_libre.pk,
            mozo=self.mozo,
            items=[{'producto_id': self.pizza.pk, 'cantidad': 1}],
        )

        for estado_invalido in (
            EstadoPedido.PENDIENTE,
            EstadoPedido.EN_PREPARACION,
            EstadoPedido.ENTREGADO,
            EstadoPedido.CERRADO,
            EstadoPedido.ANULADO,
        ):
            pedido.estado = estado_invalido
            pedido.save(update_fields=['estado'])
            with self.assertRaises(ErrorReglaNegocio):
                marcar_entregado(pedido_id=pedido.pk)

        pedido.estado = EstadoPedido.COMPLETADO
        pedido.save(update_fields=['estado'])
        entregado = marcar_entregado(pedido_id=pedido.pk)
        self.assertEqual(entregado.estado, EstadoPedido.ENTREGADO)


class ServiciosCocinaTests(TestCase):
    """Pruebas unitarias para seguimiento y transiciones de Cocina (RF-7)."""

    def setUp(self):
        self.mozo = User.objects.create_user(username='mozo_cocina', password='password123')
        self.mesa_1 = crear_mesa(identificador='Mesa C1', capacidad=4)
        self.mesa_2 = crear_mesa(identificador='Mesa C2', capacidad=4)
        self.pizza = crear_producto(nombre='Pizza Suprema', precio=Decimal('42.00'))
        self.bebida = crear_producto(nombre='Jugo', precio=Decimal('9.00'))

    def test_obtener_pedidos_cocina_filtra_activos_en_orden_fifo(self):
        pedido_1 = abrir_pedido(
            mesa_id=self.mesa_1.pk,
            mozo=self.mozo,
            items=[{'producto_id': self.pizza.pk, 'cantidad': 1}],
        )
        pedido_2 = abrir_pedido(
            mesa_id=self.mesa_2.pk,
            mozo=self.mozo,
            items=[{'producto_id': self.bebida.pk, 'cantidad': 1}],
        )

        # Un pedido completado/entregado/cerrado/anulado no debe aparecer en Cocina
        mesa_3 = crear_mesa(identificador='Mesa C3', capacidad=2)
        pedido_completado = abrir_pedido(
            mesa_id=mesa_3.pk,
            mozo=self.mozo,
            items=[{'producto_id': self.pizza.pk, 'cantidad': 1}],
        )
        iniciar_preparacion_plato(detalle_id=pedido_completado.detalles.first().pk)
        completar_plato(detalle_id=pedido_completado.detalles.first().pk)

        visibles = list(obtener_pedidos_cocina())
        self.assertEqual([p.pk for p in visibles], [pedido_1.pk, pedido_2.pk])

    def test_flujo_paso_a_paso_promociona_pedido_al_completar_todos_los_platos(self):
        pedido = abrir_pedido(
            mesa_id=self.mesa_1.pk,
            mozo=self.mozo,
            items=[
                {'producto_id': self.pizza.pk, 'cantidad': 1},
                {'producto_id': self.bebida.pk, 'cantidad': 2},
            ],
        )
        d1, d2 = list(pedido.detalles.order_by('id'))

        # Iniciar el primer plato mueve el pedido a EN_PREPARACION
        iniciar_preparacion_plato(detalle_id=d1.pk)
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, EstadoPedido.EN_PREPARACION)

        # Completar solo el primer plato mantiene el pedido en EN_PREPARACION
        completar_plato(detalle_id=d1.pk)
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, EstadoPedido.EN_PREPARACION)

        # Al completar el último plato pendiente, el pedido pasa automáticamente a COMPLETADO
        iniciar_preparacion_plato(detalle_id=d2.pk)
        completar_plato(detalle_id=d2.pk)
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, EstadoPedido.COMPLETADO)
        self.assertEqual(list(obtener_pedidos_cocina()), [])

        # Si el mozo agrega otro plato antes de entregar, vuelve a EN_PREPARACION y reaparece en Cocina
        agregar_platos(
            pedido_id=pedido.pk,
            items=[{'producto_id': self.bebida.pk, 'cantidad': 1}],
        )
        self.assertEqual([p.pk for p in obtener_pedidos_cocina()], [pedido.pk])
        d3 = pedido.detalles.order_by('id').last()
        iniciar_preparacion_plato(detalle_id=d3.pk)
        completar_plato(detalle_id=d3.pk)
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, EstadoPedido.COMPLETADO)

    def test_bloquea_saltos_retrocesos_y_doble_transicion_concurrente(self):
        pedido = abrir_pedido(
            mesa_id=self.mesa_1.pk,
            mozo=self.mozo,
            items=[{'producto_id': self.pizza.pk, 'cantidad': 1}],
        )
        detalle = pedido.detalles.first()

        # Bloquea salto directo NO_PREPARADO -> COMPLETADO
        with self.assertRaises(ErrorReglaNegocio):
            completar_plato(detalle_id=detalle.pk)

        # Simula doble clic o dos cocineros iniciando a la vez con estado esperado NO_PREPARADO
        avanzar_estado_plato(
            detalle_id=detalle.pk,
            estado_esperado=EstadoDetalle.NO_PREPARADO,
        )
        with self.assertRaises(ErrorReglaNegocio):
            avanzar_estado_plato(
                detalle_id=detalle.pk,
                estado_esperado=EstadoDetalle.NO_PREPARADO,
            )

        # Verifica que quedó en EN_PREPARACION y no saltó a COMPLETADO
        detalle.refresh_from_db()
        self.assertEqual(detalle.estado, EstadoDetalle.EN_PREPARACION)

        # Completar y bloquear cualquier retroceso o transición repetida
        avanzar_estado_plato(
            detalle_id=detalle.pk,
            estado_esperado=EstadoDetalle.EN_PREPARACION,
        )
        with self.assertRaises(ErrorReglaNegocio):
            iniciar_preparacion_plato(detalle_id=detalle.pk)
        with self.assertRaises(ErrorReglaNegocio):
            completar_plato(detalle_id=detalle.pk)
        with self.assertRaises(ErrorReglaNegocio):
            avanzar_estado_plato(
                detalle_id=detalle.pk,
                estado_esperado=EstadoDetalle.COMPLETADO,
            )


class ServiciosCajaTests(TestCase):
    """Pruebas unitarias y de concurrencia para cobro y cierre en Caja (RF-9)."""

    def setUp(self):
        self.mozo = User.objects.create_user(username='mozo_caja', password='password123')
        self.cajero = User.objects.create_user(username='cajero_caja', password='password123')
        self.mesa = crear_mesa(identificador='Mesa Caja 1', capacidad=4)
        self.pizza = crear_producto(nombre='Pizza Cuatro Quesos', precio=Decimal('38.50'))
        self.bebida = crear_producto(nombre='Gaseosa 1.5L', precio=Decimal('11.25'))

    def _preparar_pedido_entregado(self):
        pedido = abrir_pedido(
            mesa_id=self.mesa.pk,
            mozo=self.mozo,
            items=[
                {'producto_id': self.pizza.pk, 'cantidad': 2},
                {'producto_id': self.bebida.pk, 'cantidad': 1},
            ],
        )
        for detalle in pedido.detalles.all():
            iniciar_preparacion_plato(detalle_id=detalle.pk)
            completar_plato(detalle_id=detalle.pk)
        return marcar_entregado(pedido_id=pedido.pk)

    def test_cobrar_y_cerrar_entregado_libera_mesa_e_impide_edicion_posterior(self):
        pedido = self._preparar_pedido_entregado()
        self.assertEqual([p.pk for p in obtener_pedidos_caja()], [pedido.pk])

        cerrado = cobrar_y_cerrar(
            pedido_id=pedido.pk,
            cajero=self.cajero,
            metodo_pago=MetodoPago.YAPE_PLIN,
        )
        self.mesa.refresh_from_db()

        self.assertEqual(cerrado.estado, EstadoPedido.CERRADO)
        self.assertEqual(cerrado.total_cobrado, Decimal('88.25'))
        self.assertEqual(cerrado.metodo_pago, MetodoPago.YAPE_PLIN)
        self.assertEqual(cerrado.cajero, self.cajero)
        self.assertIsNotNone(cerrado.cerrado_en)
        self.assertEqual(self.mesa.estado_operativo, EstadoMesa.LIBRE)
        self.assertEqual(list(obtener_pedidos_caja()), [])

        # Inmutabilidad posterior al cierre y rechazo de doble cobro
        detalle = cerrado.detalles.first()
        with self.assertRaises(ErrorReglaNegocio):
            agregar_platos(
                pedido_id=cerrado.pk,
                items=[{'producto_id': self.bebida.pk, 'cantidad': 1}],
            )
        with self.assertRaises(ErrorReglaNegocio):
            editar_cantidad_plato(pedido_id=cerrado.pk, detalle_id=detalle.pk, nueva_cantidad=5)
        with self.assertRaises(ErrorReglaNegocio):
            quitar_plato(pedido_id=cerrado.pk, detalle_id=detalle.pk)
        with self.assertRaises(ErrorReglaNegocio):
            anular_pedido(pedido_id=cerrado.pk)
        with self.assertRaises(ErrorReglaNegocio):
            marcar_entregado(pedido_id=cerrado.pk)
        with self.assertRaises(ErrorReglaNegocio):
            cobrar_y_cerrar(
                pedido_id=cerrado.pk,
                cajero=self.cajero,
                metodo_pago=MetodoPago.EFECTIVO,
            )

        # La mesa ya libre permite abrir un nuevo pedido
        nuevo = abrir_pedido(
            mesa_id=self.mesa.pk,
            mozo=self.mozo,
            items=[{'producto_id': self.bebida.pk, 'cantidad': 1}],
        )
        self.assertEqual(nuevo.estado, EstadoPedido.PENDIENTE)

    def test_rechaza_cobro_en_estados_no_entregados_y_metodo_invalido(self):
        pedido = abrir_pedido(
            mesa_id=self.mesa.pk,
            mozo=self.mozo,
            items=[{'producto_id': self.pizza.pk, 'cantidad': 1}],
        )

        # PENDIENTE
        with self.assertRaises(ErrorReglaNegocio):
            cobrar_y_cerrar(
                pedido_id=pedido.pk,
                cajero=self.cajero,
                metodo_pago=MetodoPago.EFECTIVO,
            )

        # EN_PREPARACION
        detalle = pedido.detalles.first()
        iniciar_preparacion_plato(detalle_id=detalle.pk)
        with self.assertRaises(ErrorReglaNegocio):
            cobrar_y_cerrar(
                pedido_id=pedido.pk,
                cajero=self.cajero,
                metodo_pago=MetodoPago.EFECTIVO,
            )

        # COMPLETADO (sin confirmar entrega del Mozo)
        completar_plato(detalle_id=detalle.pk)
        with self.assertRaises(ErrorReglaNegocio):
            cobrar_y_cerrar(
                pedido_id=pedido.pk,
                cajero=self.cajero,
                metodo_pago=MetodoPago.EFECTIVO,
            )

        # ENTREGADO pero método de pago inválido o vacío
        marcar_entregado(pedido_id=pedido.pk)
        for metodo_invalido in ('', 'CRIPTO', None):
            with self.assertRaises(ErrorReglaNegocio):
                cobrar_y_cerrar(
                    pedido_id=pedido.pk,
                    cajero=self.cajero,
                    metodo_pago=metodo_invalido,
                )

        # Pedido ANULADO
        mesa_2 = crear_mesa(identificador='Mesa Caja 2', capacidad=2)
        pedido_anulado = abrir_pedido(
            mesa_id=mesa_2.pk,
            mozo=self.mozo,
            items=[{'producto_id': self.bebida.pk, 'cantidad': 1}],
        )
        anular_pedido(pedido_id=pedido_anulado.pk)
        with self.assertRaises(ErrorReglaNegocio):
            cobrar_y_cerrar(
                pedido_id=pedido_anulado.pk,
                cajero=self.cajero,
                metodo_pago=MetodoPago.TARJETA,
            )


class ServiciosReportesTests(TestCase):
    """Pruebas unitarias y casos borde para reportes de ventas (RF-10)."""

    def setUp(self):
        self.mozo = User.objects.create_user(username='mozo_rep', password='password123')
        self.cajero = User.objects.create_user(username='cajero_rep', password='password123')
        self.mesa_1 = crear_mesa(identificador='Mesa R1', capacidad=4)
        self.mesa_2 = crear_mesa(identificador='Mesa R2', capacidad=4)
        self.mesa_3 = crear_mesa(identificador='Mesa R3', capacidad=4)
        self.mesa_4 = crear_mesa(identificador='Mesa R4', capacidad=4)
        self.pizza_a = crear_producto(nombre='Pizza A', precio=Decimal('30.00'))
        self.pizza_b = crear_producto(nombre='Pizza B', precio=Decimal('40.00'))
        self.bebida = crear_producto(nombre='Bebida C', precio=Decimal('10.00'))
        self.sin_ventas = crear_producto(nombre='Postre Sin Venta', precio=Decimal('15.00'))

    def _cerrar_comanda(self, mesa, items, fecha_cierre_dt=None):
        pedido = abrir_pedido(mesa_id=mesa.pk, mozo=self.mozo, items=items)
        for detalle in pedido.detalles.all():
            iniciar_preparacion_plato(detalle_id=detalle.pk)
            completar_plato(detalle_id=detalle.pk)
        marcar_entregado(pedido_id=pedido.pk)
        cerrado = cobrar_y_cerrar(
            pedido_id=pedido.pk,
            cajero=self.cajero,
            metodo_pago=MetodoPago.EFECTIVO,
        )
        if fecha_cierre_dt is not None:
            Pedido.objects.filter(pk=cerrado.pk).update(cerrado_en=fecha_cierre_dt)
            cerrado.refresh_from_db()
        return cerrado

    def test_reporte_por_defecto_hoy_rango_inclusivo_y_exclusion_estados(self):
        hoy = timezone.localdate()
        ayer = hoy - timedelta(days=1)
        zona = timezone.get_current_timezone()

        # Comanda cerrada hoy a las 23:55 hora local (debe incluirse)
        cierre_hoy_noche = timezone.make_aware(datetime.combine(hoy, time(23, 55)), zona)
        self._cerrar_comanda(
            self.mesa_1,
            [{'producto_id': self.pizza_a.pk, 'cantidad': 2}],
            fecha_cierre_dt=cierre_hoy_noche,
        )

        # Comanda cerrada ayer a las 23:59 hora local (no entra en reporte de hoy)
        cierre_ayer = timezone.make_aware(datetime.combine(ayer, time(23, 59)), zona)
        self._cerrar_comanda(
            self.mesa_2,
            [{'producto_id': self.pizza_b.pk, 'cantidad': 5}],
            fecha_cierre_dt=cierre_ayer,
        )

        # Pedido abierto (PENDIENTE) y pedido ANULADO de hoy no deben sumarse
        abrir_pedido(
            mesa_id=self.mesa_3.pk,
            mozo=self.mozo,
            items=[{'producto_id': self.pizza_b.pk, 'cantidad': 3}],
        )
        pedido_anulado = abrir_pedido(
            mesa_id=self.mesa_4.pk,
            mozo=self.mozo,
            items=[{'producto_id': self.bebida.pk, 'cantidad': 4}],
        )
        anular_pedido(pedido_id=pedido_anulado.pk)

        reporte_hoy = generar_reporte_ventas()
        self.assertEqual(reporte_hoy['fecha_inicio'], hoy)
        self.assertEqual(reporte_hoy['fecha_fin'], hoy)
        self.assertEqual(reporte_hoy['cantidad_comandas'], 1)
        self.assertEqual(reporte_hoy['total_vendido'], Decimal('60.00'))
        self.assertEqual(len(reporte_hoy['platos_vendidos']), 1)
        self.assertEqual(reporte_hoy['platos_vendidos'][0]['producto__nombre'], 'Pizza A')

        # Rango de un solo día para ayer
        reporte_ayer = generar_reporte_ventas(fecha_inicio=ayer, fecha_fin=ayer)
        self.assertEqual(reporte_ayer['cantidad_comandas'], 1)
        self.assertEqual(reporte_ayer['total_vendido'], Decimal('200.00'))

    def test_ranking_desempate_productos_desactivados_y_rango_vacio_o_invertido(self):
        hoy = timezone.localdate()

        # Venta 1: 2 Pizza B (80.00) y 2 Pizza A (60.00) -> empate en 2 unidades, gana Pizza B por monto
        self._cerrar_comanda(
            self.mesa_1,
            [
                {'producto_id': self.pizza_a.pk, 'cantidad': 2},
                {'producto_id': self.pizza_b.pk, 'cantidad': 2},
            ],
        )
        # Venta 2: 3 Bebida C (30.00) -> queda 1ro por unidades (3 > 2)
        self._cerrar_comanda(
            self.mesa_2,
            [{'producto_id': self.bebida.pk, 'cantidad': 3}],
        )

        # Desactivar Bebida C posteriormente: sigue apareciendo en el reporte histórico
        retirar_o_eliminar_producto(producto_id=self.bebida.pk)

        reporte = generar_reporte_ventas(fecha_inicio=hoy, fecha_fin=hoy)
        self.assertEqual(reporte['cantidad_comandas'], 2)
        self.assertEqual(reporte['total_vendido'], Decimal('170.00'))

        nombres_ordenados = [p['producto__nombre'] for p in reporte['platos_vendidos']]
        self.assertEqual(nombres_ordenados, ['Bebida C', 'Pizza B', 'Pizza A'])
        self.assertFalse(reporte['platos_vendidos'][0]['producto__activo'])
        self.assertNotIn('Postre Sin Venta', nombres_ordenados)

        # Rango futuro sin ventas
        futuro = hoy + timedelta(days=10)
        reporte_vacio = generar_reporte_ventas(fecha_inicio=futuro, fecha_fin=futuro)
        self.assertEqual(reporte_vacio['cantidad_comandas'], 0)
        self.assertEqual(reporte_vacio['total_vendido'], Decimal('0.00'))
        self.assertEqual(reporte_vacio['platos_vendidos'], [])

        # Rango invertido
        with self.assertRaises(ErrorReglaNegocio):
            generar_reporte_ventas(fecha_inicio=hoy, fecha_fin=hoy - timedelta(days=1))


class FiltrosYOrdenamientoMesasTests(TestCase):
    """Pruebas unitarias para filtrado y ordenamiento dinámico de mesas (RF-2, RF-7)."""

    def setUp(self):
        self.mozo = User.objects.create_user(username='mozo_filtro_mesas', password='password123')
        self.mesa_1 = crear_mesa(identificador='Mesa 1', capacidad=2)
        self.salon_vip = crear_mesa(identificador='Salón VIP', capacidad=8)
        self.terraza_sur = crear_mesa(identificador='Terraza Sur', capacidad=6)
        self.terraza_norte = crear_mesa(identificador='Terraza Norte', capacidad=4)

        # Terraza Sur ocupada con pedido abierto
        Pedido.objects.create(
            mesa=self.terraza_sur,
            mozo=self.mozo,
            estado=EstadoPedido.PENDIENTE,
        )
        self.terraza_sur.estado_operativo = EstadoMesa.OCUPADA
        self.terraza_sur.save(update_fields=['estado_operativo'])

        # Terraza Norte desactivada conservando historial cerrado
        Pedido.objects.create(
            mesa=self.terraza_norte,
            mozo=self.mozo,
            estado=EstadoPedido.CERRADO,
        )
        retirar_o_eliminar_mesa(mesa_id=self.terraza_norte.pk)

    def test_orden_defecto_busqueda_parcial_espacios_y_combinacion_y(self):
        defecto, orden, direccion = listar_mesas_filtradas()
        self.assertEqual(orden, '')
        self.assertEqual(direccion, 'asc')
        self.assertEqual(
            [m.identificador for m in defecto],
            ['Mesa 1', 'Salón VIP', 'Terraza Sur', 'Terraza Norte'],
        )

        # Solo espacios equivale a no filtrar
        solo_espacios, _, _ = listar_mesas_filtradas(busqueda='    ')
        self.assertEqual(solo_espacios.count(), 4)

        # Búsqueda parcial con mayúsculas, espacios múltiples y tildes
        coincidencia_espacios, _, _ = listar_mesas_filtradas(busqueda='  TERRAZA   sur ')
        self.assertEqual([m.identificador for m in coincidencia_espacios], ['Terraza Sur'])

        coincidencia_tilde, _, _ = listar_mesas_filtradas(busqueda=' SALÓN ')
        self.assertEqual([m.identificador for m in coincidencia_tilde], ['Salón VIP'])

        # Lógica Y combinando los 5 filtros
        combinado, _, _ = listar_mesas_filtradas(
            busqueda='terraza',
            estado_operativo=EstadoMesa.LIBRE,
            disponibilidad='DESACTIVADA',
            capacidad_min=4,
            capacidad_max=6,
        )
        self.assertEqual([m.identificador for m in combinado], ['Terraza Norte'])

        # Extremos únicos de capacidad
        solo_min, _, _ = listar_mesas_filtradas(capacidad_min=6)
        self.assertEqual(
            {m.identificador for m in solo_min},
            {'Salón VIP', 'Terraza Sur'},
        )
        solo_max, _, _ = listar_mesas_filtradas(capacidad_max=4)
        self.assertEqual(
            {m.identificador for m in solo_max},
            {'Mesa 1', 'Terraza Norte'},
        )

    def test_validaciones_rango_capacidad_estados_y_ordenamiento_seguro(self):
        with self.assertRaises(ErrorReglaNegocio):
            listar_mesas_filtradas(capacidad_min=6, capacidad_max=4)

        for invalido in (0, -1, 2.5, '2.5', 'abc', True):
            with self.assertRaises(ErrorReglaNegocio):
                listar_mesas_filtradas(capacidad_min=invalido)
            with self.assertRaises(ErrorReglaNegocio):
                listar_mesas_filtradas(capacidad_max=invalido)

        with self.assertRaises(ErrorReglaNegocio):
            listar_mesas_filtradas(estado_operativo='RESERVADA')
        with self.assertRaises(ErrorReglaNegocio):
            listar_mesas_filtradas(disponibilidad='SUSPENDIDA')

        por_cap_desc, orden_ok, dir_ok = listar_mesas_filtradas(
            ordenar='capacidad',
            direccion='desc',
        )
        self.assertEqual((orden_ok, dir_ok), ('capacidad', 'desc'))
        self.assertEqual(
            [m.capacidad for m in por_cap_desc],
            [8, 6, 4, 2],
        )

        por_id_desc, _, _ = listar_mesas_filtradas(ordenar='identificador', direccion='desc')
        self.assertEqual(
            [m.identificador for m in por_id_desc],
            ['Terraza Sur', 'Terraza Norte', 'Salón VIP', 'Mesa 1'],
        )

        por_est_desc, _, _ = listar_mesas_filtradas(ordenar='estado_operativo', direccion='desc')
        self.assertEqual(por_est_desc.first().identificador, 'Terraza Sur')

        por_act_asc, _, _ = listar_mesas_filtradas(ordenar='activa', direccion='asc')
        self.assertEqual(por_act_asc.first().identificador, 'Terraza Norte')

        # Columna fuera de lista blanca regresa al orden por defecto
        seguro, orden_inv, _ = listar_mesas_filtradas(ordenar='creada_en; DROP TABLE')
        self.assertEqual(orden_inv, '')
        self.assertEqual(
            [m.identificador for m in seguro],
            ['Mesa 1', 'Salón VIP', 'Terraza Sur', 'Terraza Norte'],
        )


class FiltrosYOrdenamientoCartaTests(TestCase):
    """Pruebas unitarias para filtrado y ordenamiento dinámico en la carta (RF-3, RF-7)."""

    def setUp(self):
        self.mozo = User.objects.create_user(username='mozo_filtro_carta', password='password123')
        self.mesa = crear_mesa(identificador='Mesa FC', capacidad=4)
        self.americana = crear_producto(nombre='Pizza Americana', precio=Decimal('34.90'))
        self.jamon = crear_producto(nombre='Pizza Jamón', precio=Decimal('39.50'))
        self.bebida = crear_producto(nombre='Bebida Chica', precio=Decimal('8.00'))
        self.hawaiana = crear_producto(
            nombre='Pizza Hawaiana',
            precio=Decimal('32.00'),
            activo=False,
        )
        pedido = Pedido.objects.create(mesa=self.mesa, mozo=self.mozo, estado=EstadoPedido.CERRADO)
        DetallePedido.objects.create(
            pedido=pedido,
            producto=self.jamon,
            nombre_producto=self.jamon.nombre,
            precio_unitario=self.jamon.precio,
            cantidad=1,
        )

    def test_orden_defecto_busqueda_espacios_rangos_y_combinacion_y(self):
        defecto, orden, direccion = listar_productos_filtrados()
        self.assertEqual(orden, '')
        self.assertEqual(direccion, 'asc')
        lista_defecto = list(defecto)
        self.assertEqual(
            [p.nombre for p in lista_defecto],
            ['Bebida Chica', 'Pizza Americana', 'Pizza Jamón', 'Pizza Hawaiana'],
        )
        self.assertTrue(next(p for p in lista_defecto if p.pk == self.jamon.pk).tiene_pedidos)
        self.assertFalse(next(p for p in lista_defecto if p.pk == self.americana.pk).tiene_pedidos)

        # Solo espacios equivale a no filtrar
        solo_espacios, _, _ = listar_productos_filtrados(busqueda='    ')
        self.assertEqual(solo_espacios.count(), 4)

        # Búsqueda parcial con mayúsculas, espacios múltiples y tildes
        por_espacios, _, _ = listar_productos_filtrados(busqueda='  PIZZA   americana ')
        self.assertEqual([p.nombre for p in por_espacios], ['Pizza Americana'])

        por_tilde, _, _ = listar_productos_filtrados(busqueda=' JAMÓN ')
        self.assertEqual([p.nombre for p in por_tilde], ['Pizza Jamón'])

        # Lógica Y
        combinado, _, _ = listar_productos_filtrados(
            busqueda='pizza',
            disponibilidad='ACTIVO',
            precio_min=Decimal('35.00'),
            precio_max=Decimal('40.00'),
        )
        self.assertEqual([p.nombre for p in combinado], ['Pizza Jamón'])

        desactivados, _, _ = listar_productos_filtrados(disponibilidad='DESACTIVADO')
        self.assertEqual([p.nombre for p in desactivados], ['Pizza Hawaiana'])

        # Extremos únicos de precio
        solo_min, _, _ = listar_productos_filtrados(precio_min=Decimal('35.00'))
        self.assertEqual([p.nombre for p in solo_min], ['Pizza Jamón'])

        solo_max, _, _ = listar_productos_filtrados(precio_max=Decimal('34.90'))
        self.assertEqual(
            {p.nombre for p in solo_max},
            {'Bebida Chica', 'Pizza Americana', 'Pizza Hawaiana'},
        )

    def test_validaciones_precio_disponibilidad_y_ordenamiento_seguro(self):
        with self.assertRaises(ErrorReglaNegocio):
            listar_productos_filtrados(
                precio_min=Decimal('40.00'),
                precio_max=Decimal('20.00'),
            )

        for invalido in (
            Decimal('0.00'),
            Decimal('-5.00'),
            Decimal('12.345'),
            15.5,
            True,
            'abc',
        ):
            with self.assertRaises(ErrorReglaNegocio):
                listar_productos_filtrados(precio_min=invalido)
            with self.assertRaises(ErrorReglaNegocio):
                listar_productos_filtrados(precio_max=invalido)

        with self.assertRaises(ErrorReglaNegocio):
            listar_productos_filtrados(disponibilidad='PENDIENTE')

        por_precio_desc, orden_ok, dir_ok = listar_productos_filtrados(
            ordenar='precio',
            direccion='desc',
        )
        self.assertEqual((orden_ok, dir_ok), ('precio', 'desc'))
        self.assertEqual(
            [p.nombre for p in por_precio_desc],
            ['Pizza Jamón', 'Pizza Americana', 'Pizza Hawaiana', 'Bebida Chica'],
        )

        por_nombre_desc, _, _ = listar_productos_filtrados(ordenar='nombre', direccion='desc')
        self.assertEqual(
            [p.nombre for p in por_nombre_desc],
            ['Pizza Jamón', 'Pizza Hawaiana', 'Pizza Americana', 'Bebida Chica'],
        )

        por_activo_asc, _, _ = listar_productos_filtrados(ordenar='activo', direccion='asc')
        self.assertEqual(por_activo_asc.first().nombre, 'Pizza Hawaiana')

        seguro, orden_inv, _ = listar_productos_filtrados(ordenar='creado_en; DROP TABLE')
        self.assertEqual(orden_inv, '')
        self.assertEqual(
            [p.nombre for p in seguro],
            ['Bebida Chica', 'Pizza Americana', 'Pizza Jamón', 'Pizza Hawaiana'],
        )





