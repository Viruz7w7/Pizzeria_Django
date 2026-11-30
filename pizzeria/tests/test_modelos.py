from decimal import Decimal

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase

from pizzeria.models import (
    DetallePedido,
    EstadoDetalle,
    EstadoMesa,
    EstadoPedido,
    Mesa,
    Pedido,
    Producto,
)


class ModelosPizzeriaTests(TestCase):
    """Pruebas unitarias de esquema, constraints, protección histórica y cálculos Decimal."""

    def setUp(self):
        self.mozo = User.objects.create_user(username='mozo_test', password='password123')

    def test_mesa_creacion_y_unicidad_normalizada(self):
        mesa = Mesa.objects.create(identificador='  Mesa   1 ', capacidad=4)
        self.assertEqual(mesa.identificador, 'Mesa 1')
        self.assertEqual(mesa.identificador_normalizado, 'mesa 1')
        self.assertEqual(mesa.estado_operativo, EstadoMesa.LIBRE)
        self.assertTrue(mesa.activa)

        with self.assertRaises(IntegrityError):
            Mesa.objects.create(identificador='mesa 1', capacidad=2)

    def test_producto_creacion_y_unicidad_normalizada(self):
        producto = Producto.objects.create(
            nombre='  Pizza   Americana ',
            precio=Decimal('34.90'),
        )
        self.assertEqual(producto.nombre, 'Pizza Americana')
        self.assertEqual(producto.nombre_normalizado, 'pizza americana')
        self.assertTrue(producto.activo)

        with self.assertRaises(IntegrityError):
            Producto.objects.create(nombre='pizza americana', precio=Decimal('35.00'))

    def test_validadores_de_capacidad_precio_y_cantidad(self):
        mesa_invalida = Mesa(identificador='Mesa X', capacidad=0)
        with self.assertRaises(ValidationError):
            mesa_invalida.full_clean()

        producto_invalido = Producto(nombre='Gaseosa', precio=Decimal('0.00'))
        with self.assertRaises(ValidationError):
            producto_invalido.full_clean()

        mesa = Mesa.objects.create(identificador='Mesa 2', capacidad=2)
        producto = Producto.objects.create(nombre='Pizza Pepperoni', precio=Decimal('39.50'))
        pedido = Pedido.objects.create(mesa=mesa, mozo=self.mozo)
        detalle_invalido = DetallePedido(
            pedido=pedido,
            producto=producto,
            nombre_producto=producto.nombre,
            precio_unitario=producto.precio,
            cantidad=0,
        )
        with self.assertRaises(ValidationError):
            detalle_invalido.full_clean()

    def test_restriccion_unico_pedido_abierto_por_mesa(self):
        mesa = Mesa.objects.create(identificador='Mesa 3', capacidad=4)
        Pedido.objects.create(mesa=mesa, mozo=self.mozo, estado=EstadoPedido.PENDIENTE)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Pedido.objects.create(
                    mesa=mesa,
                    mozo=self.mozo,
                    estado=EstadoPedido.EN_PREPARACION,
                )

        # Cuando el pedido previo pasa a CERRADO o ANULADO, la mesa admite un nuevo pedido
        pedido_previo = Pedido.objects.get(mesa=mesa)
        pedido_previo.estado = EstadoPedido.CERRADO
        pedido_previo.save(update_fields=['estado'])

        nuevo_pedido = Pedido.objects.create(
            mesa=mesa,
            mozo=self.mozo,
            estado=EstadoPedido.PENDIENTE,
        )
        self.assertTrue(nuevo_pedido.esta_abierto)

    def test_protect_impide_borrar_mesa_o_producto_con_pedidos(self):
        mesa = Mesa.objects.create(identificador='Mesa 4', capacidad=4)
        producto = Producto.objects.create(nombre='Pizza Margarita', precio=Decimal('29.90'))
        pedido = Pedido.objects.create(mesa=mesa, mozo=self.mozo)
        DetallePedido.objects.create(
            pedido=pedido,
            producto=producto,
            nombre_producto=producto.nombre,
            precio_unitario=producto.precio,
            cantidad=2,
        )

        with self.assertRaises(ProtectedError):
            mesa.delete()

        with self.assertRaises(ProtectedError):
            producto.delete()

    def test_calculo_decimal_exacto_en_subtotal_y_total_actual(self):
        mesa = Mesa.objects.create(identificador='Mesa 5', capacidad=6)
        pizza = Producto.objects.create(nombre='Pizza Hawaiana', precio=Decimal('34.90'))
        bebida = Producto.objects.create(nombre='Chicha Morada', precio=Decimal('12.55'))
        pedido = Pedido.objects.create(mesa=mesa, mozo=self.mozo)

        d1 = DetallePedido.objects.create(
            pedido=pedido,
            producto=pizza,
            nombre_producto=pizza.nombre,
            precio_unitario=pizza.precio,
            cantidad=3,
            estado=EstadoDetalle.NO_PREPARADO,
        )
        d2 = DetallePedido.objects.create(
            pedido=pedido,
            producto=bebida,
            nombre_producto=bebida.nombre,
            precio_unitario=bebida.precio,
            cantidad=2,
        )

        self.assertEqual(d1.subtotal, Decimal('104.70'))
        self.assertEqual(d2.subtotal, Decimal('25.10'))
        self.assertEqual(pedido.total_actual, Decimal('129.80'))
