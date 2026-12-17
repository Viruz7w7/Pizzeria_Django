import csv
import io
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.contrib.staticfiles import finders
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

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

    def test_flujo_completo_filtros_consulta_multirrol_desactivados_y_exportacion(self):
        # 1. Administración inicia sesión y crea personal, mesas y carta vía HTTP
        self.client.force_login(self.admin)
        for username, rol in (
            ('mozo_uno', RolUsuario.MOZO),
            ('mozo_dos', RolUsuario.MOZO),
            ('cocina_e2', RolUsuario.COCINA),
            ('caja_e2', RolUsuario.CAJA),
        ):
            self.client.post(
                reverse('cuentas:crear_usuario'),
                data={
                    'nombre_usuario': username,
                    'contrasena': 'password123',
                    'confirmar_contrasena': 'password123',
                    'rol': rol,
                    'activo': 'on',
                },
            )

        # Filtrar y ordenar catálogos (Usuarios, Mesas, Carta)
        resp_usuarios = self.client.get(
            reverse('cuentas:lista_usuarios'),
            data={'busqueda': 'mozo', 'rol': RolUsuario.MOZO, 'estado': 'ACTIVO', 'ordenar': 'usuario', 'direccion': 'desc'},
        )
        html_u = resp_usuarios.content.decode('utf-8')
        self.assertLess(html_u.index('mozo_uno'), html_u.index('mozo_dos'))

        for ident, cap in (('Mesa E2A', 4), ('Mesa E2B', 2), ('Mesa E2 Histórica', 6)):
            self.client.post(reverse('pizzeria:crear_mesa'), data={'identificador': ident, 'capacidad': cap})

        resp_mesas = self.client.get(
            reverse('pizzeria:lista_mesas'),
            data={'busqueda': '  mesa  ', 'capacidad_min': '4', 'ordenar': 'capacidad', 'direccion': 'desc'},
        )
        self.assertContains(resp_mesas, '<td data-etiqueta="Identificador">Mesa E2 Histórica</td>')
        self.assertContains(resp_mesas, '<td data-etiqueta="Identificador">Mesa E2A</td>')
        self.assertNotContains(resp_mesas, '<td data-etiqueta="Identificador">Mesa E2B</td>')

        productos_def = [
            ('Pizza Española', '38.00'),
            ('Limonada', '10.00'),
            ('=Promo+E2E', '12.00'),
        ] + [(f'Plato Extra {i:02d}', '15.00') for i in range(1, 10)]
        for nombre, precio in productos_def:
            self.client.post(
                reverse('pizzeria:crear_producto'),
                data={'nombre': nombre, 'precio': precio, 'activo': 'on'},
            )

        resp_carta = self.client.get(
            reverse('pizzeria:lista_carta'),
            data={'busqueda': 'ESPAÑOLA', 'precio_min': '35.00'},
        )
        self.assertContains(resp_carta, '<td data-etiqueta="Producto">Pizza Española</td>')
        self.assertNotContains(resp_carta, '<td data-etiqueta="Producto">Limonada</td>')

        mesa_a = Mesa.objects.get(identificador='Mesa E2A')
        mesa_b = Mesa.objects.get(identificador='Mesa E2B')
        mesa_hist = Mesa.objects.get(identificador='Mesa E2 Histórica')
        mozo_1 = User.objects.get(username='mozo_uno')
        pizza = Producto.objects.get(nombre='Pizza Española')
        limonada = Producto.objects.get(nombre='Limonada')
        promo = Producto.objects.get(nombre='=Promo+E2E')
        extras = [Producto.objects.get(nombre=f'Plato Extra {i:02d}') for i in range(1, 10)]

        # Clientes por rol
        cli_m1, cli_m2, cli_coc, cli_caj = Client(), Client(), Client(), Client()
        for cli, user in (
            (cli_m1, 'mozo_uno'),
            (cli_m2, 'mozo_dos'),
            (cli_coc, 'cocina_e2'),
            (cli_caj, 'caja_e2'),
        ):
            cli.post(
                reverse('cuentas:iniciar_sesion'),
                data={'nombre_usuario': user, 'contrasena': 'password123'},
            )

        def cerrar_via_http(cli_mozo, mesa_obj, cant_dict, metodo_pago):
            cli_mozo.post(reverse('pizzeria:abrir_pedido', args=[mesa_obj.pk]), data=cant_dict)
            ped = Pedido.objects.filter(mesa=mesa_obj).order_by('id').last()
            for det in ped.detalles.all():
                cli_coc.post(
                    reverse('pizzeria:avanzar_plato_cocina', args=[det.pk]),
                    data={'estado_esperado': EstadoDetalle.NO_PREPARADO},
                )
                cli_coc.post(
                    reverse('pizzeria:avanzar_plato_cocina', args=[det.pk]),
                    data={'estado_esperado': EstadoDetalle.EN_PREPARACION},
                )
            cli_mozo.post(reverse('pizzeria:marcar_entregado', args=[ped.pk]))
            cli_caj.post(
                reverse('pizzeria:cobrar_pedido', args=[ped.pk]),
                data={'metodo_pago': metodo_pago},
            )
            return ped

        # 2. Pedido 1 mixto en Mesa Histórica con TARJETA (2x Pizza = 76.00 + 1x Limonada = 10.00 -> 86.00)
        p_mixto = cerrar_via_http(
            cli_m1,
            mesa_hist,
            {f'cantidad_{pizza.pk}': '2', f'cantidad_{limonada.pk}': '1'},
            MetodoPago.TARJETA,
        )

        # Pedidos 2..10 cerrados en Mesa A cubriendo los 9 platos extra + promo (= 12 productos totales vendidos)
        for ex in extras:
            cerrar_via_http(
                cli_m1,
                mesa_a,
                {f'cantidad_{ex.pk}': '1', f'cantidad_{promo.pk}': '1'},
                MetodoPago.EFECTIVO,
            )

        # Pedido 11 PENDIENTE (mozo_dos en Mesa B) y Pedido 12 ANULADO (mozo_uno en Mesa A)
        cli_m2.post(reverse('pizzeria:abrir_pedido', args=[mesa_b.pk]), data={f'cantidad_{pizza.pk}': '1'})
        p_pend = Pedido.objects.filter(mesa=mesa_b).order_by('id').last()
        cli_m1.post(reverse('pizzeria:abrir_pedido', args=[mesa_a.pk]), data={f'cantidad_{limonada.pk}': '1'})
        p_anul = Pedido.objects.filter(mesa=mesa_a).order_by('id').last()
        cli_m1.post(reverse('pizzeria:anular_pedido', args=[p_anul.pk]))

        # 3. Administración desactiva mesa_hist, promo y mozo_1 conservando historial
        self.client.post(reverse('pizzeria:retirar_mesa', args=[mesa_hist.pk]))
        self.client.post(reverse('pizzeria:retirar_producto', args=[promo.pk]))
        self.client.post(reverse('cuentas:cambiar_estado_usuario', args=[mozo_1.pk]))

        # 4. Consulta multi-rol: Mozo 2 solo ve su pendiente; Cocina solo Pendiente; Caja solo Cerrados
        url_cons = reverse('pizzeria:consulta_pedidos')
        resp_m2 = cli_m2.get(url_cons)
        self.assertContains(resp_m2, f'<td data-etiqueta="N.° de pedido">#{p_pend.pk}</td>')
        self.assertNotContains(resp_m2, f'<td data-etiqueta="N.° de pedido">#{p_mixto.pk}</td>')
        self.assertNotContains(resp_m2, 'Exportar CSV')
        self.assertContains(
            cli_m2.get(url_cons, data={'numero_pedido': p_mixto.pk}),
            'dentro de tu alcance',
        )
        self.assertEqual(
            cli_m2.get(reverse('pizzeria:exportar_consulta_pedidos'), data={'formato': 'csv'}).status_code,
            403,
        )

        resp_coc = cli_coc.get(url_cons)
        self.assertContains(resp_coc, f'<td data-etiqueta="N.° de pedido">#{p_pend.pk}</td>')
        self.assertNotContains(resp_coc, f'<td data-etiqueta="N.° de pedido">#{p_anul.pk}</td>')
        self.assertContains(
            cli_coc.get(url_cons, data={'estado': EstadoPedido.CERRADO}),
            'no está permitido para tu rol',
        )
        self.assertEqual(
            cli_coc.get(reverse('pizzeria:exportar_consulta_pedidos'), data={'formato': 'csv'}).status_code,
            403,
        )

        # Caja exporta CSV y solo incluye los 10 cerrados
        resp_caj_csv = cli_caj.get(
            reverse('pizzeria:exportar_consulta_pedidos'),
            data={'formato': 'csv'},
        )
        self.assertEqual(resp_caj_csv.status_code, 200)
        filas_caja = list(csv.reader(io.StringIO(resp_caj_csv.content.decode('utf-8-sig'))))
        self.assertEqual(len(filas_caja), 11)  # cabecera + 10 cerrados

        # 5. Administración consulta, pagina (10/pág), ordena, usa RF-6 y exporta los 12 pedidos en CSV/Excel/PDF
        resp_adm_p1 = self.client.get(url_cons)
        self.assertContains(resp_adm_p1, 'Página 1 de 2')
        self.assertContains(resp_adm_p1, '12 registros en total')
        resp_adm_p2 = self.client.get(url_cons, data={'pagina': 2})
        self.assertContains(resp_adm_p2, f'<td data-etiqueta="N.° de pedido">#{p_mixto.pk}</td>')

        # Al desmarcar incluir_desactivados teniendo mesa_hist seleccionada -> limpia automáticamente con aviso
        resp_limp = self.client.get(url_cons, data={'mesa': mesa_hist.pk, 'mozo': mozo_1.pk})
        self.assertContains(resp_limp, 'Se limpió el filtro de mesa')
        self.assertContains(resp_limp, 'Se limpió el filtro de mozo')

        for fmt, tipo in (
            ('csv', 'text/csv'),
            ('excel', 'spreadsheetml'),
            ('pdf', 'application/pdf'),
        ):
            r_exp = self.client.get(
                reverse('pizzeria:exportar_consulta_pedidos'),
                data={'formato': fmt, 'ordenar': 'total', 'direccion': 'desc'},
            )
            self.assertEqual(r_exp.status_code, 200)
            self.assertIn(tipo, r_exp['Content-Type'])
            if fmt == 'excel':
                wb_cons = load_workbook(io.BytesIO(r_exp.content))
                self.assertEqual(wb_cons.active.max_row, 13)  # cabecera + 12 pedidos
            elif fmt == 'pdf':
                self.assertTrue(r_exp.content.startswith(b'%PDF-'))

        # 6. Reporte de ventas ampliado: paginación (10/pág), producto aislado S/ 76,00, RF-6 y exportaciones
        url_rep = reverse('pizzeria:reportes_ventas')
        self.assertContains(self.client.get(url_rep), 'Página 1 de 2')
        resp_rep_prod = self.client.get(
            url_rep,
            data={
                'metodo_pago': MetodoPago.TARJETA,
                'mesa': mesa_hist.pk,
                'mozo': mozo_1.pk,
                'producto': pizza.pk,
                'incluir_desactivados': 'on',
            },
        )
        self.assertContains(resp_rep_prod, 'Nota aclaratoria')
        self.assertContains(resp_rep_prod, 'S/ 76,00')
        self.assertNotContains(resp_rep_prod, 'S/ 86,00')

        # Excel completo de reporte con todos los 12 productos y neutralización '=Promo+E2E
        resp_rep_xlsx = self.client.get(
            reverse('pizzeria:exportar_reporte_ventas'),
            data={'formato': 'excel', 'ordenar': 'producto', 'direccion': 'asc'},
        )
        self.assertEqual(resp_rep_xlsx.status_code, 200)
        wb_rep = load_workbook(io.BytesIO(resp_rep_xlsx.content))
        planos_rep = [
            str(celda)
            for fila in wb_rep.active.iter_rows(values_only=True)
            for celda in fila
            if celda is not None
        ]
        self.assertIn("'=Promo+E2E", planos_rep)
        self.assertIn('Pizza Española', planos_rep)

        resp_rep_csv = self.client.get(reverse('pizzeria:exportar_reporte_ventas'), data={'formato': 'csv'})
        self.assertTrue(resp_rep_csv.content.startswith(b'\xef\xbb\xbf'))
        resp_rep_pdf = self.client.get(reverse('pizzeria:exportar_reporte_ventas'), data={'formato': 'pdf'})
        self.assertTrue(resp_rep_pdf.content.startswith(b'%PDF-'))

        # Bloqueo cuando arroja 0 resultados
        futuro = (timezone.localdate() + timedelta(days=15)).strftime('%Y-%m-%d')
        resp_cero_exp = self.client.get(
            reverse('pizzeria:exportar_reporte_ventas'),
            data={'fecha_inicio': futuro, 'fecha_fin': futuro, 'formato': 'csv'},
            follow=True,
        )
        self.assertNotIn('Content-Disposition', resp_cero_exp)
        self.assertContains(resp_cero_exp, 'No existen resultados para exportar con los filtros aplicados.')

    def test_flujo_completo_ux_responsiva_multirrol_003(self):
        self.assertIsNotNone(finders.find('css/estilos.css'))
        self.assertIsNotNone(finders.find('js/app.js'))

        def assert_html_ux_limpio(html: str):
            self.assertIn('<script defer src="/static/js/app.js"></script>', html)
            self.assertIn('<dialog id="dialogo-confirmacion"', html)
            self.assertNotIn('http://', html)
            self.assertNotIn('https://', html)
            self.assertNotIn('onclick=', html)

        # 1. Administración: navegación agrupada Catálogos ▾, filtros colapsables y Opciones popover
        self.client.force_login(self.admin)
        for url_adm, texto_sub in (
            (reverse('cuentas:lista_usuarios'), 'Usuarios'),
            (reverse('pizzeria:lista_mesas'), 'Mesas'),
            (reverse('pizzeria:lista_carta'), 'Carta'),
        ):
            resp_cat = self.client.get(url_adm)
            self.assertEqual(resp_cat.status_code, 200)
            html_cat = resp_cat.content.decode('utf-8')
            assert_html_ux_limpio(html_cat)
            self.assertIn('aria-current="true"', html_cat)
            self.assertContains(
                resp_cat,
                f'<a href="{url_adm}" class="enlace-submenu" aria-current="page">{texto_sub}</a>',
                html=True,
            )
            self.assertIn('<details class="panel-filtros">', html_cat)
            self.assertIn('class="tabla tabla-responsiva"', html_cat)

        for username, rol in (
            ('mozo_ux_e2e', RolUsuario.MOZO),
            ('cocina_ux_e2e', RolUsuario.COCINA),
            ('caja_ux_e2e', RolUsuario.CAJA),
        ):
            self.client.post(
                reverse('cuentas:crear_usuario'),
                data={
                    'nombre_usuario': username,
                    'contrasena': 'password123',
                    'confirmar_contrasena': 'password123',
                    'rol': rol,
                    'activo': 'on',
                },
            )
        self.client.post(
            reverse('pizzeria:crear_mesa'),
            data={'identificador': 'Mesa UX E2E', 'capacidad': 4},
        )
        self.client.post(
            reverse('pizzeria:crear_producto'),
            data={'nombre': 'Pizza Cuatro Estaciones', 'precio': '36.00', 'activo': 'on'},
        )
        self.client.post(
            reverse('pizzeria:crear_producto'),
            data={'nombre': 'Gaseosa Personal', 'precio': '8.00', 'activo': 'on'},
        )

        # Verifica popover Opciones ▾ y confirmaciones en catálogos poblados
        html_u = self.client.get(reverse('cuentas:lista_usuarios')).content.decode('utf-8')
        self.assertIn('popover="auto" class="menu-desplegable"', html_u)
        self.assertIn('data-confirmar-titulo="Desactivar usuario"', html_u)

        mesa = Mesa.objects.get(identificador='Mesa UX E2E')
        pizza = Producto.objects.get(nombre='Pizza Cuatro Estaciones')
        gaseosa = Producto.objects.get(nombre='Gaseosa Personal')

        cli_mozo, cli_cocina, cli_caja = Client(), Client(), Client()
        for cli, username in (
            (cli_mozo, 'mozo_ux_e2e'),
            (cli_cocina, 'cocina_ux_e2e'),
            (cli_caja, 'caja_ux_e2e'),
        ):
            cli.post(
                reverse('cuentas:iniciar_sesion'),
                data={'nombre_usuario': username, 'contrasena': 'password123'},
            )

        # 2. Mozo: tablero diferenciado, abrir pedido con buscador/subtotal/-/+ y detalle con confirmación
        resp_m_tab = cli_mozo.get(reverse('pizzeria:tablero_mozo'))
        html_m_tab = resp_m_tab.content.decode('utf-8')
        assert_html_ux_limpio(html_m_tab)
        self.assertIn('tarjeta-mesa-libre', html_m_tab)
        self.assertContains(
            resp_m_tab,
            '<a href="/mozo/mesas/" class="enlace-nav" aria-current="page">Mesas y Pedidos</a>',
            html=True,
        )

        resp_abrir_get = cli_mozo.get(reverse('pizzeria:abrir_pedido', args=[mesa.pk]))
        html_abrir = resp_abrir_get.content.decode('utf-8')
        self.assertIn('<search class="barra-busqueda-platos">', html_abrir)
        self.assertIn('role="status" aria-live="polite" data-resumen-pedido', html_abrir)
        self.assertIn('class="control-cantidad"', html_abrir)

        cli_mozo.post(
            reverse('pizzeria:abrir_pedido', args=[mesa.pk]),
            data={f'cantidad_{pizza.pk}': '1', f'cantidad_{gaseosa.pk}': '2'},
        )
        pedido = Pedido.objects.get(mesa=mesa)
        d_pizza = pedido.detalles.get(producto=pizza)
        d_gaseosa = pedido.detalles.get(producto=gaseosa)

        resp_det = cli_mozo.get(reverse('pizzeria:detalle_pedido', args=[pedido.pk]))
        html_det = resp_det.content.decode('utf-8')
        self.assertIn('<details class="panel-secundario">', html_det)
        self.assertIn('data-confirmar-titulo="Quitar plato"', html_det)
        self.assertIn('data-confirmar-titulo="Anular pedido"', html_det)
        self.assertLess(html_det.index('Agregar platos al pedido'), html_det.index('Anular pedido'))

        cli_mozo.post(
            reverse('pizzeria:editar_cantidad_plato', args=[pedido.pk, d_gaseosa.pk]),
            data={'cantidad': '1'},
        )
        self.assertIn('S/ 44,00', cli_mozo.get(reverse('pizzeria:tablero_mozo')).content.decode('utf-8'))

        # 3. Cocina: rejilla sin tabla comprimida ni scroll horizontal y avance completo
        resp_coc = cli_cocina.get(reverse('pizzeria:tablero_cocina'))
        html_coc = resp_coc.content.decode('utf-8')
        assert_html_ux_limpio(html_coc)
        self.assertNotIn('<table', html_coc)
        self.assertIn('class="rejilla-cocina"', html_coc)
        self.assertIn('class="lista-platos-cocina"', html_coc)
        for detalle in (d_pizza, d_gaseosa):
            cli_cocina.post(
                reverse('pizzeria:avanzar_plato_cocina', args=[detalle.pk]),
                data={'estado_esperado': EstadoDetalle.NO_PREPARADO},
            )
            cli_cocina.post(
                reverse('pizzeria:avanzar_plato_cocina', args=[detalle.pk]),
                data={'estado_esperado': EstadoDetalle.EN_PREPARACION},
            )

        # 4. Mozo: "Marcar como entregado" destacado arriba antes de la tabla
        resp_det_comp = cli_mozo.get(reverse('pizzeria:detalle_pedido', args=[pedido.pk]))
        html_det_comp = resp_det_comp.content.decode('utf-8')
        self.assertIn('Marcar como entregado', html_det_comp)
        self.assertLess(html_det_comp.index('Marcar como entregado'), html_det_comp.index('Platos de la comanda'))
        cli_mozo.post(reverse('pizzeria:marcar_entregado', args=[pedido.pk]))

        # 5. Caja: tablero responsivo y cobro en 2 columnas con tarjetas radio
        resp_caj_tab = cli_caja.get(reverse('pizzeria:tablero_caja'))
        self.assertIn('class="tabla tabla-responsiva"', resp_caj_tab.content.decode('utf-8'))

        resp_cobro_get = cli_caja.get(reverse('pizzeria:cobrar_pedido', args=[pedido.pk]))
        html_cobro = resp_cobro_get.content.decode('utf-8')
        assert_html_ux_limpio(html_cobro)
        self.assertIn('class="rejilla-cobro"', html_cobro)
        self.assertIn('class="total-cobro-destacado"', html_cobro)
        self.assertEqual(html_cobro.count('class="opcion-pago-tarjeta"'), 4)
        self.assertNotIn('<select name="metodo_pago"', html_cobro)
        cli_caja.post(
            reverse('pizzeria:cobrar_pedido', args=[pedido.pk]),
            data={'metodo_pago': MetodoPago.EFECTIVO},
        )
        pedido.refresh_from_db()
        mesa.refresh_from_db()
        self.assertEqual(pedido.estado, EstadoPedido.CERRADO)
        self.assertEqual(mesa.estado_operativo, EstadoMesa.LIBRE)

        # 6. Consultas y Reportes: <details>, Exportar ▾ en popover y hay_filtros_activos
        resp_cons = self.client.get(reverse('pizzeria:consulta_pedidos'))
        html_cons = resp_cons.content.decode('utf-8')
        self.assertIn('<details class="panel-filtros">', html_cons)
        self.assertIn('popovertarget="menu-exportar-consulta"', html_cons)
        self.assertIn('class="tabla tabla-responsiva"', html_cons)

        resp_rep_init = self.client.get(reverse('pizzeria:reportes_ventas'))
        self.assertFalse(resp_rep_init.context['hay_filtros_activos'])
        html_rep = resp_rep_init.content.decode('utf-8')
        self.assertIn('<details class="panel-filtros">', html_rep)
        self.assertIn('popovertarget="menu-exportar-reporte"', html_rep)

        resp_rep_fil = self.client.get(
            reverse('pizzeria:reportes_ventas'),
            data={'metodo_pago': MetodoPago.EFECTIVO},
        )
        self.assertTrue(resp_rep_fil.context['hay_filtros_activos'])
        self.assertIn('<details class="panel-filtros" open>', resp_rep_fil.content.decode('utf-8'))

        futuro_e2e = (timezone.localdate() + timedelta(days=20)).strftime('%Y-%m-%d')
        resp_rep_vacio = self.client.get(
            reverse('pizzeria:reportes_ventas'),
            data={'fecha_inicio': futuro_e2e, 'fecha_fin': futuro_e2e},
        )
        self.assertNotIn('menu-exportar-reporte', resp_rep_vacio.content.decode('utf-8'))
