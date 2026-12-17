from django.contrib.auth.models import User
from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse

from .forms import (
    FormularioCrearUsuario,
    FormularioEditarUsuario,
    FormularioInicioSesion,
    FormularioRestablecerContrasena,
)
from .models import PerfilUsuario, RolUsuario
from .servicios import (
    ErrorReglaNegocio,
    cambiar_estado_usuario,
    crear_usuario,
    editar_usuario,
    listar_usuarios_filtrados,
    restablecer_contrasena,
)


class PerfilUsuarioModelTests(TestCase):
    """Pruebas unitarias para el modelo PerfilUsuario y sus roles."""

    def test_crear_perfil_usuario_con_rol_valido(self):
        usuario = User.objects.create_user(username='mozo1', password='clave_segura_123')
        perfil = PerfilUsuario.objects.create(usuario=usuario, rol=RolUsuario.MOZO)

        self.assertEqual(usuario.perfil, perfil)
        self.assertEqual(perfil.rol, RolUsuario.MOZO)
        self.assertEqual(str(perfil), 'mozo1 (Mozo)')

    def test_roles_permitidos_en_text_choices(self):
        valores = {opcion for opcion, _ in RolUsuario.choices}
        self.assertEqual(valores, {'MOZO', 'COCINA', 'CAJA', 'ADMINISTRACION'})


class ServiciosCuentasTests(TestCase):
    """Pruebas de reglas de negocio para creación, edición, contraseñas y protección admin."""

    def setUp(self):
        self.admin = crear_usuario(
            nombre_usuario='admin1',
            contrasena='password123',
            rol=RolUsuario.ADMINISTRACION,
        )

    def test_crear_usuario_valido_normaliza_espacios(self):
        mozo = crear_usuario(
            nombre_usuario='  mozo_juan  ',
            contrasena='clave1234',
            rol=RolUsuario.MOZO,
        )
        self.assertEqual(mozo.username, 'mozo_juan')
        self.assertTrue(mozo.is_active)
        self.assertTrue(mozo.check_password('clave1234'))
        self.assertEqual(mozo.perfil.rol, RolUsuario.MOZO)

    def test_rechaza_usuario_duplicado_sin_distinguir_mayusculas(self):
        with self.assertRaises(ErrorReglaNegocio):
            crear_usuario(
                nombre_usuario='  ADMIN1 ',
                contrasena='password123',
                rol=RolUsuario.MOZO,
            )

    def test_rechaza_nombre_vacio_rol_invalido_y_contrasena_corta(self):
        with self.assertRaises(ErrorReglaNegocio):
            crear_usuario(
                nombre_usuario='   ',
                contrasena='password123',
                rol=RolUsuario.MOZO,
            )
        with self.assertRaises(ErrorReglaNegocio):
            crear_usuario(
                nombre_usuario='cajero1',
                contrasena='password123',
                rol='GERENTE',
            )
        with self.assertRaises(ErrorReglaNegocio):
            crear_usuario(
                nombre_usuario='cajero1',
                contrasena='1234567',
                rol=RolUsuario.CAJA,
            )

    def test_editar_usuario_cambia_nombre_rol_y_estado(self):
        cocina = crear_usuario(
            nombre_usuario='cocina1',
            contrasena='password123',
            rol=RolUsuario.COCINA,
        )
        actualizado = editar_usuario(
            usuario_id=cocina.pk,
            nombre_usuario='caja1',
            rol=RolUsuario.CAJA,
            activo=False,
            actor=self.admin,
        )
        self.assertEqual(actualizado.username, 'caja1')
        self.assertFalse(actualizado.is_active)
        self.assertEqual(actualizado.perfil.rol, RolUsuario.CAJA)

    def test_editar_usuario_rechaza_duplicado_sin_distinguir_mayusculas(self):
        cocina = crear_usuario(
            nombre_usuario='cocina1',
            contrasena='password123',
            rol=RolUsuario.COCINA,
        )
        with self.assertRaises(ErrorReglaNegocio):
            editar_usuario(
                usuario_id=cocina.pk,
                nombre_usuario='Admin1',
                rol=RolUsuario.COCINA,
                activo=True,
                actor=self.admin,
            )

    def test_restablecer_contrasena_valida_longitud_minima(self):
        cocina = crear_usuario(
            nombre_usuario='cocina1',
            contrasena='password123',
            rol=RolUsuario.COCINA,
        )
        with self.assertRaises(ErrorReglaNegocio):
            restablecer_contrasena(usuario_id=cocina.pk, nueva_contrasena='corta')

        actualizado = restablecer_contrasena(
            usuario_id=cocina.pk,
            nueva_contrasena='nueva_clave_8',
        )
        self.assertTrue(actualizado.check_password('nueva_clave_8'))

    def test_impide_autodesactivacion_y_dejar_cero_administradores_activos(self):
        with self.assertRaises(ErrorReglaNegocio):
            cambiar_estado_usuario(usuario_id=self.admin.pk, activo=False, actor=self.admin)

        with self.assertRaises(ErrorReglaNegocio):
            cambiar_estado_usuario(usuario_id=self.admin.pk, activo=False, actor=None)

        with self.assertRaises(ErrorReglaNegocio):
            editar_usuario(
                usuario_id=self.admin.pk,
                nombre_usuario='admin1',
                rol=RolUsuario.MOZO,
                activo=True,
                actor=self.admin,
            )

    def test_permite_desactivar_admin_si_queda_otro_activo_y_desactivar_todos_los_mozos(self):
        admin2 = crear_usuario(
            nombre_usuario='admin2',
            contrasena='password123',
            rol=RolUsuario.ADMINISTRACION,
        )
        mozo = crear_usuario(
            nombre_usuario='mozo1',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )

        cambiar_estado_usuario(usuario_id=mozo.pk, activo=False, actor=self.admin)
        mozo.refresh_from_db()
        self.assertFalse(mozo.is_active)

        cambiar_estado_usuario(usuario_id=admin2.pk, activo=False, actor=self.admin)
        admin2.refresh_from_db()
        self.assertFalse(admin2.is_active)


