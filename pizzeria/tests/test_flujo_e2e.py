from decimal import Decimal

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse

from cuentas.models import RolUsuario
from cuentas.servicios import crear_usuario
from pizzeria.models import (
    EstadoDetalle,
    EstadoMesa,
    EstadoPedido,
    Mesa,
    MetodoPago,
    Pedido,
    Producto,
)


class FlujoIntegralE2ETests(TestCase):
    """Pruebas integrales E2E autenticadas entre los 4 roles y reglas transversales."""

    def setUp(self):
        self.admin = crear_usuario(
            nombre_usuario='admin_e2e',
            contrasena='password123',
            rol=RolUsuario.ADMINISTRACION,
        )

    def test_recorrido_completo_cuatro_roles_y_reporte(self):
        # 1. Administración crea personal, mesa y productos de la carta vía HTTP
        self.client.force_login(self.admin)

        for nombre, rol in (
            ('mozo_e2e', RolUsuario.MOZO),
            ('cocina_e2e', RolUsuario.COCINA),
            ('caja_e2e', RolUsuario.CAJA),
        ):
            resp = self.client.post(
                reverse('cuentas:crear_usuario'),
                data={
                    'nombre_usuario': nombre,
                    'contrasena': 'password123',
                    'confirmar_contrasena': 'password123',
                    'rol': rol,
                    'activo': 'on',
                },
            )
            self.assertRedirects(resp, reverse('cuentas:lista_usuarios'))

        resp_mesa = self.client.post(
            reverse('pizzeria:crear_mesa'),
            data={'identificador': 'Mesa E1', 'capacidad': 4},
        )
        self.assertRedirects(resp_mesa, reverse('pizzeria:lista_mesas'))
        mesa = Mesa.objects.get(identificador='Mesa E1')

        resp_p1 = self.client.post(
            reverse('pizzeria:crear_producto'),
            data={'nombre': 'Pizza Suprema', 'precio': '40.00', 'activo': 'on'},
        )
        self.assertRedirects(resp_p1, reverse('pizzeria:lista_carta'))
        resp_p2 = self.client.post(
            reverse('pizzeria:crear_producto'),
            data={'nombre': 'Chicha Morada', 'precio': '10.00', 'activo': 'on'},
        )
        self.assertRedirects(resp_p2, reverse('pizzeria:lista_carta'))
        pizza = Producto.objects.get(nombre='Pizza Suprema')
        chicha = Producto.objects.get(nombre='Chicha Morada')
        self.client.post(reverse('cuentas:cerrar_sesion'))

        # 2. Mozo inicia sesión, abre pedido y ajusta cantidad de un plato No preparado
        resp_login_mozo = self.client.post(
            reverse('cuentas:iniciar_sesion'),
            data={'nombre_usuario': 'mozo_e2e', 'contrasena': 'password123'},
        )
        self.assertRedirects(resp_login_mozo, reverse('pizzeria:tablero_mozo'))

        resp_abrir = self.client.post(
            reverse('pizzeria:abrir_pedido', args=[mesa.pk]),
            data={f'cantidad_{pizza.pk}': '1', f'cantidad_{chicha.pk}': '2'},
        )
        pedido = Pedido.objects.get(mesa=mesa)
        self.assertRedirects(resp_abrir, reverse('pizzeria:detalle_pedido', args=[pedido.pk]))

        d_pizza = pedido.detalles.get(producto=pizza)
        d_chicha = pedido.detalles.get(producto=chicha)
        self.client.post(
            reverse('pizzeria:editar_cantidad_plato', args=[pedido.pk, d_chicha.pk]),
            data={'cantidad': '3'},
        )
        self.client.post(reverse('cuentas:cerrar_sesion'))

        # 3. Cocina inicia y completa primero la pizza
        self.client.post(
            reverse('cuentas:iniciar_sesion'),
            data={'nombre_usuario': 'cocina_e2e', 'contrasena': 'password123'},
        )
        self.client.post(
            reverse('pizzeria:avanzar_plato_cocina', args=[d_pizza.pk]),
            data={'estado_esperado': EstadoDetalle.NO_PREPARADO},
        )
        self.client.post(
            reverse('pizzeria:avanzar_plato_cocina', args=[d_pizza.pk]),
            data={'estado_esperado': EstadoDetalle.EN_PREPARACION},
        )
        self.client.post(reverse('cuentas:cerrar_sesion'))

        # 4. Mozo intenta editar pizza ya completada (bloqueado) y agrega una segunda pizza
        self.client.post(
            reverse('cuentas:iniciar_sesion'),
            data={'nombre_usuario': 'mozo_e2e', 'contrasena': 'password123'},
        )
        resp_bloqueo = self.client.post(
            reverse('pizzeria:editar_cantidad_plato', args=[pedido.pk, d_pizza.pk]),
            data={'cantidad': '5'},
            follow=True,
        )
        self.assertContains(resp_bloqueo, 'ya fue tomado por cocina')

        self.client.post(
            reverse('pizzeria:agregar_platos', args=[pedido.pk]),
            data={'producto': pizza.pk, 'cantidad': '1'},
        )
        d_pizza_2 = pedido.detalles.filter(producto=pizza).order_by('id').last()
        self.assertEqual(d_pizza_2.estado, EstadoDetalle.NO_PREPARADO)
        self.client.post(reverse('cuentas:cerrar_sesion'))

        # 5. Cocina completa chicha y la segunda pizza -> pedido pasa a COMPLETADO
        self.client.post(
            reverse('cuentas:iniciar_sesion'),
            data={'nombre_usuario': 'cocina_e2e', 'contrasena': 'password123'},
        )
        for detalle in (d_chicha, d_pizza_2):
            self.client.post(
                reverse('pizzeria:avanzar_plato_cocina', args=[detalle.pk]),
                data={'estado_esperado': EstadoDetalle.NO_PREPARADO},
            )
            self.client.post(
                reverse('pizzeria:avanzar_plato_cocina', args=[detalle.pk]),
                data={'estado_esperado': EstadoDetalle.EN_PREPARACION},
            )
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, EstadoPedido.COMPLETADO)
        self.client.post(reverse('cuentas:cerrar_sesion'))

        # 6. Mozo confirma entrega física en mesa
        self.client.post(
            reverse('cuentas:iniciar_sesion'),
            data={'nombre_usuario': 'mozo_e2e', 'contrasena': 'password123'},
        )
        self.client.post(reverse('pizzeria:marcar_entregado', args=[pedido.pk]))
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, EstadoPedido.ENTREGADO)
        self.client.post(reverse('cuentas:cerrar_sesion'))

        # 7. Caja cobra y cierra la cuenta -> mesa queda LIBRE
        resp_login_caja = self.client.post(
            reverse('cuentas:iniciar_sesion'),
            data={'nombre_usuario': 'caja_e2e', 'contrasena': 'password123'},
        )
        self.assertRedirects(resp_login_caja, reverse('pizzeria:tablero_caja'))
        resp_cobro = self.client.post(
            reverse('pizzeria:cobrar_pedido', args=[pedido.pk]),
            data={'metodo_pago': MetodoPago.YAPE_PLIN},
            follow=True,
        )
        self.assertContains(resp_cobro, 'S/ 110.00')
        pedido.refresh_from_db()
        mesa.refresh_from_db()
        self.assertEqual(pedido.estado, EstadoPedido.CERRADO)
        self.assertEqual(pedido.total_cobrado, Decimal('110.00'))
        self.assertEqual(mesa.estado_operativo, EstadoMesa.LIBRE)
        self.client.post(reverse('cuentas:cerrar_sesion'))

        # 8. Administración valida los totales y ranking del reporte
        self.client.force_login(self.admin)
        resp_rep = self.client.get(reverse('pizzeria:reportes_ventas'))
        self.assertEqual(resp_rep.status_code, 200)
        self.assertContains(resp_rep, 'S/ 110,00')
        self.assertContains(resp_rep, 'Chicha Morada')
        self.assertContains(resp_rep, 'Pizza Suprema')

    def test_cambio_precio_carta_respeta_pedidos_previos_y_revocacion_inmediata(self):
        self.client.force_login(self.admin)
        self.client.post(
            reverse('cuentas:crear_usuario'),
            data={
                'nombre_usuario': 'mozo_vivo',
                'contrasena': 'password123',
                'confirmar_contrasena': 'password123',
                'rol': RolUsuario.MOZO,
                'activo': 'on',
            },
        )
        self.client.post(
            reverse('cuentas:crear_usuario'),
            data={
                'nombre_usuario': 'cocina_vivo',
                'contrasena': 'password123',
                'confirmar_contrasena': 'password123',
                'rol': RolUsuario.COCINA,
                'activo': 'on',
            },
        )
        self.client.post(
            reverse('cuentas:crear_usuario'),
            data={
                'nombre_usuario': 'caja_vivo',
                'contrasena': 'password123',
                'confirmar_contrasena': 'password123',
                'rol': RolUsuario.CAJA,
                'activo': 'on',
            },
        )
        self.client.post(
            reverse('pizzeria:crear_mesa'),
            data={'identificador': 'Mesa 1', 'capacidad': 4},
        )
        self.client.post(
            reverse('pizzeria:crear_mesa'),
            data={'identificador': 'Mesa 2', 'capacidad': 4},
        )
        self.client.post(
            reverse('pizzeria:crear_producto'),
            data={'nombre': 'Pizza Clásica', 'precio': '35.00', 'activo': 'on'},
        )
        mesa_1 = Mesa.objects.get(identificador='Mesa 1')
        mesa_2 = Mesa.objects.get(identificador='Mesa 2')
        pizza = Producto.objects.get(nombre='Pizza Clásica')
        mozo_user = User.objects.get(username='mozo_vivo')

        cliente_mozo = Client()
        cliente_cocina = Client()
        cliente_caja = Client()
        cliente_mozo.post(
            reverse('cuentas:iniciar_sesion'),
            data={'nombre_usuario': 'mozo_vivo', 'contrasena': 'password123'},
        )
        cliente_cocina.post(
            reverse('cuentas:iniciar_sesion'),
            data={'nombre_usuario': 'cocina_vivo', 'contrasena': 'password123'},
        )
        cliente_caja.post(
            reverse('cuentas:iniciar_sesion'),
            data={'nombre_usuario': 'caja_vivo', 'contrasena': 'password123'},
        )

        # Pedido 1 cerrado a 35.00
        cliente_mozo.post(
            reverse('pizzeria:abrir_pedido', args=[mesa_1.pk]),
            data={f'cantidad_{pizza.pk}': '1'},
        )
        pedido_1 = Pedido.objects.get(mesa=mesa_1)
        d1 = pedido_1.detalles.first()
        cliente_cocina.post(
            reverse('pizzeria:avanzar_plato_cocina', args=[d1.pk]),
            data={'estado_esperado': EstadoDetalle.NO_PREPARADO},
        )
        cliente_cocina.post(
            reverse('pizzeria:avanzar_plato_cocina', args=[d1.pk]),
            data={'estado_esperado': EstadoDetalle.EN_PREPARACION},
        )
        cliente_mozo.post(reverse('pizzeria:marcar_entregado', args=[pedido_1.pk]))
        cliente_caja.post(
            reverse('pizzeria:cobrar_pedido', args=[pedido_1.pk]),
            data={'metodo_pago': MetodoPago.EFECTIVO},
        )

        # Pedido 2 abierto a 35.00
        cliente_mozo.post(
            reverse('pizzeria:abrir_pedido', args=[mesa_2.pk]),
            data={f'cantidad_{pizza.pk}': '1'},
        )
        pedido_2 = Pedido.objects.get(mesa=mesa_2)

        # Administración sube el precio a 45.00
        self.client.post(
            reverse('pizzeria:editar_producto', args=[pizza.pk]),
            data={'nombre': 'Pizza Clásica', 'precio': '45.00', 'activo': 'on'},
        )

        pedido_1.refresh_from_db()
        pedido_2.refresh_from_db()
        self.assertEqual(pedido_1.total_cobrado, Decimal('35.00'))
        self.assertEqual(pedido_2.total_actual, Decimal('35.00'))

        # Nuevo pedido 3 en Mesa 1 toma el nuevo precio 45.00
        cliente_mozo.post(
            reverse('pizzeria:abrir_pedido', args=[mesa_1.pk]),
            data={f'cantidad_{pizza.pk}': '1'},
        )
        pedido_3 = Pedido.objects.filter(mesa=mesa_1).order_by('id').last()
        self.assertEqual(pedido_3.total_actual, Decimal('45.00'))

        # Administración desactiva a mozo_vivo -> su sesión se revoca de inmediato
        self.client.post(reverse('cuentas:cambiar_estado_usuario', args=[mozo_user.pk]))
        resp_revocado = cliente_mozo.get(reverse('pizzeria:tablero_mozo'), follow=True)
        self.assertRedirects(resp_revocado, reverse('cuentas:iniciar_sesion'))
        self.assertContains(resp_revocado, 'Tu cuenta fue desactivada')
