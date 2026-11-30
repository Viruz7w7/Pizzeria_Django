from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from cuentas.models import RolUsuario
from cuentas.servicios import crear_usuario
from pizzeria.forms import FormularioMesa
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
    abrir_pedido,
    cobrar_y_cerrar,
    completar_plato,
    crear_mesa,
    crear_producto,
    iniciar_preparacion_plato,
    marcar_entregado,
    retirar_o_eliminar_producto,
)


class VistasMesasTests(TestCase):
    """Pruebas HTTP de autorización y CRUD de mesas para Administración (RF-3)."""

    def setUp(self):
        self.admin = crear_usuario(
            nombre_usuario='admin_mesas',
            contrasena='password123',
            rol=RolUsuario.ADMINISTRACION,
        )
        self.mozo = crear_usuario(
            nombre_usuario='mozo_mesas',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.cocina = crear_usuario(
            nombre_usuario='cocina_mesas',
            contrasena='password123',
            rol=RolUsuario.COCINA,
        )
        self.caja = crear_usuario(
            nombre_usuario='caja_mesas',
            contrasena='password123',
            rol=RolUsuario.CAJA,
        )

    def test_formulario_mesa_no_expone_estado_operativo(self):
        formulario = FormularioMesa()
        self.assertNotIn('estado_operativo', formulario.fields)

    def test_acceso_restringido_a_solo_administracion(self):
        respuesta_anon = self.client.get(reverse('pizzeria:lista_mesas'))
        self.assertEqual(respuesta_anon.status_code, 302)

        for usuario in (self.mozo, self.cocina, self.caja):
            self.client.force_login(usuario)
            self.assertEqual(self.client.get(reverse('pizzeria:lista_mesas')).status_code, 403)
            self.assertEqual(self.client.get(reverse('pizzeria:crear_mesa')).status_code, 403)

    def test_crud_completo_y_validaciones_de_mesas_en_vistas(self):
        self.client.force_login(self.admin)

        # Crear mesa válida
        resp_crear = self.client.post(
            reverse('pizzeria:crear_mesa'),
            data={'identificador': 'Mesa 1', 'capacidad': 4},
        )
        self.assertRedirects(resp_crear, reverse('pizzeria:lista_mesas'))
        mesa = Mesa.objects.get(identificador='Mesa 1')

        # Rechazar duplicado insensible a mayúsculas
        resp_dup = self.client.post(
            reverse('pizzeria:crear_mesa'),
            data={'identificador': 'mesa 1', 'capacidad': 2},
        )
        self.assertEqual(resp_dup.status_code, 200)
        self.assertContains(resp_dup, 'Ya existe una mesa registrada')

        # Rechazar capacidad inválida (0 y no entera)
        resp_cap_cero = self.client.post(
            reverse('pizzeria:crear_mesa'),
            data={'identificador': 'Mesa 2', 'capacidad': 0},
        )
        self.assertEqual(resp_cap_cero.status_code, 200)
        self.assertContains(resp_cap_cero, 'mayor o igual a 1')

        resp_cap_decimal = self.client.post(
            reverse('pizzeria:crear_mesa'),
            data={'identificador': 'Mesa 2', 'capacidad': '2.5'},
        )
        self.assertEqual(resp_cap_decimal.status_code, 200)
        self.assertContains(resp_cap_decimal, 'número entero válido')

        # Editar mesa libre
        resp_editar = self.client.post(
            reverse('pizzeria:editar_mesa', args=[mesa.pk]),
            data={'identificador': 'Mesa VIP', 'capacidad': 6},
        )
        self.assertRedirects(resp_editar, reverse('pizzeria:lista_mesas'))
        mesa.refresh_from_db()
        self.assertEqual(mesa.identificador, 'Mesa VIP')
        self.assertEqual(mesa.capacidad, 6)

        # Bloquear edición y retiro si la mesa está ocupada
        pedido = Pedido.objects.create(
            mesa=mesa,
            mozo=self.mozo,
            estado=EstadoPedido.PENDIENTE,
        )
        mesa.estado_operativo = EstadoMesa.OCUPADA
        mesa.save(update_fields=['estado_operativo'])

        resp_edit_ocupada = self.client.get(
            reverse('pizzeria:editar_mesa', args=[mesa.pk]),
            follow=True,
        )
        self.assertRedirects(resp_edit_ocupada, reverse('pizzeria:lista_mesas'))
        self.assertContains(resp_edit_ocupada, 'ocupada con un pedido abierto')

        resp_retirar_ocupada = self.client.post(
            reverse('pizzeria:retirar_mesa', args=[mesa.pk]),
            follow=True,
        )
        self.assertContains(resp_retirar_ocupada, 'tiene un pedido abierto')

        # Al cerrar el pedido, retirar desactiva conservando historial
        pedido.estado = EstadoPedido.CERRADO
        pedido.save(update_fields=['estado'])
        mesa.estado_operativo = EstadoMesa.LIBRE
        mesa.save(update_fields=['estado_operativo'])

        resp_desactivar = self.client.post(
            reverse('pizzeria:retirar_mesa', args=[mesa.pk]),
            follow=True,
        )
        self.assertContains(resp_desactivar, 'fue desactivada para conservar el historial')
        mesa.refresh_from_db()
        self.assertFalse(mesa.activa)

        # Mesa sin pedidos se elimina físicamente
        mesa_nueva = crear_mesa(identificador='Mesa Patio', capacidad=2)
        resp_eliminar = self.client.post(
            reverse('pizzeria:retirar_mesa', args=[mesa_nueva.pk]),
            follow=True,
        )
        self.assertContains(resp_eliminar, 'eliminada definitivamente')
        self.assertFalse(Mesa.objects.filter(pk=mesa_nueva.pk).exists())


class VistasCartaTests(TestCase):
    """Pruebas HTTP de autorización y CRUD de carta de productos (RF-4)."""

    def setUp(self):
        self.admin = crear_usuario(
            nombre_usuario='admin_carta',
            contrasena='password123',
            rol=RolUsuario.ADMINISTRACION,
        )
        self.mozo = crear_usuario(
            nombre_usuario='mozo_carta_vista',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.cocina = crear_usuario(
            nombre_usuario='cocina_carta',
            contrasena='password123',
            rol=RolUsuario.COCINA,
        )
        self.caja = crear_usuario(
            nombre_usuario='caja_carta',
            contrasena='password123',
            rol=RolUsuario.CAJA,
        )

    def test_acceso_carta_restringido_a_solo_administracion(self):
        self.assertEqual(self.client.get(reverse('pizzeria:lista_carta')).status_code, 302)
        for usuario in (self.mozo, self.cocina, self.caja):
            self.client.force_login(usuario)
            self.assertEqual(self.client.get(reverse('pizzeria:lista_carta')).status_code, 403)
            self.assertEqual(self.client.get(reverse('pizzeria:crear_producto')).status_code, 403)

    def test_crud_completo_y_validaciones_de_carta_en_vistas(self):
        self.client.force_login(self.admin)

        # Crear producto válido
        resp_crear = self.client.post(
            reverse('pizzeria:crear_producto'),
            data={'nombre': 'Pizza Napolitana', 'precio': '36.50', 'activo': 'on'},
        )
        self.assertRedirects(resp_crear, reverse('pizzeria:lista_carta'))
        producto = Producto.objects.get(nombre='Pizza Napolitana')

        # Rechazar duplicado insensible a mayúsculas
        resp_dup = self.client.post(
            reverse('pizzeria:crear_producto'),
            data={'nombre': 'pizza napolitana', 'precio': '30.00', 'activo': 'on'},
        )
        self.assertEqual(resp_dup.status_code, 200)
        self.assertContains(resp_dup, 'Ya existe un producto registrado')

        # Rechazar precio <= 0 o con más de 2 decimales
        resp_precio_cero = self.client.post(
            reverse('pizzeria:crear_producto'),
            data={'nombre': 'Gaseosa', 'precio': '0.00', 'activo': 'on'},
        )
        self.assertEqual(resp_precio_cero.status_code, 200)
        self.assertContains(resp_precio_cero, 'mayor que cero')

        resp_precio_dec = self.client.post(
            reverse('pizzeria:crear_producto'),
            data={'nombre': 'Gaseosa', 'precio': '12.345', 'activo': 'on'},
        )
        self.assertEqual(resp_precio_dec.status_code, 200)
        self.assertContains(resp_precio_dec, 'hasta 2 decimales')

        # Asociar a pedido abierto y editar precio en carta
        mesa = crear_mesa(identificador='Mesa Carta', capacidad=4)
        pedido = Pedido.objects.create(mesa=mesa, mozo=self.mozo, estado=EstadoPedido.PENDIENTE)
        detalle = DetallePedido.objects.create(
            pedido=pedido,
            producto=producto,
            nombre_producto=producto.nombre,
            precio_unitario=producto.precio,
            cantidad=1,
        )

        resp_editar = self.client.post(
            reverse('pizzeria:editar_producto', args=[producto.pk]),
            data={'nombre': 'Pizza Napolitana Especial', 'precio': '42.00', 'activo': 'on'},
        )
        self.assertRedirects(resp_editar, reverse('pizzeria:lista_carta'))
        producto.refresh_from_db()
        detalle.refresh_from_db()
        self.assertEqual(producto.precio, Decimal('42.00'))
        self.assertEqual(detalle.precio_unitario, Decimal('36.50'))

        # Retirar producto usado lo desactiva conservando historial
        resp_desactivar = self.client.post(
            reverse('pizzeria:retirar_producto', args=[producto.pk]),
            follow=True,
        )
        self.assertContains(resp_desactivar, 'fue desactivado conservando el historial')
        producto.refresh_from_db()
        self.assertFalse(producto.activo)

        # Producto nunca pedido se elimina físicamente
        sin_uso = crear_producto(nombre='Agua Mineral', precio=Decimal('5.00'))
        resp_eliminar = self.client.post(
            reverse('pizzeria:retirar_producto', args=[sin_uso.pk]),
            follow=True,
        )
        self.assertContains(resp_eliminar, 'eliminado definitivamente')
        self.assertFalse(Producto.objects.filter(pk=sin_uso.pk).exists())


class VistasMozoYCocinaTests(TestCase):
    """Pruebas HTTP para flujos de Mozo y Cocina, permisos, errores y español (RF-5..RF-8)."""

    def setUp(self):
        self.admin = crear_usuario(
            nombre_usuario='admin_mc',
            contrasena='password123',
            rol=RolUsuario.ADMINISTRACION,
        )
        self.mozo = crear_usuario(
            nombre_usuario='mozo_mc',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.cocina = crear_usuario(
            nombre_usuario='cocina_mc',
            contrasena='password123',
            rol=RolUsuario.COCINA,
        )
        self.caja = crear_usuario(
            nombre_usuario='caja_mc',
            contrasena='password123',
            rol=RolUsuario.CAJA,
        )
        self.mesa = crear_mesa(identificador='Mesa M1', capacidad=4)
        self.pizza = crear_producto(nombre='Pizza Muzzarella', precio=Decimal('32.00'))
        self.bebida = crear_producto(nombre='Inca Kola', precio=Decimal('8.00'))
        self.inactivo = crear_producto(
            nombre='Pizza Desactivada',
            precio=Decimal('40.00'),
            activo=False,
        )

    def test_login_redirige_a_tablero_de_mozo_y_cocina_y_restringe_roles(self):
        resp_login_mozo = self.client.post(
            reverse('cuentas:iniciar_sesion'),
            data={'nombre_usuario': 'mozo_mc', 'contrasena': 'password123'},
        )
        self.assertRedirects(resp_login_mozo, reverse('pizzeria:tablero_mozo'))

        # Mozo no puede acceder a Cocina
        self.assertEqual(self.client.get(reverse('pizzeria:tablero_cocina')).status_code, 403)

        self.client.post(reverse('cuentas:cerrar_sesion'))
        resp_login_cocina = self.client.post(
            reverse('cuentas:iniciar_sesion'),
            data={'nombre_usuario': 'cocina_mc', 'contrasena': 'password123'},
        )
        self.assertRedirects(resp_login_cocina, reverse('pizzeria:tablero_cocina'))

        # Cocina no puede acceder a Mozo
        self.assertEqual(self.client.get(reverse('pizzeria:tablero_mozo')).status_code, 403)

        # Administración y Caja no acceden a tableros de Mozo ni Cocina
        for otro in (self.admin, self.caja):
            self.client.force_login(otro)
            self.assertEqual(self.client.get(reverse('pizzeria:tablero_mozo')).status_code, 403)
            self.assertEqual(self.client.get(reverse('pizzeria:tablero_cocina')).status_code, 403)

    def test_flujo_http_mozo_validaciones_edicion_anulacion_y_cocina_entrega(self):
        self.client.force_login(self.mozo)

        # Tablero muestra mesa activa libre
        resp_tablero = self.client.get(reverse('pizzeria:tablero_mozo'))
        self.assertEqual(resp_tablero.status_code, 200)
        self.assertContains(resp_tablero, 'Mesa M1')
        self.assertContains(resp_tablero, 'Abrir pedido')

        # Rechazar abrir pedido vacío (todas las cantidades en 0)
        resp_vacio = self.client.post(
            reverse('pizzeria:abrir_pedido', args=[self.mesa.pk]),
            data={f'cantidad_{self.pizza.pk}': '0', f'cantidad_{self.bebida.pk}': '0'},
        )
        self.assertEqual(resp_vacio.status_code, 200)
        self.assertContains(resp_vacio, 'al menos un producto')

        # Rechazar cantidad negativa o producto inactivo manipulado en POST
        resp_negativo = self.client.post(
            reverse('pizzeria:abrir_pedido', args=[self.mesa.pk]),
            data={f'cantidad_{self.pizza.pk}': '-1', f'cantidad_{self.bebida.pk}': '0'},
        )
        self.assertEqual(resp_negativo.status_code, 200)
        self.assertContains(resp_negativo, 'no puede ser negativa')

        resp_inactivo = self.client.post(
            reverse('pizzeria:abrir_pedido', args=[self.mesa.pk]),
            data={f'cantidad_{self.inactivo.pk}': '1', f'cantidad_{self.pizza.pk}': '1'},
        )
        self.assertEqual(resp_inactivo.status_code, 200)
        self.assertContains(resp_inactivo, 'ya no está disponible')

        # Abrir pedido válido
        resp_abrir = self.client.post(
            reverse('pizzeria:abrir_pedido', args=[self.mesa.pk]),
            data={f'cantidad_{self.pizza.pk}': '2', f'cantidad_{self.bebida.pk}': '0'},
        )
        pedido = Pedido.objects.get(mesa=self.mesa)
        self.assertRedirects(resp_abrir, reverse('pizzeria:detalle_pedido', args=[pedido.pk]))

        # Agregar bebida válida
        resp_agregar = self.client.post(
            reverse('pizzeria:agregar_platos', args=[pedido.pk]),
            data={'producto': self.bebida.pk, 'cantidad': '2'},
            follow=True,
        )
        self.assertContains(resp_agregar, 'Inca Kola')
        d_pizza, d_bebida = list(pedido.detalles.order_by('id'))

        # Editar cantidad en NO_PREPARADO y rechazar cantidad inválida
        resp_edit_bad = self.client.post(
            reverse('pizzeria:editar_cantidad_plato', args=[pedido.pk, d_pizza.pk]),
            data={'cantidad': '0'},
            follow=True,
        )
        self.assertContains(resp_edit_bad, 'mayor o igual a 1')

        resp_edit_ok = self.client.post(
            reverse('pizzeria:editar_cantidad_plato', args=[pedido.pk, d_pizza.pk]),
            data={'cantidad': '3'},
            follow=True,
        )
        self.assertContains(resp_edit_ok, 'Cantidad actualizada correctamente')

        # Cocina inicia preparación de d_pizza -> Mozo ya no puede editar ni anular pedido
        self.client.force_login(self.cocina)
        resp_cocina_1 = self.client.post(
            reverse('pizzeria:avanzar_plato_cocina', args=[d_pizza.pk]),
            data={'estado_esperado': EstadoDetalle.NO_PREPARADO},
            follow=True,
        )
        self.assertContains(resp_cocina_1, 'pasó a En preparación')

        # Simula doble clic concurrente en Cocina sobre d_pizza con estado_esperado obsoleto
        resp_cocina_dup = self.client.post(
            reverse('pizzeria:avanzar_plato_cocina', args=[d_pizza.pk]),
            data={'estado_esperado': EstadoDetalle.NO_PREPARADO},
            follow=True,
        )
        self.assertContains(resp_cocina_dup, 'ya se encuentra en preparación')

        # Mozo intenta editar d_pizza o anular pedido -> bloqueado con mensaje en español
        self.client.force_login(self.mozo)
        resp_mozo_bloqueado = self.client.post(
            reverse('pizzeria:editar_cantidad_plato', args=[pedido.pk, d_pizza.pk]),
            data={'cantidad': '5'},
            follow=True,
        )
        self.assertContains(resp_mozo_bloqueado, 'ya fue tomado por cocina')

        resp_anular_bloqueado = self.client.post(
            reverse('pizzeria:anular_pedido', args=[pedido.pk]),
            follow=True,
        )
        self.assertContains(resp_anular_bloqueado, 'ya entró en preparación')

        # Mozo intenta marcar entregado antes de completar -> bloqueado
        resp_entregar_antes = self.client.post(
            reverse('pizzeria:marcar_entregado', args=[pedido.pk]),
            follow=True,
        )
        self.assertContains(resp_entregar_antes, 'Solo se pueden marcar como entregados')

        # Cocina completa ambos platos
        self.client.force_login(self.cocina)
        self.client.post(
            reverse('pizzeria:avanzar_plato_cocina', args=[d_pizza.pk]),
            data={'estado_esperado': EstadoDetalle.EN_PREPARACION},
        )
        self.client.post(
            reverse('pizzeria:avanzar_plato_cocina', args=[d_bebida.pk]),
            data={'estado_esperado': EstadoDetalle.NO_PREPARADO},
        )
        self.client.post(
            reverse('pizzeria:avanzar_plato_cocina', args=[d_bebida.pk]),
            data={'estado_esperado': EstadoDetalle.EN_PREPARACION},
        )
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, EstadoPedido.COMPLETADO)

        # Mozo confirma entrega
        self.client.force_login(self.mozo)
        resp_entrega_ok = self.client.post(
            reverse('pizzeria:marcar_entregado', args=[pedido.pk]),
            follow=True,
        )
        self.assertContains(resp_entrega_ok, 'marcado como entregado')
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, EstadoPedido.ENTREGADO)

    def test_anular_pedido_por_vista_libera_mesa(self):
        mesa_2 = crear_mesa(identificador='Mesa M2', capacidad=2)
        self.client.force_login(self.mozo)
        self.client.post(
            reverse('pizzeria:abrir_pedido', args=[mesa_2.pk]),
            data={f'cantidad_{self.bebida.pk}': '1', f'cantidad_{self.pizza.pk}': '0'},
        )
        pedido = Pedido.objects.get(mesa=mesa_2)
        resp_anular = self.client.post(
            reverse('pizzeria:anular_pedido', args=[pedido.pk]),
            follow=True,
        )
        self.assertRedirects(resp_anular, reverse('pizzeria:tablero_mozo'))
        self.assertContains(resp_anular, 'anulado y mesa liberada')
        mesa_2.refresh_from_db()
        self.assertEqual(mesa_2.estado_operativo, EstadoMesa.LIBRE)


class VistasCajaTests(TestCase):
    """Pruebas HTTP de autorización, validaciones, cobro y concurrencia en Caja (RF-9)."""

    def setUp(self):
        self.admin = crear_usuario(
            nombre_usuario='admin_caja_v',
            contrasena='password123',
            rol=RolUsuario.ADMINISTRACION,
        )
        self.mozo = crear_usuario(
            nombre_usuario='mozo_caja_v',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.cocina = crear_usuario(
            nombre_usuario='cocina_caja_v',
            contrasena='password123',
            rol=RolUsuario.COCINA,
        )
        self.caja = crear_usuario(
            nombre_usuario='caja_v',
            contrasena='password123',
            rol=RolUsuario.CAJA,
        )
        self.mesa = crear_mesa(identificador='Mesa Caja V1', capacidad=4)
        self.pizza = crear_producto(nombre='Pizza Especial', precio=Decimal('45.00'))

    def test_acceso_caja_restringido_y_login_redirige_a_tablero_caja(self):
        self.assertEqual(self.client.get(reverse('pizzeria:tablero_caja')).status_code, 302)

        for otro in (self.admin, self.mozo, self.cocina):
            self.client.force_login(otro)
            self.assertEqual(self.client.get(reverse('pizzeria:tablero_caja')).status_code, 403)

        self.client.post(reverse('cuentas:cerrar_sesion'))
        resp_login = self.client.post(
            reverse('cuentas:iniciar_sesion'),
            data={'nombre_usuario': 'caja_v', 'contrasena': 'password123'},
        )
        self.assertRedirects(resp_login, reverse('pizzeria:tablero_caja'))

    def test_cobro_exitoso_validaciones_y_rechazo_doble_cobro(self):
        pedido = abrir_pedido(
            mesa_id=self.mesa.pk,
            mozo=self.mozo,
            items=[{'producto_id': self.pizza.pk, 'cantidad': 2}],
        )
        detalle = pedido.detalles.first()

        # Mientras sigue PENDIENTE, Caja no puede cobrarlo
        self.client.force_login(self.caja)
        resp_no_listo = self.client.get(
            reverse('pizzeria:cobrar_pedido', args=[pedido.pk]),
            follow=True,
        )
        self.assertRedirects(resp_no_listo, reverse('pizzeria:tablero_caja'))
        self.assertContains(resp_no_listo, 'Solo se pueden cobrar pedidos en estado Entregado')

        # Avanzar a ENTREGADO
        iniciar_preparacion_plato(detalle_id=detalle.pk)
        completar_plato(detalle_id=detalle.pk)
        marcar_entregado(pedido_id=pedido.pk)

        resp_tablero = self.client.get(reverse('pizzeria:tablero_caja'))
        self.assertContains(resp_tablero, 'Mesa Caja V1')
        self.assertContains(resp_tablero, 'S/ 90,00')

        # Rechazar cierre sin método de pago
        resp_sin_metodo = self.client.post(
            reverse('pizzeria:cobrar_pedido', args=[pedido.pk]),
            data={'metodo_pago': ''},
        )
        self.assertEqual(resp_sin_metodo.status_code, 200)
        self.assertContains(resp_sin_metodo, 'Debes seleccionar un método de pago')

        # Cobrar exitosamente
        resp_cobro_ok = self.client.post(
            reverse('pizzeria:cobrar_pedido', args=[pedido.pk]),
            data={'metodo_pago': MetodoPago.TARJETA},
            follow=True,
        )
        self.assertRedirects(resp_cobro_ok, reverse('pizzeria:tablero_caja'))
        self.assertContains(resp_cobro_ok, 'cobrada por S/ 90.00')
        self.assertContains(resp_cobro_ok, 'liberada')

        pedido.refresh_from_db()
        self.mesa.refresh_from_db()
        self.assertEqual(pedido.estado, EstadoPedido.CERRADO)
        self.assertEqual(pedido.total_cobrado, Decimal('90.00'))
        self.assertEqual(pedido.metodo_pago, MetodoPago.TARJETA)
        self.assertEqual(self.mesa.estado_operativo, EstadoMesa.LIBRE)

        # Rechazar doble cobro concurrente sobre pedido ya CERRADO
        resp_doble = self.client.post(
            reverse('pizzeria:cobrar_pedido', args=[pedido.pk]),
            data={'metodo_pago': MetodoPago.EFECTIVO},
            follow=True,
        )
        self.assertRedirects(resp_doble, reverse('pizzeria:tablero_caja'))
        self.assertContains(resp_doble, 'Solo se pueden cobrar pedidos en estado Entregado')


class VistasReportesTests(TestCase):
    """Pruebas HTTP de autorización y filtros para reportes de Administración (RF-10)."""

    def setUp(self):
        self.admin = crear_usuario(
            nombre_usuario='admin_rep_v',
            contrasena='password123',
            rol=RolUsuario.ADMINISTRACION,
        )
        self.mozo = crear_usuario(
            nombre_usuario='mozo_rep_v',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.cocina = crear_usuario(
            nombre_usuario='cocina_rep_v',
            contrasena='password123',
            rol=RolUsuario.COCINA,
        )
        self.caja = crear_usuario(
            nombre_usuario='caja_rep_v',
            contrasena='password123',
            rol=RolUsuario.CAJA,
        )

    def test_acceso_reportes_solo_para_administracion(self):
        self.assertEqual(self.client.get(reverse('pizzeria:reportes_ventas')).status_code, 302)
        for otro in (self.mozo, self.cocina, self.caja):
            self.client.force_login(otro)
            self.assertEqual(
                self.client.get(reverse('pizzeria:reportes_ventas')).status_code,
                403,
            )

    def test_consulta_reportes_hoy_rango_vacio_desactivado_y_rango_invertido(self):
        mesa = crear_mesa(identificador='Mesa Rep V1', capacidad=4)
        pizza = crear_producto(nombre='Pizza Funghi', precio=Decimal('36.00'))
        pedido = abrir_pedido(
            mesa_id=mesa.pk,
            mozo=self.mozo,
            items=[{'producto_id': pizza.pk, 'cantidad': 2}],
        )
        iniciar_preparacion_plato(detalle_id=pedido.detalles.first().pk)
        completar_plato(detalle_id=pedido.detalles.first().pk)
        marcar_entregado(pedido_id=pedido.pk)
        cobrar_y_cerrar(
            pedido_id=pedido.pk,
            cajero=self.caja,
            metodo_pago=MetodoPago.EFECTIVO,
        )
        retirar_o_eliminar_producto(producto_id=pizza.pk)

        self.client.force_login(self.admin)

        # Por defecto muestra ventas de hoy incluyendo el producto desactivado
        resp_hoy = self.client.get(reverse('pizzeria:reportes_ventas'))
        self.assertEqual(resp_hoy.status_code, 200)
        self.assertContains(resp_hoy, 'S/ 72,00')
        self.assertContains(resp_hoy, 'Pizza Funghi')
        self.assertContains(resp_hoy, 'Desactivado')

        # Rango sin ventas muestra 0 y mensaje informativo
        hoy = timezone.localdate()
        futuro = (hoy + timedelta(days=5)).strftime('%Y-%m-%d')
        resp_vacio = self.client.get(
            reverse('pizzeria:reportes_ventas'),
            data={'fecha_inicio': futuro, 'fecha_fin': futuro},
        )
        self.assertEqual(resp_vacio.status_code, 200)
        self.assertContains(resp_vacio, 'S/ 0,00')
        self.assertContains(resp_vacio, 'No existen comandas cerradas')

        # Rango invertido muestra error de validación en español
        ayer = (hoy - timedelta(days=1)).strftime('%Y-%m-%d')
        resp_inv = self.client.get(
            reverse('pizzeria:reportes_ventas'),
            data={'fecha_inicio': hoy.strftime('%Y-%m-%d'), 'fecha_fin': ayer},
        )
        self.assertEqual(resp_inv.status_code, 200)
        self.assertContains(
            resp_inv,
            'La fecha inicial no puede ser posterior a la fecha final.',
        )