class FormulariosCuentasTests(TestCase):
    """Pruebas unitarias para los formularios en español de cuentas."""

    def test_formulario_inicio_sesion_limpia_espacios(self):
        form = FormularioInicioSesion(
            data={'nombre_usuario': '  mozo1 ', 'contrasena': 'password123'}
        )
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['nombre_usuario'], 'mozo1')

    def test_formulario_crear_usuario_valida_coincidencia_y_longitud_en_espanol(self):
        form_corto = FormularioCrearUsuario(
            data={
                'nombre_usuario': 'mozo1',
                'contrasena': '123',
                'confirmar_contrasena': '123',
                'rol': RolUsuario.MOZO,
                'activo': True,
            }
        )
        self.assertFalse(form_corto.is_valid())
        self.assertIn('al menos 8 caracteres', str(form_corto.errors))

        form_distinto = FormularioCrearUsuario(
            data={
                'nombre_usuario': 'mozo1',
                'contrasena': 'password123',
                'confirmar_contrasena': 'otra_clave1',
                'rol': RolUsuario.MOZO,
                'activo': True,
            }
        )
        self.assertFalse(form_distinto.is_valid())
        self.assertIn('no coinciden', str(form_distinto.errors))

    def test_formulario_editar_y_restablecer_validaciones(self):
        form_editar = FormularioEditarUsuario(
            data={'nombre_usuario': '   ', 'rol': 'INVALIDO', 'activo': True}
        )
        self.assertFalse(form_editar.is_valid())

        form_reset = FormularioRestablecerContrasena(
            data={
                'nueva_contrasena': 'clave_segura_9',
                'confirmar_contrasena': 'clave_segura_9',
            }
        )
        self.assertTrue(form_reset.is_valid())


