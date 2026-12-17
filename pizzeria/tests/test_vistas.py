import csv
import io
import re
from datetime import timedelta
from decimal import Decimal

from django.contrib.staticfiles import finders
from django.template.loader import render_to_string
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from cuentas.models import RolUsuario
from cuentas.servicios import crear_usuario
from pizzeria.forms import FormularioEditarCantidadPlato, FormularioMesa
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
    anular_pedido,
    cobrar_y_cerrar,
    completar_plato,
    crear_mesa,
    crear_producto,
    iniciar_preparacion_plato,
    marcar_entregado,
    retirar_o_eliminar_mesa,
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


class FiltrosYOrdenamientoVistasMesasTests(TestCase):
    """Pruebas HTTP de filtros, validaciones y ordenamiento en Gestión de Mesas (RF-2, RF-7)."""

    def setUp(self):
        self.admin = crear_usuario(
            nombre_usuario='admin_fmesas',
            contrasena='password123',
            rol=RolUsuario.ADMINISTRACION,
        )
        self.mozo = crear_usuario(
            nombre_usuario='mozo_fmesas',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.cocina = crear_usuario(
            nombre_usuario='cocina_fmesas',
            contrasena='password123',
            rol=RolUsuario.COCINA,
        )
        self.caja = crear_usuario(
            nombre_usuario='caja_fmesas',
            contrasena='password123',
            rol=RolUsuario.CAJA,
        )

        self.mesa_1 = crear_mesa(identificador='Mesa 1', capacidad=2)
        self.terraza_sur = crear_mesa(identificador='Terraza Sur', capacidad=8)
        self.terraza_norte = crear_mesa(identificador='Terraza Norte', capacidad=4)

        abrir_pedido(
            mesa_id=self.terraza_sur.pk,
            mozo=self.mozo,
            items=[{'producto_id': crear_producto(nombre='Pizza Base', precio=Decimal('25.00')).pk, 'cantidad': 1}],
        )

        Pedido.objects.create(
            mesa=self.terraza_norte,
            mozo=self.mozo,
            estado=EstadoPedido.CERRADO,
        )
        self.terraza_norte.activa = False
        self.terraza_norte.save(update_fields=['activa'])

    def test_acceso_restringido_403_con_filtros_para_otros_roles(self):
        for usuario in (self.mozo, self.cocina, self.caja):
            self.client.force_login(usuario)
            resp = self.client.get(
                reverse('pizzeria:lista_mesas'),
                data={'busqueda': 'Mesa', 'capacidad_min': '2', 'ordenar': 'capacidad'},
            )
            self.assertEqual(resp.status_code, 403)

    def test_filtros_combinados_errores_y_ordenamiento_sin_paginacion(self):
        self.client.force_login(self.admin)

        # Combinación Y conservando valores y sin paginación
        resp = self.client.get(
            reverse('pizzeria:lista_mesas'),
            data={
                'busqueda': '  terraza ',
                'estado_operativo': EstadoMesa.OCUPADA,
                'disponibilidad': 'ACTIVA',
                'capacidad_min': '4',
                'capacidad_max': '8',
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Terraza Sur')
        self.assertNotContains(resp, 'Terraza Norte')
        self.assertNotContains(resp, 'Mesa 1')
        self.assertContains(resp, 'Limpiar filtros')
        self.assertNotContains(resp, 'Página 1 de')

        # Extremos únicos de capacidad
        resp_min = self.client.get(reverse('pizzeria:lista_mesas'), data={'capacidad_min': '4'})
        self.assertContains(resp_min, 'Terraza Sur')
        self.assertContains(resp_min, 'Terraza Norte')
        self.assertNotContains(resp_min, 'Mesa 1')

        resp_max = self.client.get(reverse('pizzeria:lista_mesas'), data={'capacidad_max': '4'})
        self.assertContains(resp_max, 'Mesa 1')
        self.assertContains(resp_max, 'Terraza Norte')
        self.assertNotContains(resp_max, 'Terraza Sur')

        # Solo espacios equivale a texto vacío
        resp_espacios = self.client.get(reverse('pizzeria:lista_mesas'), data={'busqueda': '   '})
        self.assertEqual(resp_espacios.status_code, 200)
        self.assertContains(resp_espacios, 'Mesa 1')
        self.assertContains(resp_espacios, 'Terraza Sur')
        self.assertContains(resp_espacios, 'Terraza Norte')

        # Sin coincidencias muestra aviso en español
        resp_vacio = self.client.get(
            reverse('pizzeria:lista_mesas'),
            data={'busqueda': 'Balcon'},
        )
        self.assertContains(
            resp_vacio,
            'No se encontraron mesas que coincidan con los filtros aplicados.',
        )

        # Rango invertido, <= 0 y no entero rechazan mostrando error y sin resultados erróneos
        resp_inv = self.client.get(
            reverse('pizzeria:lista_mesas'),
            data={'capacidad_min': '8', 'capacidad_max': '4'},
        )
        self.assertContains(resp_inv, 'La capacidad mínima no puede ser mayor que la capacidad máxima.')
        self.assertNotContains(resp_inv, 'Terraza Sur')

        resp_cero = self.client.get(
            reverse('pizzeria:lista_mesas'),
            data={'capacidad_min': '0'},
        )
        self.assertContains(resp_cero, 'La capacidad mínima debe ser mayor o igual a 1.')
        self.assertNotContains(resp_cero, 'Mesa 1')

        resp_dec = self.client.get(
            reverse('pizzeria:lista_mesas'),
            data={'capacidad_max': '2.5'},
        )
        self.assertContains(resp_dec, 'La capacidad máxima debe ser un número entero válido.')
        self.assertNotContains(resp_dec, 'Mesa 1')

        # Ordenamiento descendente por capacidad conservando filtro y sin ordenar Acciones
        resp_ord = self.client.get(
            reverse('pizzeria:lista_mesas'),
            data={'disponibilidad': 'ACTIVA', 'ordenar': 'capacidad', 'direccion': 'desc'},
        )
        html = resp_ord.content.decode('utf-8')
        self.assertLess(html.index('Terraza Sur'), html.index('Mesa 1'))
        self.assertNotContains(resp_ord, 'Terraza Norte')
        self.assertContains(resp_ord, '<th>Acciones</th>')


class FiltrosYOrdenamientoVistasCartaTests(TestCase):
    """Pruebas HTTP de filtros, validaciones y ordenamiento en Carta de Productos (RF-3, RF-7)."""

    def setUp(self):
        self.admin = crear_usuario(
            nombre_usuario='admin_fcarta',
            contrasena='password123',
            rol=RolUsuario.ADMINISTRACION,
        )
        self.mozo = crear_usuario(
            nombre_usuario='mozo_fcarta',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.cocina = crear_usuario(
            nombre_usuario='cocina_fcarta',
            contrasena='password123',
            rol=RolUsuario.COCINA,
        )
        self.caja = crear_usuario(
            nombre_usuario='caja_fcarta',
            contrasena='password123',
            rol=RolUsuario.CAJA,
        )

        self.bebida = crear_producto(nombre='Bebida Chica', precio=Decimal('8.00'))
        self.americana = crear_producto(nombre='Pizza Americana', precio=Decimal('34.90'))
        self.especial = crear_producto(
            nombre='Pizza Especial',
            precio=Decimal('45.00'),
            activo=False,
        )

    def test_acceso_restringido_403_con_filtros_para_otros_roles(self):
        for usuario in (self.mozo, self.cocina, self.caja):
            self.client.force_login(usuario)
            resp = self.client.get(
                reverse('pizzeria:lista_carta'),
                data={'busqueda': 'Pizza', 'precio_min': '10.00', 'ordenar': 'precio'},
            )
            self.assertEqual(resp.status_code, 403)

    def test_filtros_combinados_errores_y_ordenamiento_sin_paginacion(self):
        self.client.force_login(self.admin)

        # Combinación Y sin paginación
        resp = self.client.get(
            reverse('pizzeria:lista_carta'),
            data={
                'busqueda': '  pizza ',
                'disponibilidad': 'ACTIVO',
                'precio_min': '30.00',
                'precio_max': '40.00',
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Pizza Americana')
        self.assertContains(resp, 'S/ 34,90')
        self.assertNotContains(resp, 'Pizza Especial')
        self.assertNotContains(resp, 'Bebida Chica')
        self.assertContains(resp, 'Limpiar filtros')
        self.assertNotContains(resp, 'Página 1 de')

        # Extremos únicos de precio
        resp_min = self.client.get(reverse('pizzeria:lista_carta'), data={'precio_min': '34.90'})
        self.assertContains(resp_min, 'Pizza Americana')
        self.assertContains(resp_min, 'Pizza Especial')
        self.assertNotContains(resp_min, 'Bebida Chica')

        resp_max = self.client.get(reverse('pizzeria:lista_carta'), data={'precio_max': '34.90'})
        self.assertContains(resp_max, 'Bebida Chica')
        self.assertContains(resp_max, 'Pizza Americana')
        self.assertNotContains(resp_max, 'Pizza Especial')

        # Solo espacios equivale a texto vacío
        resp_espacios = self.client.get(reverse('pizzeria:lista_carta'), data={'busqueda': '   '})
        self.assertContains(resp_espacios, 'Bebida Chica')
        self.assertContains(resp_espacios, 'Pizza Americana')
        self.assertContains(resp_espacios, 'Pizza Especial')

        # Sin coincidencias muestra aviso en español
        resp_vacio = self.client.get(
            reverse('pizzeria:lista_carta'),
            data={'busqueda': 'Tiramisu'},
        )
        self.assertContains(
            resp_vacio,
            'No se encontraron productos que coincidan con los filtros aplicados.',
        )

        # Precios inválidos (invertido, <= 0, >2 decimales y no numérico) bloquean resultados erróneos
        resp_inv = self.client.get(
            reverse('pizzeria:lista_carta'),
            data={'precio_min': '50.00', 'precio_max': '20.00'},
        )
        self.assertContains(resp_inv, 'El precio mínimo no puede ser mayor que el precio máximo.')
        self.assertNotContains(resp_inv, 'Pizza Americana')

        resp_cero = self.client.get(
            reverse('pizzeria:lista_carta'),
            data={'precio_min': '0'},
        )
        self.assertContains(resp_cero, 'El precio mínimo debe ser mayor que cero.')
        self.assertNotContains(resp_cero, 'Bebida Chica')

        resp_neg = self.client.get(
            reverse('pizzeria:lista_carta'),
            data={'precio_max': '-3.00'},
        )
        self.assertContains(resp_neg, 'El precio máximo debe ser mayor que cero.')
        self.assertNotContains(resp_neg, 'Bebida Chica')

        resp_dec = self.client.get(
            reverse('pizzeria:lista_carta'),
            data={'precio_max': '12.345'},
        )
        self.assertContains(resp_dec, 'El precio máximo solo admite hasta 2 decimales.')
        self.assertNotContains(resp_dec, 'Bebida Chica')

        resp_txt = self.client.get(
            reverse('pizzeria:lista_carta'),
            data={'precio_min': 'abc'},
        )
        self.assertContains(resp_txt, 'Ingresa un precio mínimo numérico válido.')
        self.assertNotContains(resp_txt, 'Bebida Chica')

        # Ordenamiento descendente por precio conservando filtro y sin ordenar Acciones
        resp_ord = self.client.get(
            reverse('pizzeria:lista_carta'),
            data={'disponibilidad': 'ACTIVO', 'ordenar': 'precio', 'direccion': 'desc'},
        )
        html = resp_ord.content.decode('utf-8')
        self.assertLess(html.index('Pizza Americana'), html.index('Bebida Chica'))
        self.assertNotContains(resp_ord, 'Pizza Especial')
        self.assertContains(resp_ord, '<th>Acciones</th>')


class ConsultaPedidosVistasTests(TestCase):
    """Pruebas HTTP de Consulta de Pedidos por rol, solo lectura, paginación y RF-6."""

    def setUp(self):
        self.admin = crear_usuario(
            nombre_usuario='admin_vcons',
            contrasena='password123',
            rol=RolUsuario.ADMINISTRACION,
        )
        self.mozo_a = crear_usuario(
            nombre_usuario='mozo_vcons_a',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.mozo_b = crear_usuario(
            nombre_usuario='mozo_vcons_b',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.cocina = crear_usuario(
            nombre_usuario='cocina_vcons',
            contrasena='password123',
            rol=RolUsuario.COCINA,
        )
        self.caja = crear_usuario(
            nombre_usuario='caja_vcons',
            contrasena='password123',
            rol=RolUsuario.CAJA,
        )

        self.mesa_1 = crear_mesa(identificador='Mesa C1', capacidad=4)
        self.mesa_2 = crear_mesa(identificador='Mesa C2', capacidad=4)
        self.pizza = crear_producto(nombre='Pizza Consulta', precio=Decimal('30.00'))

        # Pedido 1: mozo_a, PENDIENTE
        self.p_pendiente = abrir_pedido(
            mesa_id=self.mesa_1.pk,
            mozo=self.mozo_a,
            items=[{'producto_id': self.pizza.pk, 'cantidad': 1}],
        )

        # Pedido 2: mozo_b, CERRADO
        self.p_cerrado = abrir_pedido(
            mesa_id=self.mesa_2.pk,
            mozo=self.mozo_b,
            items=[{'producto_id': self.pizza.pk, 'cantidad': 2}],
        )
        d2 = self.p_cerrado.detalles.first()
        iniciar_preparacion_plato(detalle_id=d2.pk)
        completar_plato(detalle_id=d2.pk)
        marcar_entregado(pedido_id=self.p_cerrado.pk)
        cobrar_y_cerrar(
            pedido_id=self.p_cerrado.pk,
            cajero=self.caja,
            metodo_pago=MetodoPago.YAPE_PLIN,
        )

    def test_acceso_navegacion_solo_lectura_y_aislamiento_por_rol(self):
        url = reverse('pizzeria:consulta_pedidos')
        self.assertEqual(self.client.get(url).status_code, 302)

        for usuario in (self.admin, self.mozo_a, self.cocina, self.caja):
            self.client.force_login(usuario)
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, 'Consulta de Pedidos')
            self.assertContains(resp, 'N.° de pedido')
            self.assertContains(resp, 'Método de pago')
            # Solo lectura: sin columna Acciones ni botones operativos
            self.assertNotContains(resp, '<th>Acciones</th>')
            self.assertNotContains(resp, 'Cobrar cuenta')
            self.assertNotContains(resp, 'Anular pedido')

        # Mozo ve solo sus pedidos, no ve filtro mozo y no descubre pedido ajeno por número
        self.client.force_login(self.mozo_a)
        resp_mozo = self.client.get(url)
        self.assertContains(resp_mozo, f'<td data-etiqueta="N.° de pedido">#{self.p_pendiente.pk}</td>')
        self.assertNotContains(resp_mozo, f'<td data-etiqueta="N.° de pedido">#{self.p_cerrado.pk}</td>')
        self.assertNotContains(resp_mozo, 'name="mozo"')

        resp_ajeno = self.client.get(url, data={'numero_pedido': self.p_cerrado.pk})
        self.assertContains(
            resp_ajeno,
            'No se encontraron pedidos que coincidan con los criterios indicados dentro de tu alcance.',
        )

        # Cocina no puede filtrar por Cerrado; Caja no puede filtrar por Pendiente
        self.client.force_login(self.cocina)
        resp_cocina_err = self.client.get(url, data={'estado': EstadoPedido.CERRADO})
        self.assertContains(resp_cocina_err, 'El estado seleccionado no está permitido para tu rol.')
        self.assertNotContains(resp_cocina_err, f'<td data-etiqueta="N.° de pedido">#{self.p_pendiente.pk}</td>')

        self.client.force_login(self.caja)
        resp_caja_err = self.client.get(url, data={'estado': EstadoPedido.PENDIENTE})
        self.assertContains(resp_caja_err, 'El estado seleccionado no está permitido para tu rol.')
        self.assertNotContains(resp_caja_err, f'<td data-etiqueta="N.° de pedido">#{self.p_cerrado.pk}</td>')

    def test_paginacion_10_por_pagina_reset_al_ordenar_y_paginas_invalidas(self):
        # Completar 12 pedidos en total (ya hay 2 en setUp, creamos 10 más)
        pedidos_extra = []
        for idx in range(10):
            ped = abrir_pedido(
                mesa_id=self.mesa_2.pk,
                mozo=self.mozo_a,
                items=[{'producto_id': self.pizza.pk, 'cantidad': 1}],
            )
            anular_pedido(pedido_id=ped.pk)
            pedidos_extra.append(ped)

        self.client.force_login(self.admin)
        url = reverse('pizzeria:consulta_pedidos')

        # Página 1 muestra 10 más recientes
        resp_p1 = self.client.get(url)
        self.assertEqual(resp_p1.status_code, 200)
        self.assertContains(resp_p1, 'Página 1 de 2')
        self.assertContains(resp_p1, '12 registros en total')
        self.assertContains(resp_p1, f'<td data-etiqueta="N.° de pedido">#{pedidos_extra[-1].pk}</td>')
        self.assertNotContains(resp_p1, f'<td data-etiqueta="N.° de pedido">#{self.p_pendiente.pk}</td>')

        # Página 2 muestra los 2 restantes y enlaces de ordenamiento reinician a página 1
        resp_p2 = self.client.get(url, data={'estado': EstadoPedido.ANULADO, 'pagina': 2})
        # Con filtro ANULADO hay exactamente 10 -> página 2 cae en página 1 con aviso
        self.assertContains(resp_p2, 'supera el total disponible; se muestra la página 1.')

        resp_p2_todos = self.client.get(url, data={'pagina': 2, 'mesa': self.mesa_2.pk})
        self.assertContains(resp_p2_todos, 'Página 2 de 2')
        self.assertContains(resp_p2_todos, f'<td data-etiqueta="N.° de pedido">#{self.p_cerrado.pk}</td>')
        # El enlace de ordenar preserva mesa pero NO arrastra pagina=2 (resetea a página 1)
        html_p2 = resp_p2_todos.content.decode('utf-8')
        self.assertIn('ordenar=numero', html_p2)
        self.assertIn(f'mesa={self.mesa_2.pk}', html_p2)
        self.assertNotIn('pagina=2&amp;ordenar=', html_p2)
        self.assertNotIn('ordenar=numero&amp;direccion=asc&amp;pagina=2', html_p2)

        # Páginas inválidas o <= 0
        resp_abc = self.client.get(url, data={'pagina': 'abc'})
        self.assertContains(resp_abc, 'El número de página solicitado no es válido; se muestra la página 1.')
        resp_cero = self.client.get(url, data={'pagina': '0'})
        self.assertContains(resp_cero, 'El número de página debe ser mayor o igual a 1; se muestra la página 1.')

        # Fechas inválidas muestran error claro
        resp_fecha = self.client.get(url, data={'fecha_inicio': '2026-02-30'})
        self.assertContains(resp_fecha, 'Ingresa una fecha inicial válida.')
        self.assertNotContains(resp_fecha, f'<td data-etiqueta="N.° de pedido">#{self.p_cerrado.pk}</td>')

    def test_toggle_desactivados_y_limpieza_automatica_en_consulta(self):
        mesa_hist = crear_mesa(identificador='Mesa Baja', capacidad=2)
        mozo_hist = crear_usuario(
            nombre_usuario='mozo_baja',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        p_hist = abrir_pedido(
            mesa_id=mesa_hist.pk,
            mozo=mozo_hist,
            items=[{'producto_id': self.pizza.pk, 'cantidad': 1}],
        )
        anular_pedido(pedido_id=p_hist.pk)
        retirar_o_eliminar_mesa(mesa_id=mesa_hist.pk)
        mozo_hist.is_active = False
        mozo_hist.save(update_fields=['is_active'])

        self.client.force_login(self.admin)
        url = reverse('pizzeria:consulta_pedidos')

        # Sin incluir_desactivados: pedido histórico visible, pero opciones no salen en selectores
        resp_base = self.client.get(url)
        self.assertContains(resp_base, f'<td data-etiqueta="N.° de pedido">#{p_hist.pk}</td>')
        self.assertContains(resp_base, 'Mesa Baja')
        self.assertNotContains(resp_base, 'Mesa Baja (Desactivada)')
        self.assertNotContains(resp_base, 'mozo_baja (Desactivado)')

        # Con incluir_desactivados=on: aparecen identificados y permiten filtrar
        resp_inc = self.client.get(
            url,
            data={
                'mesa': mesa_hist.pk,
                'mozo': mozo_hist.pk,
                'incluir_desactivados': 'on',
            },
        )
        self.assertContains(resp_inc, 'Mesa Baja (Desactivada)')
        self.assertContains(resp_inc, 'mozo_baja (Desactivado)')
        self.assertContains(resp_inc, f'<td data-etiqueta="N.° de pedido">#{p_hist.pk}</td>')
        self.assertNotContains(resp_inc, f'<td data-etiqueta="N.° de pedido">#{self.p_pendiente.pk}</td>')

        # Al desmarcar incluir_desactivados manteniendo mesa/mozo desactivados -> limpia automáticamente con aviso
        resp_limpio = self.client.get(
            url,
            data={'mesa': mesa_hist.pk, 'mozo': mozo_hist.pk},
        )
        self.assertContains(resp_limpio, 'Se limpió el filtro de mesa')
        self.assertContains(resp_limpio, 'Se limpió el filtro de mozo')
        self.assertContains(resp_limpio, f'<td data-etiqueta="N.° de pedido">#{self.p_pendiente.pk}</td>')
        self.assertContains(resp_limpio, f'<td data-etiqueta="N.° de pedido">#{p_hist.pk}</td>')
        html_limpio = resp_limpio.content.decode('utf-8')
        self.assertNotIn(f'mesa={mesa_hist.pk}', html_limpio)
        self.assertNotIn(f'mozo={mozo_hist.pk}', html_limpio)


class ReportesAvanzadosVistasTests(TestCase):
    """Pruebas HTTP de Reportes ampliados: filtros, nota producto, paginación 10/pág, orden y RF-6."""

    def setUp(self):
        self.admin = crear_usuario(
            nombre_usuario='admin_vrep',
            contrasena='password123',
            rol=RolUsuario.ADMINISTRACION,
        )
        self.mozo_1 = crear_usuario(
            nombre_usuario='mozo_vrep1',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.mozo_2 = crear_usuario(
            nombre_usuario='mozo_vrep2',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.caja = crear_usuario(
            nombre_usuario='caja_vrep',
            contrasena='password123',
            rol=RolUsuario.CAJA,
        )
        self.mesa_1 = crear_mesa(identificador='Mesa VR1', capacidad=4)
        self.mesa_2 = crear_mesa(identificador='Mesa VR2', capacidad=4)

    def _cerrar(self, mesa, mozo, items, metodo_pago):
        ped = abrir_pedido(mesa_id=mesa.pk, mozo=mozo, items=items)
        for det in ped.detalles.all():
            iniciar_preparacion_plato(detalle_id=det.pk)
            completar_plato(detalle_id=det.pk)
        marcar_entregado(pedido_id=ped.pk)
        return cobrar_y_cerrar(pedido_id=ped.pk, cajero=self.caja, metodo_pago=metodo_pago)

    def test_filtros_combinados_nota_producto_extremo_unico_y_errores_espanol(self):
        pizza = crear_producto(nombre='Pizza Reporte', precio=Decimal('30.00'))
        bebida = crear_producto(nombre='Chicha Morada', precio=Decimal('10.00'))

        # Comanda mixta: 2x Pizza (60.00) + 1x Chicha (10.00) = 70.00
        self._cerrar(
            self.mesa_1,
            self.mozo_1,
            [{'producto_id': pizza.pk, 'cantidad': 2}, {'producto_id': bebida.pk, 'cantidad': 1}],
            MetodoPago.TARJETA,
        )
        self._cerrar(
            self.mesa_2,
            self.mozo_2,
            [{'producto_id': pizza.pk, 'cantidad': 1}],
            MetodoPago.EFECTIVO,
        )

        self.client.force_login(self.admin)
        url = reverse('pizzeria:reportes_ventas')
        hoy_str = timezone.localdate().strftime('%Y-%m-%d')

        # Combinación Y con producto específico + nota aclaratoria + cálculo aislado S/ 60,00
        resp = self.client.get(
            url,
            data={
                'fecha_inicio': hoy_str,
                'fecha_fin': hoy_str,
                'metodo_pago': MetodoPago.TARJETA,
                'mesa': self.mesa_1.pk,
                'mozo': self.mozo_1.pk,
                'producto': pizza.pk,
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Nota aclaratoria: al filtrar por')
        self.assertContains(resp, 'Pizza Reporte')
        self.assertContains(resp, 'S/ 60,00')
        self.assertNotContains(resp, 'S/ 70,00')
        html_rep = resp.content.decode('utf-8')
        self.assertNotIn('Chicha Morada', html_rep[html_rep.index('<table'):])

        # Extremo único de fecha
        resp_unico = self.client.get(url, data={'fecha_inicio': hoy_str})
        self.assertContains(resp_unico, f'Desde {timezone.localdate().strftime("%d/%m/%Y")}')
        self.assertContains(resp_unico, 'S/ 100,00')

        # Errores en español sin mostrar resumen erróneo
        resp_pago = self.client.get(url, data={'metodo_pago': 'CRIPTO'})
        self.assertContains(resp_pago, 'Debes seleccionar un método de pago válido.')
        self.assertNotContains(resp_pago, 'Período consultado')

        resp_fecha = self.client.get(url, data={'fecha_inicio': '2026-02-30'})
        self.assertContains(resp_fecha, 'Ingresa una fecha inicial válida.')
        self.assertNotContains(resp_fecha, 'Período consultado')

    def test_paginacion_10_platos_ordenamiento_y_rf6_desactivados(self):
        productos = [
            crear_producto(nombre=f'Plato {i:02d}', precio=Decimal(f'{10 + i}.00'))
            for i in range(1, 12)
        ]
        plato_baja = crear_producto(nombre='Plato Baja 12', precio=Decimal('5.00'))
        mesa_baja = crear_mesa(identificador='Mesa VR Baja', capacidad=2)
        mozo_baja = crear_usuario(
            nombre_usuario='mozo_vr_baja',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )

        # Venta 1 con 11 platos (cantidades 12..2) -> montos > 20.00
        self._cerrar(
            self.mesa_1,
            self.mozo_1,
            [{'producto_id': p.pk, 'cantidad': 13 - idx} for idx, p in enumerate(productos, start=1)],
            MetodoPago.EFECTIVO,
        )
        # Venta 2 con Plato Baja 12 (1 unidad = S/ 5.00 -> menor en todo)
        self._cerrar(
            mesa_baja,
            mozo_baja,
            [{'producto_id': plato_baja.pk, 'cantidad': 1}],
            MetodoPago.YAPE_PLIN,
        )

        retirar_o_eliminar_producto(producto_id=plato_baja.pk)
        retirar_o_eliminar_mesa(mesa_id=mesa_baja.pk)
        mozo_baja.is_active = False
        mozo_baja.save(update_fields=['is_active'])

        self.client.force_login(self.admin)
        url = reverse('pizzeria:reportes_ventas')

        # Página 1 muestra 10 platos (no incluye Plato 11 ni Plato Baja 12)
        resp_p1 = self.client.get(url)
        self.assertContains(resp_p1, 'Página 1 de 2')
        self.assertContains(resp_p1, '12 registros en total')
        self.assertContains(resp_p1, 'Plato 01')
        self.assertNotContains(resp_p1, 'Plato Baja 12')

        # Página 2 muestra los 2 restantes y preserva ordenamiento
        resp_p2 = self.client.get(url, data={'pagina': 2})
        self.assertContains(resp_p2, 'Página 2 de 2')
        self.assertContains(resp_p2, 'Plato Baja 12')

        # Ordenar por monto ascendente coloca Plato Baja 12 (S/ 5,00) en página 1
        resp_ord = self.client.get(url, data={'ordenar': 'monto', 'direccion': 'asc'})
        html_ord = resp_ord.content.decode('utf-8')
        self.assertIn('Plato Baja 12', html_ord)
        self.assertIn('S/ 5,00', html_ord)

        # Páginas inválidas o fuera de rango muestran aviso en español
        resp_abc = self.client.get(url, data={'pagina': 'abc'})
        self.assertContains(resp_abc, 'El número de página solicitado no es válido; se muestra la página 1.')
        resp_fuera = self.client.get(url, data={'pagina': '99'})
        self.assertContains(resp_fuera, 'La página solicitada (99) supera el total disponible; se muestra la página 2.')

        # RF-6: desactivados en selector y limpieza automática al desmarcar
        resp_inc = self.client.get(
            url,
            data={
                'mesa': mesa_baja.pk,
                'mozo': mozo_baja.pk,
                'producto': plato_baja.pk,
                'incluir_desactivados': 'on',
            },
        )
        self.assertContains(resp_inc, 'Mesa VR Baja (Desactivada)')
        self.assertContains(resp_inc, 'mozo_vr_baja (Desactivado)')
        self.assertContains(resp_inc, 'Plato Baja 12 (Desactivado)')
        self.assertContains(resp_inc, 'S/ 5,00')

        resp_limpio = self.client.get(
            url,
            data={
                'mesa': mesa_baja.pk,
                'mozo': mozo_baja.pk,
                'producto': plato_baja.pk,
            },
        )
        self.assertContains(resp_limpio, 'Se limpió el filtro de mesa')
        self.assertContains(resp_limpio, 'Se limpió el filtro de mozo')
        self.assertContains(resp_limpio, 'Se limpió el filtro de producto')
        html_limpio = resp_limpio.content.decode('utf-8')
        self.assertNotIn(f'mesa={mesa_baja.pk}', html_limpio)
        self.assertNotIn(f'mozo={mozo_baja.pk}', html_limpio)
        self.assertNotIn(f'producto={plato_baja.pk}', html_limpio)


class ExportacionVistasTests(TestCase):
    """Pruebas HTTP de exportación CSV/Excel/PDF, botones, bloqueos y permisos (RF-8)."""

    def setUp(self):
        self.admin = crear_usuario(
            nombre_usuario='admin_vexp',
            contrasena='password123',
            rol=RolUsuario.ADMINISTRACION,
        )
        self.caja = crear_usuario(
            nombre_usuario='caja_vexp',
            contrasena='password123',
            rol=RolUsuario.CAJA,
        )
        self.mozo = crear_usuario(
            nombre_usuario='mozo_vexp',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.cocina = crear_usuario(
            nombre_usuario='cocina_vexp',
            contrasena='password123',
            rol=RolUsuario.COCINA,
        )
        self.mesa_1 = crear_mesa(identificador='=MesaV1', capacidad=4)
        self.mesa_2 = crear_mesa(identificador='Mesa Cañón', capacidad=4)
        self.productos = [
            crear_producto(nombre=f'Pizza Niño {i:02d}', precio=Decimal('20.00'))
            for i in range(1, 12)
        ]

    def _cerrar(self, mesa, items):
        ped = abrir_pedido(mesa_id=mesa.pk, mozo=self.mozo, items=items)
        for det in ped.detalles.all():
            iniciar_preparacion_plato(detalle_id=det.pk)
            completar_plato(detalle_id=det.pk)
        marcar_entregado(pedido_id=ped.pk)
        return cobrar_y_cerrar(pedido_id=ped.pk, cajero=self.caja, metodo_pago=MetodoPago.EFECTIVO)

    def test_consulta_pedidos_exportacion_permisos_botones_y_bloqueo_vacio(self):
        # 11 cerrados + 1 pendiente = 12 pedidos
        for _ in range(11):
            self._cerrar(self.mesa_2, [{'producto_id': self.productos[0].pk, 'cantidad': 1}])
        abrir_pedido(
            mesa_id=self.mesa_1.pk,
            mozo=self.mozo,
            items=[{'producto_id': self.productos[1].pk, 'cantidad': 1}],
        )

        url_consulta = reverse('pizzeria:consulta_pedidos')
        url_exportar = reverse('pizzeria:exportar_consulta_pedidos')

        # Anónimo redirige; Mozo y Cocina no ven botones y reciben 403 al intentar exportar
        self.assertEqual(self.client.get(url_exportar, data={'formato': 'csv'}).status_code, 302)
        for usuario in (self.mozo, self.cocina):
            self.client.force_login(usuario)
            resp_html = self.client.get(url_consulta)
            self.assertEqual(resp_html.status_code, 200)
            self.assertNotContains(resp_html, 'Exportar CSV')
            self.assertNotContains(resp_html, 'Exportar Excel')
            self.assertNotContains(resp_html, 'Exportar PDF')
            for fmt in ('csv', 'excel', 'pdf'):
                self.assertEqual(
                    self.client.get(url_exportar, data={'formato': fmt}).status_code,
                    403,
                )

        # Administración ve botones y descarga CSV, Excel y PDF con TODOS los 12 pedidos
        self.client.force_login(self.admin)
        resp_admin_html = self.client.get(url_consulta)
        self.assertContains(resp_admin_html, 'Exportar CSV')
        self.assertContains(resp_admin_html, 'Exportar Excel')
        self.assertContains(resp_admin_html, 'Exportar PDF')

        resp_csv = self.client.get(url_exportar, data={'formato': 'csv'})
        self.assertEqual(resp_csv.status_code, 200)
        self.assertIn('attachment; filename="consulta_pedidos_', resp_csv['Content-Disposition'])
        self.assertTrue(resp_csv.content.startswith(b'\xef\xbb\xbf'))
        filas_csv = list(csv.reader(io.StringIO(resp_csv.content.decode('utf-8-sig'))))
        self.assertEqual(len(filas_csv), 13)
        self.assertTrue(any("'=MesaV1" in fila for fila in filas_csv[1:]))

        resp_xlsx = self.client.get(url_exportar, data={'formato': 'excel'})
        self.assertEqual(resp_xlsx.status_code, 200)
        wb = load_workbook(io.BytesIO(resp_xlsx.content))
        self.assertEqual(wb.active.max_row, 13)

        resp_pdf = self.client.get(url_exportar, data={'formato': 'pdf'})
        self.assertEqual(resp_pdf.status_code, 200)
        self.assertEqual(resp_pdf['Content-Type'], 'application/pdf')
        self.assertTrue(resp_pdf.content.startswith(b'%PDF-'))

        # Caja también exporta (solo sus 11 pedidos permitidos)
        self.client.force_login(self.caja)
        self.assertContains(self.client.get(url_consulta), 'Exportar CSV')
        resp_caja_csv = self.client.get(url_exportar, data={'formato': 'csv'})
        self.assertEqual(resp_caja_csv.status_code, 200)
        filas_caja = list(csv.reader(io.StringIO(resp_caja_csv.content.decode('utf-8-sig'))))
        self.assertEqual(len(filas_caja), 12)

        # 0 resultados oculta botones y bloquea descarga directa con aviso en español
        self.client.force_login(self.admin)
        resp_vacio_html = self.client.get(url_consulta, data={'numero_pedido': 999999})
        self.assertNotContains(resp_vacio_html, 'Exportar CSV')
        resp_vacio_exp = self.client.get(
            url_exportar,
            data={'numero_pedido': 999999, 'formato': 'csv'},
            follow=True,
        )
        self.assertEqual(resp_vacio_exp.status_code, 200)
        self.assertNotIn('Content-Disposition', resp_vacio_exp)
        self.assertContains(resp_vacio_exp, 'No existen resultados para exportar con los filtros aplicados.')

    def test_reporte_ventas_exportacion_permisos_resumen_y_bloqueo_vacio(self):
        # Venta cerrada con los 11 platos + 1 producto adicional (=12 filas > 10 por página)
        prod_extra = crear_producto(nombre='@Postre Extra', precio=Decimal('15.00'))
        self._cerrar(
            self.mesa_2,
            [{'producto_id': p.pk, 'cantidad': 1} for p in self.productos]
            + [{'producto_id': prod_extra.pk, 'cantidad': 2}],
        )

        url_rep = reverse('pizzeria:reportes_ventas')
        url_exp = reverse('pizzeria:exportar_reporte_ventas')

        for usuario in (self.mozo, self.cocina, self.caja):
            self.client.force_login(usuario)
            self.assertEqual(self.client.get(url_exp, data={'formato': 'csv'}).status_code, 403)

        self.client.force_login(self.admin)
        resp_rep = self.client.get(url_rep)
        self.assertContains(resp_rep, 'Exportar CSV')
        self.assertContains(resp_rep, 'Exportar Excel')
        self.assertContains(resp_rep, 'Exportar PDF')

        # Excel completo con los 12 platos y neutralización '@Postre Extra
        resp_xlsx = self.client.get(url_exp, data={'formato': 'excel'})
        self.assertEqual(resp_xlsx.status_code, 200)
        self.assertIn('attachment; filename="reporte_ventas_', resp_xlsx['Content-Disposition'])
        wb = load_workbook(io.BytesIO(resp_xlsx.content))
        planos = [
            str(celda)
            for fila in wb.active.iter_rows(values_only=True)
            for celda in fila
            if celda is not None
        ]
        self.assertIn('Período consultado', planos)
        self.assertIn("'@Postre Extra", planos)
        self.assertIn('Pizza Niño 11', planos)

        # CSV y PDF válidos
        resp_csv = self.client.get(url_exp, data={'formato': 'csv'})
        self.assertEqual(resp_csv.status_code, 200)
        self.assertTrue(resp_csv.content.startswith(b'\xef\xbb\xbf'))
        resp_pdf = self.client.get(url_exp, data={'formato': 'pdf'})
        self.assertEqual(resp_pdf.status_code, 200)
        self.assertTrue(resp_pdf.content.startswith(b'%PDF-'))

        # Bloqueo cuando hay 0 comandas cerradas
        futuro = (timezone.localdate() + timedelta(days=10)).strftime('%Y-%m-%d')
        resp_vacio = self.client.get(url_rep, data={'fecha_inicio': futuro, 'fecha_fin': futuro})
        self.assertNotContains(resp_vacio, 'Exportar CSV')
        resp_vacio_exp = self.client.get(
            url_exp,
            data={'fecha_inicio': futuro, 'fecha_fin': futuro, 'formato': 'pdf'},
            follow=True,
        )
        self.assertNotIn('Content-Disposition', resp_vacio_exp)
        self.assertContains(resp_vacio_exp, 'No existen resultados para exportar con los filtros aplicados.')


class BaseNavegacionUXVistasTests(TestCase):
    """Pruebas de navegación unificada, aria-current y parcial incremental (T-02)."""

    def setUp(self):
        self.admin = crear_usuario(
            nombre_usuario='admin_nav',
            contrasena='password123',
            rol=RolUsuario.ADMINISTRACION,
        )
        self.mozo = crear_usuario(
            nombre_usuario='mozo_nav',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.cocina = crear_usuario(
            nombre_usuario='cocina_nav',
            contrasena='password123',
            rol=RolUsuario.COCINA,
        )
        self.caja = crear_usuario(
            nombre_usuario='caja_nav',
            contrasena='password123',
            rol=RolUsuario.CAJA,
        )

    def test_aria_current_y_navegacion_agrupada_por_rol_y_ruta(self):
        self.client.force_login(self.admin)

        resp_mesas = self.client.get(reverse('pizzeria:lista_mesas'))
        self.assertContains(
            resp_mesas,
            '<a href="/administracion/mesas/" class="enlace-submenu" aria-current="page">Mesas</a>',
            html=True,
        )
        self.assertIn('aria-current="true"', resp_mesas.content.decode('utf-8'))

        resp_reportes = self.client.get(reverse('pizzeria:reportes_ventas'))
        self.assertContains(
            resp_reportes,
            '<a href="/administracion/reportes/" class="enlace-nav" aria-current="page">Reportes</a>',
            html=True,
        )
        self.assertNotIn('aria-current="true"', resp_reportes.content.decode('utf-8'))

        casos_roles = (
            (self.mozo, reverse('pizzeria:tablero_mozo'), 'Mesas y Pedidos'),
            (self.cocina, reverse('pizzeria:tablero_cocina'), 'Tablero de Cocina'),
            (self.caja, reverse('pizzeria:tablero_caja'), 'Tablero de Caja'),
        )
        for usuario, url, texto_enlace in casos_roles:
            self.client.force_login(usuario)
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200)
            html = resp.content.decode('utf-8')
            self.assertContains(
                resp,
                f'<a href="{url}" class="enlace-nav" aria-current="page">{texto_enlace}</a>',
                html=True,
            )
            self.assertNotIn('submenu-catalogos', html)
            self.assertIn('<script defer src="/static/js/app.js"></script>', html)
            self.assertIn('<dialog id="dialogo-confirmacion"', html)
            self.assertNotIn('http://', html)
            self.assertNotIn('https://', html)

        self.client.force_login(self.mozo)
        resp_consulta = self.client.get(reverse('pizzeria:consulta_pedidos'))
        self.assertContains(
            resp_consulta,
            '<a href="/pedidos/consulta/" class="enlace-nav" aria-current="page">Consulta de Pedidos</a>',
            html=True,
        )

    def test_parcial_control_cantidad_renderiza_botones_no_submit_y_campo_editable(self):
        self.assertIsNotNone(finders.find('js/app.js'))
        formulario = FormularioEditarCantidadPlato(initial={'cantidad': 3})
        html = render_to_string(
            'pizzeria/parciales/control_cantidad.html',
            {'campo': formulario['cantidad'], 'etiqueta': 'Pizza Americana'},
        )
        self.assertIn('class="control-cantidad"', html)
        self.assertIn('data-paso="-1"', html)
        self.assertIn('data-paso="1"', html)
        self.assertEqual(html.count('type="button"'), 2)
        self.assertIn('aria-label="Disminuir cantidad de Pizza Americana"', html)
        self.assertIn('aria-label="Aumentar cantidad de Pizza Americana"', html)
        self.assertIn('type="number"', html)
        self.assertIn('min="1"', html)
        self.assertIn('value="3"', html)


class TableroCocinaYMozoUXTests(TestCase):
    """Pruebas HTTP para los tableros responsivos de Cocina y Mozo (T-03)."""

    def setUp(self):
        self.mozo = crear_usuario(
            nombre_usuario='mozo_ux3',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.cocina = crear_usuario(
            nombre_usuario='cocina_ux3',
            contrasena='password123',
            rol=RolUsuario.COCINA,
        )
        self.mesa_libre = crear_mesa(identificador='Mesa U1', capacidad=4)
        self.mesa_ocupada = crear_mesa(identificador='Mesa U2', capacidad=6)
        self.producto = crear_producto(nombre='Pizza Hawaiana Grande', precio=Decimal('42.50'))
        self.pedido = abrir_pedido(
            mesa_id=self.mesa_ocupada.pk,
            mozo=self.mozo,
            items=[{'producto_id': self.producto.pk, 'cantidad': 2}],
        )
        self.detalle = self.pedido.detalles.first()

    def test_cocina_usa_rejilla_y_lista_platos_sin_tabla_y_avanza_estados(self):
        self.client.force_login(self.cocina)

        resp = self.client.get(reverse('pizzeria:tablero_cocina'))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertNotIn('<table', html)
        self.assertNotIn('tabla-contenedor', html)
        self.assertIn('class="rejilla-cocina"', html)
        self.assertIn('class="tarjeta tarjeta-cocina"', html)
        self.assertIn('class="lista-platos-cocina"', html)
        self.assertIn('2×', html)
        self.assertIn('Pizza Hawaiana Grande', html)
        self.assertIn('class="boton boton-primario">Iniciar preparación</button>', html)

        # Avanzar a En preparación muestra el botón táctil de Completar plato
        resp_prep = self.client.post(
            reverse('pizzeria:avanzar_plato_cocina', args=[self.detalle.pk]),
            data={'estado_esperado': EstadoDetalle.NO_PREPARADO},
            follow=True,
        )
        self.assertEqual(resp_prep.status_code, 200)
        self.assertContains(
            resp_prep,
            'class="boton boton-exito">Completar plato</button>',
        )

        # Completar plato saca la comanda de pendientes en cocina
        resp_fin = self.client.post(
            reverse('pizzeria:avanzar_plato_cocina', args=[self.detalle.pk]),
            data={'estado_esperado': EstadoDetalle.EN_PREPARACION},
            follow=True,
        )
        self.assertEqual(resp_fin.status_code, 200)
        self.assertContains(
            resp_fin,
            'No hay pedidos pendientes ni en preparación en este momento.',
        )
        self.assertNotIn('class="rejilla-cocina"', resp_fin.content.decode('utf-8'))

    def test_mozo_tablero_mesas_renderiza_tarjetas_diferenciadas_y_resumen(self):
        self.client.force_login(self.mozo)
        resp = self.client.get(reverse('pizzeria:tablero_mozo'))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertIn('tarjeta-mesa-libre', html)
        self.assertIn('tarjeta-mesa-ocupada', html)
        self.assertIn('class="resumen-mesa"', html)
        self.assertContains(resp, 'Platos completados')
        self.assertContains(resp, '0 / 1')
        self.assertContains(resp, 'Subtotal acumulado')
        self.assertContains(resp, 'S/ 85,00')
        self.assertContains(resp, 'Abrir pedido')
        self.assertContains(resp, 'Gestionar pedido')
        self.assertContains(resp, 'Actualizar tablero')


class AbrirYDetallePedidoUXTests(TestCase):
    """Pruebas HTTP de UX para abrir_pedido y detalle_pedido (T-04)."""

    def setUp(self):
        self.mozo = crear_usuario(
            nombre_usuario='mozo_ux4',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.cocina = crear_usuario(
            nombre_usuario='cocina_ux4',
            contrasena='password123',
            rol=RolUsuario.COCINA,
        )
        self.mesa = crear_mesa(identificador='Mesa UX4', capacidad=4)
        self.pizza = crear_producto(nombre='Pizza Margarita', precio=Decimal('32.50'))
        self.bebida = crear_producto(nombre='Limonada Frozen', precio=Decimal('12.00'))

    def test_abrir_pedido_incluye_buscador_subtotal_vivo_controles_cantidad_y_envio_post(self):
        self.client.force_login(self.mozo)
        url_abrir = reverse('pizzeria:abrir_pedido', args=[self.mesa.pk])

        resp = self.client.get(url_abrir)
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertIn('data-abrir-pedido', html)
        self.assertIn('<search class="barra-busqueda-platos">', html)
        self.assertIn('data-buscador-platos', html)
        self.assertIn('data-limpiar-busqueda', html)
        self.assertIn('data-sin-coincidencias hidden', html)
        self.assertIn('class="tabla tabla-responsiva"', html)
        self.assertIn('tabindex="0" role="region"', html)
        self.assertIn('data-etiqueta="Producto"', html)
        self.assertIn('data-etiqueta="Precio unitario"', html)
        self.assertIn('data-etiqueta="Cantidad"', html)
        self.assertIn('data-nombre="Pizza Margarita"', html)
        self.assertIn('data-precio="32.50"', html)
        self.assertIn('role="status" aria-live="polite" data-resumen-pedido', html)
        self.assertIn('data-resumen-items', html)
        self.assertIn('data-resumen-subtotal', html)
        self.assertEqual(html.count('class="control-cantidad"'), 2)
        self.assertEqual(html.count('class="boton-cantidad"'), 4)
        self.assertEqual(
            len(re.findall(r'<button\s+type="button"\s+class="boton-cantidad"', html)),
            4,
        )
        self.assertEqual(html.count('data-paso="-1"'), 2)
        self.assertEqual(html.count('data-paso="1"'), 2)

        resp_post = self.client.post(
            url_abrir,
            data={
                f'cantidad_{self.pizza.pk}': '2',
                f'cantidad_{self.bebida.pk}': '1',
            },
        )
        pedido = Pedido.objects.get(mesa=self.mesa)
        self.assertRedirects(resp_post, reverse('pizzeria:detalle_pedido', args=[pedido.pk]))
        self.assertEqual(pedido.total_actual, Decimal('77.00'))

    def test_detalle_pedido_jerarquia_controles_cantidad_confirmaciones_y_acciones_post(self):
        pedido = abrir_pedido(
            mesa_id=self.mesa.pk,
            mozo=self.mozo,
            items=[
                {'producto_id': self.pizza.pk, 'cantidad': 1},
                {'producto_id': self.bebida.pk, 'cantidad': 1},
            ],
        )
        d_pizza, d_bebida = list(pedido.detalles.order_by('id'))

        self.client.force_login(self.mozo)
        url_detalle = reverse('pizzeria:detalle_pedido', args=[pedido.pk])
        resp = self.client.get(url_detalle)
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')

        self.assertIn('class="tabla tabla-responsiva"', html)
        self.assertIn('data-etiqueta="Plato"', html)
        self.assertIn('data-etiqueta="Cantidad"', html)
        self.assertIn('data-etiqueta="Estado en cocina"', html)
        self.assertIn('data-etiqueta="Subtotal"', html)
        self.assertIn('data-etiqueta="Acciones"', html)
        self.assertIn(f'id="id_linea_{d_pizza.pk}_cantidad"', html)
        self.assertIn(f'id="id_linea_{d_bebida.pk}_cantidad"', html)
        self.assertIn('id="id_agregar_cantidad"', html)
        self.assertEqual(html.count('class="control-cantidad"'), 3)  # 2 líneas + agregar
        self.assertIn('<details class="panel-secundario">', html)
        self.assertIn('data-confirmar="¿Deseas quitar Pizza Margarita de la comanda?"', html)
        self.assertIn('data-confirmar-titulo="Anular pedido"', html)
        self.assertLess(
            html.index('Agregar platos al pedido'),
            html.index('Anular pedido'),
        )

        # Editar cantidad, agregar y quitar por POST siguen funcionando igual
        self.client.post(
            reverse('pizzeria:editar_cantidad_plato', args=[pedido.pk, d_pizza.pk]),
            data={'cantidad': '2'},
        )
        d_pizza.refresh_from_db()
        self.assertEqual(d_pizza.cantidad, 2)

        self.client.post(
            reverse('pizzeria:quitar_plato', args=[pedido.pk, d_bebida.pk]),
        )
        self.assertFalse(pedido.detalles.filter(pk=d_bebida.pk).exists())

        # Cocina completa -> "Marcar como entregado" aparece arriba en cabecera_acciones
        iniciar_preparacion_plato(detalle_id=d_pizza.pk)
        completar_plato(detalle_id=d_pizza.pk)
        resp_entregar = self.client.get(url_detalle)
        html_entregar = resp_entregar.content.decode('utf-8')
        self.assertIn('Marcar como entregado', html_entregar)
        self.assertLess(
            html_entregar.index('Marcar como entregado'),
            html_entregar.index('Platos de la comanda'),
        )
        self.assertNotIn('Anular pedido', html_entregar)


class CajaUXVistasTests(TestCase):
    """Pruebas HTTP de UX para el tablero de Caja y punto de cobro en 2 columnas (T-05)."""

    def setUp(self):
        self.mozo = crear_usuario(
            nombre_usuario='mozo_ux5',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.caja = crear_usuario(
            nombre_usuario='caja_ux5',
            contrasena='password123',
            rol=RolUsuario.CAJA,
        )
        self.mesa = crear_mesa(identificador='Mesa UX5', capacidad=4)
        self.producto = crear_producto(nombre='Pizza Cuatro Quesos', precio=Decimal('41.00'))

        self.pedido = abrir_pedido(
            mesa_id=self.mesa.pk,
            mozo=self.mozo,
            items=[{'producto_id': self.producto.pk, 'cantidad': 2}],
        )
        detalle = self.pedido.detalles.first()
        iniciar_preparacion_plato(detalle_id=detalle.pk)
        completar_plato(detalle_id=detalle.pk)
        marcar_entregado(pedido_id=self.pedido.pk)

    def test_tablero_caja_y_punto_cobro_dos_columnas_y_tarjetas_radio(self):
        self.client.force_login(self.caja)

        resp_tablero = self.client.get(reverse('pizzeria:tablero_caja'))
        self.assertEqual(resp_tablero.status_code, 200)
        html_tablero = resp_tablero.content.decode('utf-8')
        self.assertIn('class="tabla tabla-responsiva"', html_tablero)
        self.assertIn('tabindex="0" role="region"', html_tablero)
        for etiqueta in ('Pedido', 'Mesa', 'Mozo', 'Platos', 'Total a cobrar', 'Acción'):
            self.assertIn(f'data-etiqueta="{etiqueta}"', html_tablero)

        url_cobro = reverse('pizzeria:cobrar_pedido', args=[self.pedido.pk])
        resp_cobro = self.client.get(url_cobro)
        self.assertEqual(resp_cobro.status_code, 200)
        html_cobro = resp_cobro.content.decode('utf-8')

        self.assertIn('class="rejilla-cobro"', html_cobro)
        self.assertIn('class="total-cobro-destacado"', html_cobro)
        self.assertContains(resp_cobro, 'S/ 82,00')
        for etiqueta in ('Plato', 'Precio unitario', 'Cantidad', 'Subtotal'):
            self.assertIn(f'data-etiqueta="{etiqueta}"', html_cobro)

        self.assertIn('<fieldset class="grupo-metodos-pago">', html_cobro)
        self.assertEqual(html_cobro.count('class="opcion-pago-tarjeta"'), 4)
        self.assertEqual(html_cobro.count('type="radio"'), 4)
        self.assertNotIn('<select name="metodo_pago"', html_cobro)
        self.assertNotIn('value=""', html_cobro)

        for valor, texto in MetodoPago.choices:
            self.assertIn(f'value="{valor}"', html_cobro)
            self.assertIn(texto, html_cobro)

        # Rechazar POST vacío sin método seleccionado y permitir cobro con radio
        resp_vacio = self.client.post(url_cobro, data={})
        self.assertEqual(resp_vacio.status_code, 200)
        self.assertContains(resp_vacio, 'Debes seleccionar un método de pago.')

        resp_ok = self.client.post(
            url_cobro,
            data={'metodo_pago': MetodoPago.YAPE_PLIN},
            follow=True,
        )
        self.assertRedirects(resp_ok, reverse('pizzeria:tablero_caja'))
        self.assertContains(resp_ok, 'Yape/Plin')
        self.pedido.refresh_from_db()
        self.mesa.refresh_from_db()
        self.assertEqual(self.pedido.estado, EstadoPedido.CERRADO)
        self.assertEqual(self.mesa.estado_operativo, EstadoMesa.LIBRE)


class CatalogosAdminUXTests(TestCase):
    """Pruebas UX para los catálogos administrativos de Mesas y Carta (T-06)."""

    def setUp(self):
        self.admin = crear_usuario(
            nombre_usuario='admin_cat_ux',
            contrasena='password123',
            rol=RolUsuario.ADMINISTRACION,
        )
        self.mozo = crear_usuario(
            nombre_usuario='mozo_cat_ux',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.mesa_libre = crear_mesa(identificador='Mesa Cat 1', capacidad=4)
        self.prod_sin_uso = crear_producto(nombre='Focaccia Clásica', precio=Decimal('18.00'))
        self.prod_con_pedido = crear_producto(nombre='Pizza Histórica', precio=Decimal('39.00'))
        abrir_pedido(
            mesa_id=self.mesa_libre.pk,
            mozo=self.mozo,
            items=[{'producto_id': self.prod_con_pedido.pk, 'cantidad': 1}],
        )
        self.mesa_extra = crear_mesa(identificador='Mesa Cat Libre', capacidad=2)

    def test_mesas_lista_filtros_colapsables_popover_y_confirmacion(self):
        self.client.force_login(self.admin)
        url = reverse('pizzeria:lista_mesas')

        resp_init = self.client.get(url)
        html = resp_init.content.decode('utf-8')
        self.assertIn('<search>', html)
        self.assertIn('<details class="panel-filtros">', html)
        self.assertIn('class="tabla tabla-responsiva"', html)
        for etiqueta in ('Identificador', 'Capacidad', 'Estado operativo', 'Disponibilidad', 'Acciones'):
            self.assertIn(f'data-etiqueta="{etiqueta}"', html)
        self.assertIn(f'popovertarget="opciones-mesa-{self.mesa_extra.pk}"', html)
        self.assertIn(f'<div id="opciones-mesa-{self.mesa_extra.pk}" popover="auto" class="menu-desplegable">', html)
        self.assertIn('data-confirmar-titulo="Retirar o eliminar mesa"', html)

        resp_filtro = self.client.get(url, data={'busqueda': 'Mesa'})
        self.assertIn('<details class="panel-filtros" open>', resp_filtro.content.decode('utf-8'))

        resp_err = self.client.get(url, data={'capacidad_min': '0'})
        self.assertIn('<details class="panel-filtros" open>', resp_err.content.decode('utf-8'))

    def test_carta_lista_filtros_colapsables_popover_y_confirmacion_diferenciada(self):
        self.client.force_login(self.admin)
        url = reverse('pizzeria:lista_carta')

        resp_init = self.client.get(url)
        html = resp_init.content.decode('utf-8')
        self.assertIn('<search>', html)
        self.assertIn('<details class="panel-filtros">', html)
        self.assertIn('class="tabla tabla-responsiva"', html)
        for etiqueta in ('Producto', 'Precio unitario', 'Disponibilidad', 'Acciones'):
            self.assertIn(f'data-etiqueta="{etiqueta}"', html)
        self.assertIn(f'popovertarget="opciones-producto-{self.prod_sin_uso.pk}"', html)
        self.assertIn(f'popovertarget="opciones-producto-{self.prod_con_pedido.pk}"', html)
        self.assertIn('data-confirmar-titulo="Eliminar producto"', html)
        self.assertIn('data-confirmar-titulo="Desactivar producto"', html)

        resp_filtro = self.client.get(url, data={'busqueda': 'Pizza'})
        self.assertIn('<details class="panel-filtros" open>', resp_filtro.content.decode('utf-8'))

        resp_err = self.client.get(url, data={'precio_min': 'abc'})
        self.assertIn('<details class="panel-filtros" open>', resp_err.content.decode('utf-8'))


class ConsultaYReportesUXVistasTests(TestCase):
    """Pruebas UX para Consulta de Pedidos y Reportes de Ventas (T-07)."""

    def setUp(self):
        self.admin = crear_usuario(
            nombre_usuario='admin_cr_ux',
            contrasena='password123',
            rol=RolUsuario.ADMINISTRACION,
        )
        self.mozo = crear_usuario(
            nombre_usuario='mozo_cr_ux',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.cocina = crear_usuario(
            nombre_usuario='cocina_cr_ux',
            contrasena='password123',
            rol=RolUsuario.COCINA,
        )
        self.caja = crear_usuario(
            nombre_usuario='caja_cr_ux',
            contrasena='password123',
            rol=RolUsuario.CAJA,
        )
        self.mesa = crear_mesa(identificador='Mesa CR UX', capacidad=4)
        self.pizza = crear_producto(nombre='Pizza Carbonara', precio=Decimal('40.00'))

        self.p_cerrado = abrir_pedido(
            mesa_id=self.mesa.pk,
            mozo=self.mozo,
            items=[{'producto_id': self.pizza.pk, 'cantidad': 2}],
        )
        det = self.p_cerrado.detalles.first()
        iniciar_preparacion_plato(detalle_id=det.pk)
        completar_plato(detalle_id=det.pk)
        marcar_entregado(pedido_id=self.p_cerrado.pk)
        cobrar_y_cerrar(
            pedido_id=self.p_cerrado.pk,
            cajero=self.caja,
            metodo_pago=MetodoPago.TARJETA,
        )

    def test_consulta_pedidos_filtros_colapsables_popover_exportar_y_tabla_responsiva(self):
        url = reverse('pizzeria:consulta_pedidos')

        for rol_u in (self.admin, self.caja):
            self.client.force_login(rol_u)
            resp = self.client.get(url)
            html = resp.content.decode('utf-8')
            self.assertIn('<search>', html)
            self.assertIn('<details class="panel-filtros">', html)
            self.assertIn('popovertarget="menu-exportar-consulta"', html)
            self.assertIn('<div id="menu-exportar-consulta" popover="auto" class="menu-desplegable">', html)
            self.assertIn('class="tabla tabla-responsiva"', html)
            for etiqueta in (
                'N.° de pedido',
                'Mesa',
                'Mozo',
                'Estado',
                'Fecha de creación',
                'Fecha de cierre',
                'Método de pago',
                'Total',
            ):
                self.assertIn(f'data-etiqueta="{etiqueta}"', html)

        # Mozo y Cocina no ven botón Exportar ▾ (aunque haya resultados en su alcance si los hubiera)
        self.p_pend = abrir_pedido(
            mesa_id=self.mesa.pk,
            mozo=self.mozo,
            items=[{'producto_id': self.pizza.pk, 'cantidad': 1}],
        )
        for usuario in (self.mozo, self.cocina):
            self.client.force_login(usuario)
            resp_op = self.client.get(url)
            self.assertNotIn('menu-exportar-consulta', resp_op.content.decode('utf-8'))

        # Admin con 0 resultados oculta Exportar ▾ y abre <details> por filtro activo o error
        self.client.force_login(self.admin)
        resp_cero = self.client.get(url, data={'numero_pedido': 999999})
        html_cero = resp_cero.content.decode('utf-8')
        self.assertIn('<details class="panel-filtros" open>', html_cero)
        self.assertNotIn('menu-exportar-consulta', html_cero)

        resp_err = self.client.get(url, data={'fecha_inicio': '2026-02-30'})
        self.assertIn('<details class="panel-filtros" open>', resp_err.content.decode('utf-8'))

    def test_reportes_ventas_hay_filtros_activos_popover_exportar_y_tabla_responsiva(self):
        self.client.force_login(self.admin)
        url = reverse('pizzeria:reportes_ventas')

        # Carga inicial y ordenamiento/paginación sin filtros mantienen <details> cerrado
        resp_init = self.client.get(url)
        html_init = resp_init.content.decode('utf-8')
        self.assertFalse(resp_init.context['hay_filtros_activos'])
        self.assertIn('<details class="panel-filtros">', html_init)
        self.assertIn('popovertarget="menu-exportar-reporte"', html_init)
        self.assertIn('<div id="menu-exportar-reporte" popover="auto" class="menu-desplegable">', html_init)
        self.assertIn('class="tabla tabla-responsiva"', html_init)
        for etiqueta in ('Producto', 'Unidades vendidas', 'Monto recaudado'):
            self.assertIn(f'data-etiqueta="{etiqueta}"', html_init)

        resp_pag_ord = self.client.get(
            url,
            data={'pagina': '1', 'ordenar': 'monto', 'direccion': 'desc'},
        )
        self.assertFalse(resp_pag_ord.context['hay_filtros_activos'])
        self.assertIn('<details class="panel-filtros">', resp_pag_ord.content.decode('utf-8'))

        # Cualquier filtro activo (pago, fecha, mesa, mozo, producto o incluir_desactivados) abre panel
        for params in (
            {'metodo_pago': MetodoPago.TARJETA},
            {'fecha_inicio': timezone.localdate().strftime('%Y-%m-%d')},
            {'mesa': str(self.mesa.pk)},
            {'mozo': str(self.mozo.pk)},
            {'producto': str(self.pizza.pk)},
            {'incluir_desactivados': 'on'},
        ):
            resp_f = self.client.get(url, data=params)
            self.assertTrue(resp_f.context['hay_filtros_activos'], msg=f'Falló con {params}')
            self.assertIn('<details class="panel-filtros" open>', resp_f.content.decode('utf-8'))

        # 0 comandas oculta Exportar ▾ y abre <details>
        futuro = (timezone.localdate() + timedelta(days=5)).strftime('%Y-%m-%d')
        resp_vacio = self.client.get(url, data={'fecha_inicio': futuro, 'fecha_fin': futuro})
        html_vacio = resp_vacio.content.decode('utf-8')
        self.assertIn('<details class="panel-filtros" open>', html_vacio)
        self.assertNotIn('menu-exportar-reporte', html_vacio)

        # Error de fecha abre <details>
        resp_err = self.client.get(url, data={'fecha_inicio': '2026-02-30'})
        self.assertIn('<details class="panel-filtros" open>', resp_err.content.decode('utf-8'))




