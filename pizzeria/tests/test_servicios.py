import csv
import io
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.test import TestCase
from django.utils import timezone
from openpyxl import load_workbook

from cuentas.models import RolUsuario
from cuentas.servicios import crear_usuario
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
    ESTADOS_VISIBLES_POR_ROL,
    ErrorReglaNegocio,
    abrir_pedido,
    agregar_platos,
    anular_pedido,
    avanzar_estado_plato,
    cobrar_y_cerrar,
    completar_plato,
    consultar_pedidos,
    crear_mesa,
    crear_producto,
    editar_cantidad_plato,
    editar_mesa,
    editar_producto,
    exportar_consulta_pedidos_archivo,
    exportar_reporte_ventas_archivo,
    generar_reporte_ventas,
    iniciar_preparacion_plato,
    listar_mesas_filtradas,
    listar_productos_filtrados,
    marcar_entregado,
    obtener_pedidos_caja,
    obtener_pedidos_cocina,
    quitar_plato,
    resolver_orden,
    retirar_o_eliminar_mesa,
    retirar_o_eliminar_producto,
    sanitizar_celda,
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


class ConsultarPedidosServiciosTests(TestCase):
    """Pruebas unitarias para consultar_pedidos con visibilidad por rol, RF-6 y ordenamiento."""

    def setUp(self):
        self.admin = crear_usuario(
            nombre_usuario='admin_cons',
            contrasena='password123',
            rol=RolUsuario.ADMINISTRACION,
        )
        self.mozo_a = crear_usuario(
            nombre_usuario='mozo_alfa',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.mozo_b = crear_usuario(
            nombre_usuario='mozo_beta',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.cocina = crear_usuario(
            nombre_usuario='cocina_cons',
            contrasena='password123',
            rol=RolUsuario.COCINA,
        )
        self.caja = crear_usuario(
            nombre_usuario='caja_cons',
            contrasena='password123',
            rol=RolUsuario.CAJA,
        )
        self.sin_perfil = User.objects.create_user(username='sin_perfil', password='password123')

        self.mesa_1 = crear_mesa(identificador='Mesa 01', capacidad=4)
        self.mesa_2 = crear_mesa(identificador='Mesa 02', capacidad=4)
        self.mesa_retirada = crear_mesa(identificador='Mesa Retirada', capacidad=2)

        self.pizza_20 = crear_producto(nombre='Pizza 20', precio=Decimal('20.00'))
        self.pizza_50 = crear_producto(nombre='Pizza 50', precio=Decimal('50.00'))

        zona = timezone.get_current_timezone()
        hoy = timezone.localdate()
        ayer = hoy - timedelta(days=1)

        # Pedido 1 (mozo_a, PENDIENTE, hoy) - total calculado 40.00
        self.p_pendiente = abrir_pedido(
            mesa_id=self.mesa_1.pk,
            mozo=self.mozo_a,
            items=[{'producto_id': self.pizza_20.pk, 'cantidad': 2}],
        )
        Pedido.objects.filter(pk=self.p_pendiente.pk).update(
            creado_en=timezone.make_aware(datetime.combine(hoy, time(10, 0)), zona)
        )

        # Pedido 2 (mozo_b, EN_PREPARACION, hoy) - total calculado 50.00
        self.p_prep = abrir_pedido(
            mesa_id=self.mesa_2.pk,
            mozo=self.mozo_b,
            items=[{'producto_id': self.pizza_50.pk, 'cantidad': 1}],
        )
        iniciar_preparacion_plato(detalle_id=self.p_prep.detalles.first().pk)
        Pedido.objects.filter(pk=self.p_prep.pk).update(
            creado_en=timezone.make_aware(datetime.combine(hoy, time(12, 0)), zona)
        )

        # Pedido 3 (mozo_a, COMPLETADO, hoy) - en mesa_retirada -> luego entregamos/cerramos o creamos aparte
        self.p_completado = abrir_pedido(
            mesa_id=self.mesa_retirada.pk,
            mozo=self.mozo_a,
            items=[{'producto_id': self.pizza_20.pk, 'cantidad': 1}],
        )
        d3 = self.p_completado.detalles.first()
        iniciar_preparacion_plato(detalle_id=d3.pk)
        completar_plato(detalle_id=d3.pk)
        Pedido.objects.filter(pk=self.p_completado.pk).update(
            creado_en=timezone.make_aware(datetime.combine(hoy, time(14, 0)), zona)
        )

        # Pedido 4 (mozo_b, ENTREGADO, ayer) - total calculado 100.00
        mesa_ent = crear_mesa(identificador='Mesa 03', capacidad=6)
        self.p_entregado = abrir_pedido(
            mesa_id=mesa_ent.pk,
            mozo=self.mozo_b,
            items=[{'producto_id': self.pizza_50.pk, 'cantidad': 2}],
        )
        d4 = self.p_entregado.detalles.first()
        iniciar_preparacion_plato(detalle_id=d4.pk)
        completar_plato(detalle_id=d4.pk)
        marcar_entregado(pedido_id=self.p_entregado.pk)
        Pedido.objects.filter(pk=self.p_entregado.pk).update(
            creado_en=timezone.make_aware(datetime.combine(ayer, time(18, 0)), zona)
        )

        # Pedido 5 (mozo_retirado + mesa_retirada histórico, CERRADO, ayer) - total cobrado 120.00
        self.mozo_retirado = crear_usuario(
            nombre_usuario='mozo_retirado',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.mesa_historica = crear_mesa(identificador='Mesa Histórica', capacidad=4)
        self.p_cerrado = abrir_pedido(
            mesa_id=self.mesa_historica.pk,
            mozo=self.mozo_retirado,
            items=[{'producto_id': self.pizza_50.pk, 'cantidad': 2}, {'producto_id': self.pizza_20.pk, 'cantidad': 1}],
        )
        for det in self.p_cerrado.detalles.all():
            iniciar_preparacion_plato(detalle_id=det.pk)
            completar_plato(detalle_id=det.pk)
        marcar_entregado(pedido_id=self.p_cerrado.pk)
        cobrar_y_cerrar(
            pedido_id=self.p_cerrado.pk,
            cajero=self.caja,
            metodo_pago=MetodoPago.TARJETA,
        )
        Pedido.objects.filter(pk=self.p_cerrado.pk).update(
            creado_en=timezone.make_aware(datetime.combine(ayer, time(23, 59)), zona)
        )
        retirar_o_eliminar_mesa(mesa_id=self.mesa_historica.pk)
        self.mozo_retirado.is_active = False
        self.mozo_retirado.save(update_fields=['is_active'])

        # Pedido 6 (mozo_a, ANULADO, hoy) - total calculado 20.00
        mesa_anul = crear_mesa(identificador='Mesa 04', capacidad=2)
        self.p_anulado = abrir_pedido(
            mesa_id=mesa_anul.pk,
            mozo=self.mozo_a,
            items=[{'producto_id': self.pizza_20.pk, 'cantidad': 1}],
        )
        anular_pedido(pedido_id=self.p_anulado.pk)
        Pedido.objects.filter(pk=self.p_anulado.pk).update(
            creado_en=timezone.make_aware(datetime.combine(hoy, time(16, 0)), zona)
        )

    def test_visibilidad_estricta_por_rol_y_busqueda_numero_sin_revelar_existencia(self):
        self.assertEqual(set(ESTADOS_VISIBLES_POR_ROL.keys()), set(RolUsuario.values))

        with self.assertRaises(ErrorReglaNegocio):
            consultar_pedidos(usuario=self.sin_perfil)

        # Administración ve todo el historial (6 pedidos) ordenado del más reciente al más antiguo
        res_admin = consultar_pedidos(usuario=self.admin)
        self.assertEqual(
            [p.pk for p in res_admin['pedidos']],
            [
                self.p_anulado.pk,
                self.p_completado.pk,
                self.p_prep.pk,
                self.p_pendiente.pk,
                self.p_cerrado.pk,
                self.p_entregado.pk,
            ],
        )

        # Mozo ve todos los estados únicamente de sus propios pedidos
        res_mozo_a = consultar_pedidos(usuario=self.mozo_a)
        self.assertEqual(
            {p.pk for p in res_mozo_a['pedidos']},
            {self.p_pendiente.pk, self.p_completado.pk, self.p_anulado.pk},
        )
        # Mozo buscando número de pedido de otro mozo recibe 0 sin revelar existencia
        res_ajeno = consultar_pedidos(usuario=self.mozo_a, numero_pedido=self.p_prep.pk)
        self.assertEqual(res_ajeno['pedidos'].count(), 0)
        # Mozo no puede usar mozo_id para ver pedidos de otro mozo
        res_mozo_probe = consultar_pedidos(usuario=self.mozo_a, mozo_id=self.mozo_b.pk)
        self.assertEqual(
            {p.pk for p in res_mozo_probe['pedidos']},
            {self.p_pendiente.pk, self.p_completado.pk, self.p_anulado.pk},
        )

        # Cocina ve solo Pendiente y En preparación
        res_cocina = consultar_pedidos(usuario=self.cocina)
        self.assertEqual(
            {p.pk for p in res_cocina['pedidos']},
            {self.p_pendiente.pk, self.p_prep.pk},
        )
        res_cocina_ajeno = consultar_pedidos(usuario=self.cocina, numero_pedido=self.p_cerrado.pk)
        self.assertEqual(res_cocina_ajeno['pedidos'].count(), 0)

        # Caja ve solo Entregado y Cerrado
        res_caja = consultar_pedidos(usuario=self.caja)
        self.assertEqual(
            {p.pk for p in res_caja['pedidos']},
            {self.p_entregado.pk, self.p_cerrado.pk},
        )
        res_caja_ajeno = consultar_pedidos(usuario=self.caja, numero_pedido=self.p_pendiente.pk)
        self.assertEqual(res_caja_ajeno['pedidos'].count(), 0)

    def test_validaciones_estado_numero_y_rango_fechas_creacion(self):
        # Estados prohibidos por rol y estado inexistente
        with self.assertRaises(ErrorReglaNegocio):
            consultar_pedidos(usuario=self.cocina, estado=EstadoPedido.CERRADO)
        with self.assertRaises(ErrorReglaNegocio):
            consultar_pedidos(usuario=self.caja, estado=EstadoPedido.PENDIENTE)
        with self.assertRaises(ErrorReglaNegocio):
            consultar_pedidos(usuario=self.admin, estado='INVENTADO')

        # Números inválidos
        for invalido in (0, -3, 'abc', 1.5, True):
            with self.assertRaises(ErrorReglaNegocio):
                consultar_pedidos(usuario=self.admin, numero_pedido=invalido)

        # Fechas inválidas e invertidas
        hoy = timezone.localdate()
        ayer = hoy - timedelta(days=1)
        with self.assertRaises(ErrorReglaNegocio):
            consultar_pedidos(usuario=self.admin, fecha_inicio='2026-02-30')
        with self.assertRaises(ErrorReglaNegocio):
            consultar_pedidos(usuario=self.admin, fecha_fin='no-es-fecha')
        with self.assertRaises(ErrorReglaNegocio):
            consultar_pedidos(usuario=self.admin, fecha_inicio=hoy, fecha_fin=ayer)

        # Rango exacto inclusivo local 00:00..23:59 y extremos únicos
        res_ayer = consultar_pedidos(usuario=self.admin, fecha_inicio=ayer, fecha_fin=ayer)
        self.assertEqual({p.pk for p in res_ayer['pedidos']}, {self.p_entregado.pk, self.p_cerrado.pk})

        res_desde_hoy = consultar_pedidos(usuario=self.admin, fecha_inicio=hoy)
        self.assertEqual(res_desde_hoy['pedidos'].count(), 4)

        res_hasta_ayer = consultar_pedidos(usuario=self.admin, fecha_fin=ayer.isoformat())
        self.assertEqual({p.pk for p in res_hasta_ayer['pedidos']}, {self.p_entregado.pk, self.p_cerrado.pk})

    def test_rf6_desactivados_y_ordenamiento_por_todas_las_columnas(self):
        # Con incluir_desactivados=False, filtros específicos de mesa/mozo desactivado se limpian con aviso
        res_limpio = consultar_pedidos(
            usuario=self.admin,
            mesa_id=self.mesa_historica.pk,
            mozo_id=self.mozo_retirado.pk,
            incluir_desactivados=False,
        )
        self.assertTrue(res_limpio['limpio_desactivados'])
        self.assertEqual(len(res_limpio['avisos']), 2)
        self.assertIsNone(res_limpio['filtros_limpios']['mesa_id'])
        self.assertIsNone(res_limpio['filtros_limpios']['mozo_id'])
        # Historial general sigue incluyendo el pedido de la mesa/mozo desactivados
        self.assertEqual(res_limpio['pedidos'].count(), 6)

        # Con incluir_desactivados=True sí filtra por la mesa y mozo desactivados sin avisos
        res_desact = consultar_pedidos(
            usuario=self.admin,
            mesa_id=self.mesa_historica.pk,
            mozo_id=self.mozo_retirado.pk,
            incluir_desactivados=True,
        )
        self.assertFalse(res_desact['limpio_desactivados'])
        self.assertEqual(res_desact['avisos'], [])
        self.assertEqual([p.pk for p in res_desact['pedidos']], [self.p_cerrado.pk])

        # Ordenamiento por cada columna de la lista blanca + Paginator sin fallos
        res_total_desc = consultar_pedidos(usuario=self.admin, ordenar='total', direccion='desc')
        self.assertEqual(res_total_desc['pedidos'].first().total_mostrado, Decimal('120.00'))
        for columna in (
            'numero',
            'mesa',
            'mozo',
            'estado',
            'creado_en',
            'cerrado_en',
            'metodo_pago',
            'total',
        ):
            for direccion in ('asc', 'desc'):
                res_ord = consultar_pedidos(
                    usuario=self.admin,
                    ordenar=columna,
                    direccion=direccion,
                )
                self.assertEqual((res_ord['orden_actual'], res_ord['direccion_actual']), (columna, direccion))
                paginador = Paginator(res_ord['pedidos'], 10)
                self.assertEqual(paginador.get_page(1).object_list.__len__(), 6)

        # Columna insegura vuelve al orden por defecto y resolver_orden reexportado funciona
        res_inseguro = consultar_pedidos(usuario=self.admin, ordenar='total; DROP TABLE')
        self.assertEqual(res_inseguro['orden_actual'], '')
        self.assertEqual(res_inseguro['pedidos'].first().pk, self.p_anulado.pk)
        criterios, col, _ = resolver_orden('numero', 'desc', {'numero': 'id'}, ('-creado_en', '-id'))
        self.assertEqual((criterios, col), (('-id', '-id'), 'numero'))


class ReportesAvanzadosServiciosTests(TestCase):
    """Pruebas unitarias para filtros avanzados, cálculo por producto y orden en reportes (RF-5–RF-7)."""

    def setUp(self):
        self.mozo_1 = crear_usuario(
            nombre_usuario='mozo_rep1',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.mozo_2 = crear_usuario(
            nombre_usuario='mozo_rep2',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.cajero = crear_usuario(
            nombre_usuario='cajero_rep_av',
            contrasena='password123',
            rol=RolUsuario.CAJA,
        )
        self.mesa_1 = crear_mesa(identificador='Mesa RA1', capacidad=4)
        self.mesa_2 = crear_mesa(identificador='Mesa RA2', capacidad=4)
        self.pizza = crear_producto(nombre='Pizza Especial', precio=Decimal('30.00'))
        self.bebida = crear_producto(nombre='Limonada', precio=Decimal('10.00'))

    def _cerrar(self, mesa, mozo, items, metodo_pago, cierre_dt=None):
        ped = abrir_pedido(mesa_id=mesa.pk, mozo=mozo, items=items)
        for det in ped.detalles.all():
            iniciar_preparacion_plato(detalle_id=det.pk)
            completar_plato(detalle_id=det.pk)
        marcar_entregado(pedido_id=ped.pk)
        cerrado = cobrar_y_cerrar(pedido_id=ped.pk, cajero=self.cajero, metodo_pago=metodo_pago)
        if cierre_dt is not None:
            Pedido.objects.filter(pk=cerrado.pk).update(cerrado_en=cierre_dt)
            cerrado.refresh_from_db()
        return cerrado

    def test_filtros_combinados_calculo_aislado_producto_y_exclusion_no_cerrados(self):
        hoy = timezone.localdate()
        ayer = hoy - timedelta(days=1)
        zona = timezone.get_current_timezone()
        cierre_ayer = timezone.make_aware(datetime.combine(ayer, time(15, 0)), zona)
        cierre_hoy = timezone.make_aware(datetime.combine(hoy, time(12, 0)), zona)

        # Comanda 1 (hoy, mesa_1, mozo_1, TARJETA): 2x Pizza (60.00) + 3x Limonada (30.00) = 90.00
        self._cerrar(
            self.mesa_1,
            self.mozo_1,
            [
                {'producto_id': self.pizza.pk, 'cantidad': 2},
                {'producto_id': self.bebida.pk, 'cantidad': 3},
            ],
            MetodoPago.TARJETA,
            cierre_dt=cierre_hoy,
        )
        # Comanda 2 (ayer, mesa_2, mozo_2, EFECTIVO): 1x Pizza (30.00)
        self._cerrar(
            self.mesa_2,
            self.mozo_2,
            [{'producto_id': self.pizza.pk, 'cantidad': 1}],
            MetodoPago.EFECTIVO,
            cierre_dt=cierre_ayer,
        )

        # Actualizamos precio actual de Pizza y cerramos Comanda 3 hoy @ 35.00 (RNF-4)
        editar_producto(
            producto_id=self.pizza.pk,
            nombre='Pizza Especial',
            precio=Decimal('35.00'),
            activo=True,
        )
        self._cerrar(
            self.mesa_1,
            self.mozo_1,
            [{'producto_id': self.pizza.pk, 'cantidad': 1}],
            MetodoPago.EFECTIVO,
            cierre_dt=cierre_hoy,
        )

        # Pedidos no cerrados (PENDIENTE y ANULADO) no deben afectar métricas ni listado
        abrir_pedido(
            mesa_id=self.mesa_2.pk,
            mozo=self.mozo_2,
            items=[{'producto_id': self.pizza.pk, 'cantidad': 5}],
        )
        mesa_anul = crear_mesa(identificador='Mesa Anul Rep', capacidad=2)
        p_anul = abrir_pedido(
            mesa_id=mesa_anul.pk,
            mozo=self.mozo_1,
            items=[{'producto_id': self.bebida.pk, 'cantidad': 4}],
        )
        anular_pedido(pedido_id=p_anul.pk)

        # Combinación Y sin producto_id
        rep_y = generar_reporte_ventas(
            fecha_inicio=ayer,
            fecha_fin=hoy,
            metodo_pago=MetodoPago.EFECTIVO,
            mesa_id=self.mesa_1.pk,
            mozo_id=self.mozo_1.pk,
        )
        self.assertEqual(rep_y['cantidad_comandas'], 1)
        self.assertEqual(rep_y['total_vendido'], Decimal('35.00'))
        self.assertIsNone(rep_y['producto_filtrado'])

        # Cálculo aislado por producto en comandas mixtas conservando precios históricos (60.00 + 35.00)
        rep_prod = generar_reporte_ventas(
            fecha_inicio=hoy,
            fecha_fin=hoy,
            producto_id=self.pizza.pk,
        )
        self.assertEqual(rep_prod['cantidad_comandas'], 2)
        self.assertEqual(rep_prod['total_vendido'], Decimal('95.00'))
        self.assertEqual(rep_prod['producto_filtrado'], 'Pizza Especial')
        self.assertEqual(len(rep_prod['platos_vendidos']), 1)
        self.assertEqual(rep_prod['platos_vendidos'][0]['unidades_vendidas'], 3)
        self.assertEqual(rep_prod['platos_vendidos'][0]['monto_recaudado'], Decimal('95.00'))

        # Producto + método de pago combinados
        rep_prod_tarjeta = generar_reporte_ventas(
            fecha_inicio=hoy,
            fecha_fin=hoy,
            metodo_pago=MetodoPago.TARJETA,
            producto_id=self.pizza.pk,
        )
        self.assertEqual(rep_prod_tarjeta['cantidad_comandas'], 1)
        self.assertEqual(rep_prod_tarjeta['total_vendido'], Decimal('60.00'))

    def test_desactivados_rf6_extremos_unicos_ordenamiento_y_errores(self):
        hoy = timezone.localdate()
        ayer = hoy - timedelta(days=1)
        zona = timezone.get_current_timezone()
        cierre_ayer = timezone.make_aware(datetime.combine(ayer, time(18, 0)), zona)
        cierre_hoy = timezone.make_aware(datetime.combine(hoy, time(11, 0)), zona)

        mesa_baja = crear_mesa(identificador='Mesa Baja Rep', capacidad=2)
        mozo_baja = crear_usuario(
            nombre_usuario='mozo_baja_rep',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        prod_baja = crear_producto(nombre='Postre Baja', precio=Decimal('25.00'))

        self._cerrar(
            mesa_baja,
            mozo_baja,
            [{'producto_id': prod_baja.pk, 'cantidad': 1}],
            MetodoPago.YAPE_PLIN,
            cierre_dt=cierre_ayer,
        )
        self._cerrar(
            self.mesa_1,
            self.mozo_1,
            [{'producto_id': self.bebida.pk, 'cantidad': 5}],
            MetodoPago.EFECTIVO,
            cierre_dt=cierre_hoy,
        )

        retirar_o_eliminar_mesa(mesa_id=mesa_baja.pk)
        retirar_o_eliminar_producto(producto_id=prod_baja.pk)
        mozo_baja.is_active = False
        mozo_baja.save(update_fields=['is_active'])

        # RF-6: sin filtro específico conserva historial; con IDs desactivados y toggle apagado limpia los 3
        rep_limpio = generar_reporte_ventas(
            fecha_inicio=ayer,
            fecha_fin=hoy,
            mesa_id=mesa_baja.pk,
            mozo_id=mozo_baja.pk,
            producto_id=prod_baja.pk,
            incluir_desactivados=False,
        )
        self.assertTrue(rep_limpio['limpio_desactivados'])
        self.assertEqual(len(rep_limpio['avisos']), 3)
        self.assertEqual(rep_limpio['cantidad_comandas'], 2)
        self.assertEqual(rep_limpio['total_vendido'], Decimal('75.00'))

        # RF-6 con toggle encendido filtra exactamente por los desactivados
        rep_desact = generar_reporte_ventas(
            fecha_inicio=ayer,
            fecha_fin=hoy,
            mesa_id=mesa_baja.pk,
            mozo_id=mozo_baja.pk,
            producto_id=prod_baja.pk,
            incluir_desactivados=True,
        )
        self.assertFalse(rep_desact['limpio_desactivados'])
        self.assertEqual(rep_desact['avisos'], [])
        self.assertEqual(rep_desact['cantidad_comandas'], 1)
        self.assertEqual(rep_desact['total_vendido'], Decimal('25.00'))
        self.assertEqual(rep_desact['producto_filtrado'], 'Postre Baja')

        # Extremos únicos de fecha
        rep_desde_ayer = generar_reporte_ventas(fecha_inicio=ayer, fecha_fin=None)
        self.assertEqual(rep_desde_ayer['cantidad_comandas'], 2)
        rep_hasta_ayer = generar_reporte_ventas(fecha_inicio=None, fecha_fin=ayer)
        self.assertEqual(rep_hasta_ayer['cantidad_comandas'], 1)

        # Ordenamiento por todas las columnas válidas y columna inválida segura
        for col in ('producto', 'unidades', 'monto'):
            for dir_ord in ('asc', 'desc'):
                rep_ord = generar_reporte_ventas(
                    fecha_inicio=ayer,
                    fecha_fin=hoy,
                    ordenar=col,
                    direccion=dir_ord,
                )
                self.assertEqual((rep_ord['orden_actual'], rep_ord['direccion_actual']), (col, dir_ord))

        rep_asc_nombre = generar_reporte_ventas(
            fecha_inicio=ayer,
            fecha_fin=hoy,
            ordenar='producto',
            direccion='asc',
        )
        self.assertEqual(
            [p['producto__nombre'] for p in rep_asc_nombre['platos_vendidos']],
            ['Limonada', 'Postre Baja'],
        )
        rep_asc_monto = generar_reporte_ventas(
            fecha_inicio=ayer,
            fecha_fin=hoy,
            ordenar='monto',
            direccion='asc',
        )
        self.assertEqual(
            [p['producto__nombre'] for p in rep_asc_monto['platos_vendidos']],
            ['Postre Baja', 'Limonada'],
        )
        rep_inv_col = generar_reporte_ventas(
            fecha_inicio=ayer,
            fecha_fin=hoy,
            ordenar='password',
        )
        self.assertEqual(rep_inv_col['orden_actual'], '')

        # Validaciones de error
        with self.assertRaises(ErrorReglaNegocio):
            generar_reporte_ventas(metodo_pago='BITCOIN')
        with self.assertRaises(ErrorReglaNegocio):
            generar_reporte_ventas(fecha_inicio='2026-02-30')
        with self.assertRaises(ErrorReglaNegocio):
            generar_reporte_ventas(mesa_id='abc')


class ExportacionServiciosTests(TestCase):
    """Pruebas unitarias para exportación CSV/Excel/PDF, sanitización y bloqueos (RF-8)."""

    def setUp(self):
        self.admin = crear_usuario(
            nombre_usuario='admin_exp',
            contrasena='password123',
            rol=RolUsuario.ADMINISTRACION,
        )
        self.caja = crear_usuario(
            nombre_usuario='caja_exp',
            contrasena='password123',
            rol=RolUsuario.CAJA,
        )
        self.mozo = crear_usuario(
            nombre_usuario='mozo_exp',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.cocina = crear_usuario(
            nombre_usuario='cocina_exp',
            contrasena='password123',
            rol=RolUsuario.COCINA,
        )

    def _cerrar_pedido(self, mesa, items, metodo_pago=MetodoPago.EFECTIVO):
        ped = abrir_pedido(mesa_id=mesa.pk, mozo=self.mozo, items=items)
        for det in ped.detalles.all():
            iniciar_preparacion_plato(detalle_id=det.pk)
            completar_plato(detalle_id=det.pk)
        marcar_entregado(pedido_id=ped.pk)
        return cobrar_y_cerrar(pedido_id=ped.pk, cajero=self.caja, metodo_pago=metodo_pago)

    def test_sanitizacion_formatos_y_exportacion_consulta_pedidos(self):
        self.assertEqual(sanitizar_celda('=1+1'), "'=1+1")
        self.assertEqual(sanitizar_celda('+CMD'), "'+CMD")
        self.assertEqual(sanitizar_celda('-SUM'), "'-SUM")
        self.assertEqual(sanitizar_celda('@admin'), "'@admin")
        self.assertEqual(sanitizar_celda('\tfoo'), "'\tfoo")
        self.assertEqual(sanitizar_celda('Pizza Jamón'), 'Pizza Jamón')

        mesa_peligrosa = crear_mesa(identificador='=Mesa+1', capacidad=4)
        mesa_normal = crear_mesa(identificador='Mesa Cañón', capacidad=4)
        pizza = crear_producto(nombre='Pizza Jamón', precio=Decimal('32.50'))

        # 11 pedidos cerrados + 1 pendiente = 12 pedidos en total (> 10 de paginación)
        self._cerrar_pedido(mesa_peligrosa, [{'producto_id': pizza.pk, 'cantidad': 1}])
        for _ in range(10):
            self._cerrar_pedido(mesa_normal, [{'producto_id': pizza.pk, 'cantidad': 1}])
        abrir_pedido(mesa_id=mesa_peligrosa.pk, mozo=self.mozo, items=[{'producto_id': pizza.pk, 'cantidad': 1}])

        # CSV utf-8-sig con los 12 pedidos y fórmula neutralizada
        csv_bytes, ct_csv, nom_csv = exportar_consulta_pedidos_archivo(
            usuario=self.admin,
            formato='csv',
        )
        self.assertIn('text/csv', ct_csv)
        self.assertTrue(nom_csv.endswith('.csv'))
        self.assertTrue(csv_bytes.startswith(b'\xef\xbb\xbf'))
        filas_csv = list(csv.reader(io.StringIO(csv_bytes.decode('utf-8-sig'))))
        self.assertEqual(len(filas_csv), 13)  # cabecera + 12 pedidos
        self.assertEqual(filas_csv[0][0], 'N.° de pedido')
        self.assertTrue(any("'=Mesa+1" in fila for fila in filas_csv[1:]))
        self.assertTrue(any('Mesa Cañón' in fila for fila in filas_csv[1:]))

        # Excel legible con openpyxl con los 12 pedidos y fórmula neutralizada
        xlsx_bytes, ct_xlsx, nom_xlsx = exportar_consulta_pedidos_archivo(
            usuario=self.admin,
            formato='excel',
        )
        self.assertIn('spreadsheetml', ct_xlsx)
        self.assertTrue(nom_xlsx.endswith('.xlsx'))
        wb = load_workbook(io.BytesIO(xlsx_bytes))
        ws = wb.active
        self.assertEqual(ws.max_row, 13)
        valores_xlsx = [fila for fila in ws.iter_rows(values_only=True)]
        self.assertTrue(any("'=Mesa+1" in fila for fila in valores_xlsx[1:]))

        # PDF válido con fpdf2
        pdf_bytes, ct_pdf, nom_pdf = exportar_consulta_pedidos_archivo(
            usuario=self.admin,
            formato='pdf',
        )
        self.assertEqual(ct_pdf, 'application/pdf')
        self.assertTrue(nom_pdf.endswith('.pdf'))
        self.assertTrue(pdf_bytes.startswith(b'%PDF-'))

        # Caja solo exporta los 11 cerrados/entregados (excluye el pendiente)
        csv_caja, _, _ = exportar_consulta_pedidos_archivo(usuario=self.caja, formato='csv')
        filas_caja = list(csv.reader(io.StringIO(csv_caja.decode('utf-8-sig'))))
        self.assertEqual(len(filas_caja), 12)  # cabecera + 11 cerrados

        # Mozo/Cocina bloqueados, 0 resultados bloqueado y formato inválido bloqueado
        for rol_prohibido in (self.mozo, self.cocina):
            with self.assertRaises(ErrorReglaNegocio):
                exportar_consulta_pedidos_archivo(usuario=rol_prohibido, formato='csv')

        with self.assertRaises(ErrorReglaNegocio):
            exportar_consulta_pedidos_archivo(usuario=self.admin, formato='csv', numero_pedido=999999)
        with self.assertRaises(ErrorReglaNegocio):
            exportar_consulta_pedidos_archivo(usuario=self.admin, formato='xml')

    def test_exportacion_reporte_ventas_resumen_completo_y_bloqueos(self):
        mesa = crear_mesa(identificador='Mesa Exp Rep', capacidad=4)
        productos = [
            crear_producto(nombre=f'Plato Cañón {i:02d}', precio=Decimal('20.00'))
            for i in range(1, 12)
        ]
        prod_formula = crear_producto(nombre='=Combo+1', precio=Decimal('15.00'))
        self._cerrar_pedido(
            mesa,
            [{'producto_id': p.pk, 'cantidad': 1} for p in productos]
            + [{'producto_id': prod_formula.pk, 'cantidad': 2}],
            metodo_pago=MetodoPago.TARJETA,
        )

        # CSV incluye resumen + 12 platos (> 10 paginación) y neutralización
        csv_bytes, _, _ = exportar_reporte_ventas_archivo(
            usuario=self.admin,
            formato='csv',
            metodo_pago=MetodoPago.TARJETA,
            producto_id=prod_formula.pk,
        )
        texto_csv = csv_bytes.decode('utf-8-sig')
        self.assertIn('Período consultado', texto_csv)
        self.assertIn('Total vendido', texto_csv)
        self.assertIn('S/ 30.00', texto_csv)
        self.assertIn("'=Combo+1", texto_csv)

        # Excel completo (12 productos sin paginación)
        xlsx_bytes, _, _ = exportar_reporte_ventas_archivo(
            usuario=self.admin,
            formato='excel',
        )
        wb = load_workbook(io.BytesIO(xlsx_bytes))
        ws = wb.active
        valores = [fila for fila in ws.iter_rows(values_only=True)]
        planos = [str(c) for fila in valores for c in fila if c is not None]
        self.assertIn('Período consultado', planos)
        self.assertIn("'=Combo+1", planos)
        self.assertIn('Plato Cañón 11', planos)

        # PDF válido
        pdf_bytes, _, _ = exportar_reporte_ventas_archivo(
            usuario=self.admin,
            formato='pdf',
        )
        self.assertTrue(pdf_bytes.startswith(b'%PDF-'))

        # Bloqueos por rol y 0 resultados
        with self.assertRaises(ErrorReglaNegocio):
            exportar_reporte_ventas_archivo(usuario=self.caja, formato='csv')
        with self.assertRaises(ErrorReglaNegocio):
            exportar_reporte_ventas_archivo(
                usuario=self.admin,
                formato='excel',
                fecha_inicio=timezone.localdate() + timedelta(days=5),
                fecha_fin=timezone.localdate() + timedelta(days=5),
            )