class VistasYMiddlewareCuentasTests(TestCase):
    """Pruebas de integración HTTP para RF-1, RF-2, middleware y control de roles."""

    def setUp(self):
        self.admin = crear_usuario(
            nombre_usuario='admin_principal',
            contrasena='password123',
            rol=RolUsuario.ADMINISTRACION,
        )
        self.mozo = crear_usuario(
            nombre_usuario='mozo1',
            contrasena='password123',
            rol=RolUsuario.MOZO,
        )
        self.cocina = crear_usuario(
            nombre_usuario='cocina1',
            contrasena='password123',
            rol=RolUsuario.COCINA,
        )
        self.caja = crear_usuario(
            nombre_usuario='caja1',
            contrasena='password123',
            rol=RolUsuario.CAJA,
        )

    def test_anonimo_redirige_a_iniciar_sesion(self):
        respuesta = self.client.get(reverse('cuentas:lista_usuarios'))
        self.assertEqual(respuesta.status_code, 302)
        self.assertIn(reverse('cuentas:iniciar_sesion'), respuesta.url)

        respuesta_panel = self.client.get(reverse('cuentas:panel_inicio'))
        self.assertEqual(respuesta_panel.status_code, 302)
        self.assertIn(reverse('cuentas:iniciar_sesion'), respuesta_panel.url)

    def test_login_valido_e_invalido_y_cuenta_desactivada(self):
        respuesta_bad = self.client.post(
            reverse('cuentas:iniciar_sesion'),
            data={'nombre_usuario': 'mozo1', 'contrasena': 'incorrecta'},
        )
        self.assertEqual(respuesta_bad.status_code, 200)
        self.assertContains(respuesta_bad, 'Usuario o contraseña inválidos')

        inactivo = crear_usuario(
            nombre_usuario='mozo_inactivo',
            contrasena='password123',
            rol=RolUsuario.MOZO,
            activo=False,
        )
        respuesta_inactivo = self.client.post(
            reverse('cuentas:iniciar_sesion'),
            data={'nombre_usuario': inactivo.username, 'contrasena': 'password123'},
        )
        self.assertEqual(respuesta_inactivo.status_code, 200)
        self.assertContains(respuesta_inactivo, 'Usuario o contraseña inválidos')

        respuesta_ok = self.client.post(
            reverse('cuentas:iniciar_sesion'),
            data={'nombre_usuario': 'ADMIN_PRINCIPAL', 'contrasena': 'password123'},
        )
        self.assertRedirects(respuesta_ok, reverse('cuentas:lista_usuarios'))

    def test_usuario_autenticado_redirige_si_visita_login_y_cierra_sesion_por_post(self):
        self.client.force_login(self.admin)
        respuesta_login = self.client.get(reverse('cuentas:iniciar_sesion'))
        self.assertRedirects(respuesta_login, reverse('cuentas:lista_usuarios'))

        respuesta_get_logout = self.client.get(reverse('cuentas:cerrar_sesion'))
        self.assertEqual(respuesta_get_logout.status_code, 405)

        respuesta_post_logout = self.client.post(reverse('cuentas:cerrar_sesion'))
        self.assertRedirects(respuesta_post_logout, reverse('cuentas:iniciar_sesion'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_restriccion_de_roles_devuelve_403_a_mozo_cocina_y_caja(self):
        for usuario in (self.mozo, self.cocina, self.caja):
            self.client.force_login(usuario)
            respuesta = self.client.get(reverse('cuentas:lista_usuarios'))
            self.assertEqual(respuesta.status_code, 403)
            self.assertContains(respuesta, 'Acceso denegado', status_code=403)

    def test_middleware_desactiva_y_cambia_rol_de_inmediato_en_sesion_abierta(self):
        self.client.force_login(self.mozo)
        self.assertEqual(self.client.get(reverse('cuentas:panel_inicio')).status_code, 200)

        # Cambio de rol a ADMINISTRACION aplica en la siguiente petición
        editar_usuario(
            usuario_id=self.mozo.pk,
            nombre_usuario=self.mozo.username,
            rol=RolUsuario.ADMINISTRACION,
            activo=True,
            actor=self.admin,
        )
        self.assertEqual(self.client.get(reverse('cuentas:lista_usuarios')).status_code, 200)

        # Degradación de rol a COCINA vuelve a bloquear de inmediato (403)
        editar_usuario(
            usuario_id=self.mozo.pk,
            nombre_usuario=self.mozo.username,
            rol=RolUsuario.COCINA,
            activo=True,
            actor=self.admin,
        )
        self.assertEqual(self.client.get(reverse('cuentas:lista_usuarios')).status_code, 403)

        # Desactivación cierra la sesión de inmediato en la siguiente petición
        cambiar_estado_usuario(usuario_id=self.mozo.pk, activo=False, actor=self.admin)
        respuesta_desactivado = self.client.get(
            reverse('cuentas:panel_inicio'),
            follow=True,
        )
        self.assertRedirects(respuesta_desactivado, reverse('cuentas:iniciar_sesion'))
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertContains(respuesta_desactivado, 'Tu cuenta fue desactivada')

    def test_crud_usuarios_y_reset_contrasena_desde_vistas_admin(self):
        self.client.force_login(self.admin)

        # Crear usuario válido
        resp_crear = self.client.post(
            reverse('cuentas:crear_usuario'),
            data={
                'nombre_usuario': 'mozo_nuevo',
                'contrasena': 'password123',
                'confirmar_contrasena': 'password123',
                'rol': RolUsuario.MOZO,
                'activo': 'on',
            },
        )
        self.assertRedirects(resp_crear, reverse('cuentas:lista_usuarios'))
        creado = User.objects.get(username='mozo_nuevo')

        # Rechazar duplicado en creación
        resp_dup = self.client.post(
            reverse('cuentas:crear_usuario'),
            data={
                'nombre_usuario': 'MOZO_NUEVO',
                'contrasena': 'password123',
                'confirmar_contrasena': 'password123',
                'rol': RolUsuario.MOZO,
                'activo': 'on',
            },
        )
        self.assertEqual(resp_dup.status_code, 200)
        self.assertContains(resp_dup, 'Ya existe una cuenta')

        # Editar rol y estado
        resp_editar = self.client.post(
            reverse('cuentas:editar_usuario', args=[creado.pk]),
            data={
                'nombre_usuario': 'cajero_nuevo',
                'rol': RolUsuario.CAJA,
                'activo': 'on',
            },
        )
        self.assertRedirects(resp_editar, reverse('cuentas:lista_usuarios'))
        creado.refresh_from_db()
        self.assertEqual(creado.username, 'cajero_nuevo')
        self.assertEqual(creado.perfil.rol, RolUsuario.CAJA)

        # Restablecer contraseña
        resp_reset = self.client.post(
            reverse('cuentas:restablecer_contrasena', args=[creado.pk]),
            data={
                'nueva_contrasena': 'nueva_clave_8',
                'confirmar_contrasena': 'nueva_clave_8',
            },
        )
        self.assertRedirects(resp_reset, reverse('cuentas:lista_usuarios'))
        creado.refresh_from_db()
        self.assertTrue(creado.check_password('nueva_clave_8'))

        # Desactivar usuario y bloquear autodesactivación del administrador
        resp_estado = self.client.post(
            reverse('cuentas:cambiar_estado_usuario', args=[creado.pk])
        )
        self.assertRedirects(resp_estado, reverse('cuentas:lista_usuarios'))
        creado.refresh_from_db()
        self.assertFalse(creado.is_active)

        resp_autodesactivar = self.client.post(
            reverse('cuentas:cambiar_estado_usuario', args=[self.admin.pk]),
            follow=True,
        )
        self.assertContains(resp_autodesactivar, 'No puedes desactivar tu propia cuenta')
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)


class FiltrosYOrdenamientoUsuariosTests(TestCase):
    """Pruebas unitarias y HTTP para filtrado y ordenamiento dinámico en Usuarios (RF-1, RF-7)."""

    def setUp(self):
        self.admin = crear_usuario(
            nombre_usuario='admin_f',
            contrasena='password123',
            rol=RolUsuario.ADMINISTRACION,
        )
        self.mozo_ana = crear_usuario(
            nombre_usuario='ana_mozo',
            contrasena='password123',
            rol=RolUsuario.MOZO,
            activo=True,
        )
        self.mozo_luis = crear_usuario(
            nombre_usuario='luis_mozo',
            contrasena='password123',
            rol=RolUsuario.MOZO,
            activo=False,
        )
        self.cocina_beto = crear_usuario(
            nombre_usuario='beto_cocina',
            contrasena='password123',
            rol=RolUsuario.COCINA,
            activo=True,
        )

    def test_servicio_filtra_por_parcial_rol_estado_y_ordena_por_lista_blanca(self):
        # Solo espacios equivale a no filtrar
        todos, orden, direccion = listar_usuarios_filtrados(busqueda='   ')
        self.assertEqual(todos.count(), 4)
        self.assertEqual(orden, 'usuario')
        self.assertEqual(direccion, 'asc')

        # Búsqueda parcial + rol + estado combinados con Y
        coincidencias, _, _ = listar_usuarios_filtrados(
            busqueda='  MOZO ',
            rol=RolUsuario.MOZO,
            estado='ACTIVO',
        )
        self.assertEqual([u.username for u in coincidencias], ['ana_mozo'])

        inactivos, _, _ = listar_usuarios_filtrados(
            rol=RolUsuario.MOZO,
            estado='DESACTIVADO',
        )
        self.assertEqual([u.username for u in inactivos], ['luis_mozo'])

        # Ordenamiento descendente por usuario e inválido regresa a defecto
        desc, orden_ok, dir_ok = listar_usuarios_filtrados(
            ordenar='usuario',
            direccion='desc',
        )
        self.assertEqual(orden_ok, 'usuario')
        self.assertEqual(dir_ok, 'desc')
        self.assertEqual(
            [u.username for u in desc],
            ['luis_mozo', 'beto_cocina', 'ana_mozo', 'admin_f'],
        )

        defecto, orden_inv, _ = listar_usuarios_filtrados(ordenar='password')
        self.assertEqual(orden_inv, '')
        self.assertEqual(
            [u.username for u in defecto],
            ['admin_f', 'ana_mozo', 'beto_cocina', 'luis_mozo'],
        )

        with self.assertRaises(ErrorReglaNegocio):
            listar_usuarios_filtrados(rol='INEXISTENTE')
        with self.assertRaises(ErrorReglaNegocio):
            listar_usuarios_filtrados(estado='SUSPENDIDO')

    def test_vista_filtros_usuarios_conserva_criterios_ordena_y_restringe_rol(self):
        # Otros roles siguen bloqueados con 403
        self.client.force_login(self.mozo_ana)
        self.assertEqual(
            self.client.get(reverse('cuentas:lista_usuarios'), data={'busqueda': 'ana'}).status_code,
            403,
        )

        self.client.force_login(self.admin)

        # Filtrado combinado Y preserva valor y oculta los que no cumplen
        resp = self.client.get(
            reverse('cuentas:lista_usuarios'),
            data={'busqueda': 'mozo', 'rol': RolUsuario.MOZO, 'estado': 'ACTIVO'},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'ana_mozo')
        self.assertNotContains(resp, 'luis_mozo')
        self.assertNotContains(resp, 'beto_cocina')

        # Ordenamiento conservando filtro
        resp_ord = self.client.get(
            reverse('cuentas:lista_usuarios'),
            data={'rol': RolUsuario.MOZO, 'ordenar': 'usuario', 'direccion': 'desc'},
        )
        contenido = resp_ord.content.decode('utf-8')
        self.assertLess(contenido.index('luis_mozo'), contenido.index('ana_mozo'))

        # Sin coincidencias muestra mensaje informativo en español
        resp_vacio = self.client.get(
            reverse('cuentas:lista_usuarios'),
            data={'busqueda': 'inexistente_xyz'},
        )
        self.assertContains(
            resp_vacio,
            'No se encontraron usuarios que coincidan con los filtros aplicados.',
        )

        # Parámetro inválido muestra error y no filtra erróneamente
        resp_err = self.client.get(
            reverse('cuentas:lista_usuarios'),
            data={'rol': 'HACKER'},
        )
        self.assertContains(resp_err, 'Debes seleccionar un rol válido.')
        self.assertNotContains(resp_err, 'ana_mozo')


class NavegacionBaseUXTests(TestCase):
    """Pruebas de estructura base UX: salto al contenido, menú agrupado, dialog y JS local."""

    def setUp(self):
        self.admin = crear_usuario(
            nombre_usuario='admin_ux',
            contrasena='password123',
            rol=RolUsuario.ADMINISTRACION,
        )

    def test_base_usuarios_incluye_navegacion_agrupada_dialogo_y_js_local(self):
        ruta_js = finders.find('js/app.js')
        self.assertIsNotNone(ruta_js)

        self.client.force_login(self.admin)
        resp = self.client.get(reverse('cuentas:lista_usuarios'))
        self.assertEqual(resp.status_code, 200)

        html = resp.content.decode('utf-8')
        self.assertIn('<a href="#contenido-principal" class="enlace-saltar">Saltar al contenido</a>', html)
        self.assertIn('<main id="contenido-principal" tabindex="-1" class="contenedor">', html)
        self.assertIn('aria-label="Principal"', html)
        self.assertIn('aria-controls="menu-principal"', html)
        self.assertIn('aria-controls="submenu-catalogos"', html)
        self.assertIn('<script defer src="/static/js/app.js"></script>', html)

        self.assertContains(
            resp,
            (
                '<a href="/administracion/usuarios/" class="enlace-submenu" '
                'aria-current="page">Usuarios</a>'
            ),
            html=True,
        )
        self.assertIn('aria-current="true"', html)

        self.assertIn('<dialog id="dialogo-confirmacion"', html)
        self.assertIn('aria-labelledby="dialogo-titulo"', html)
        self.assertIn('aria-describedby="dialogo-mensaje"', html)
        self.assertNotIn('role="dialog"', html)
        self.assertNotIn('aria-modal', html)
        self.assertIn('autofocus', html)
        self.assertNotIn('http://', html)
        self.assertNotIn('https://', html)
        self.assertNotIn('onclick=', html)


class UsuariosUXCatalogoTests(TestCase):
    """Pruebas UX de formularios y catálogo simplificado de Usuarios (T-06)."""

    def setUp(self):
        self.admin = crear_usuario(
            nombre_usuario='admin_ux6',
            contrasena='password123',
            rol=RolUsuario.ADMINISTRACION,
        )
        self.mozo = crear_usuario(
            nombre_usuario='mozo_ux6',
            contrasena='password123',
            rol=RolUsuario.MOZO,
            activo=True,
        )
        self.inactivo = crear_usuario(
            nombre_usuario='inactivo_ux6',
            contrasena='password123',
            rol=RolUsuario.CAJA,
            activo=False,
        )

    def test_formularios_login_alta_y_reset_incluyen_atributos_ux_estandar(self):
        resp_login = self.client.get(reverse('cuentas:iniciar_sesion'))
        html_login = resp_login.content.decode('utf-8')
        self.assertIn('autocomplete="username"', html_login)
        self.assertIn('autocomplete="current-password"', html_login)
        self.assertIn('autocorrect="off"', html_login)
        self.assertIn('autocapitalize="none"', html_login)
        self.assertIn('spellcheck="false"', html_login)

        self.client.force_login(self.admin)
        resp_crear = self.client.get(reverse('cuentas:crear_usuario'))
        html_crear = resp_crear.content.decode('utf-8')
        self.assertIn('autocomplete="off"', html_crear)
        self.assertIn('autocomplete="new-password"', html_crear)
        self.assertIn('autocorrect="off"', html_crear)
        self.assertIn('autocapitalize="none"', html_crear)

        resp_reset = self.client.get(
            reverse('cuentas:restablecer_contrasena', args=[self.mozo.pk])
        )
        self.assertContains(resp_reset, 'autocomplete="new-password"')

    def test_lista_usuarios_filtros_colapsables_popover_y_confirmacion(self):
        self.client.force_login(self.admin)
        url = reverse('cuentas:lista_usuarios')

        # Carga inicial: panel cerrado, tabla responsiva, Editar visible, Opciones popover y data-confirmar
        resp_init = self.client.get(url)
        self.assertEqual(resp_init.status_code, 200)
        html = resp_init.content.decode('utf-8')
        self.assertIn('<search>', html)
        self.assertIn('<details class="panel-filtros">', html)
        self.assertIn('class="tabla tabla-responsiva"', html)
        self.assertIn('tabindex="0" role="region"', html)
        for etiqueta in ('Usuario', 'Rol', 'Estado', 'Acciones'):
            self.assertIn(f'data-etiqueta="{etiqueta}"', html)
        self.assertIn(f'popovertarget="opciones-usuario-{self.mozo.pk}"', html)
        self.assertIn(f'<div id="opciones-usuario-{self.mozo.pk}" popover="auto" class="menu-desplegable">', html)
        self.assertIn('data-confirmar-titulo="Desactivar usuario"', html)

        # Filtro activo o inválido abre automáticamente <details>
        resp_filtro = self.client.get(url, data={'rol': RolUsuario.MOZO})
        self.assertIn('<details class="panel-filtros" open>', resp_filtro.content.decode('utf-8'))

        resp_err = self.client.get(url, data={'rol': 'INVALIDO'})
        self.assertIn('<details class="panel-filtros" open>', resp_err.content.decode('utf-8'))


