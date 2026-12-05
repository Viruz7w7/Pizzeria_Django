from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .decoradores import requiere_rol
from .forms import (
    FormularioCrearUsuario,
    FormularioEditarUsuario,
    FormularioFiltroUsuarios,
    FormularioInicioSesion,
    FormularioRestablecerContrasena,
)
from .models import RolUsuario
from .servicios import (
    ErrorReglaNegocio,
    cambiar_estado_usuario,
    crear_usuario,
    editar_usuario,
    listar_usuarios_filtrados,
    obtener_ruta_inicio_por_rol,
    restablecer_contrasena,
)


def inicio(request):
    """Redirige al inicio de sesión o a la pantalla principal del rol autenticado."""
    if request.user.is_authenticated:
        return redirect(obtener_ruta_inicio_por_rol(request.user))
    return redirect('cuentas:iniciar_sesion')


def iniciar_sesion(request):
    """Autentica al usuario por nombre y contraseña o redirige si ya tiene sesión activa."""
    if request.user.is_authenticated:
        return redirect(obtener_ruta_inicio_por_rol(request.user))

    formulario = FormularioInicioSesion(request.POST or None)
    if request.method == 'POST' and formulario.is_valid():
        nombre_ingresado = formulario.cleaned_data['nombre_usuario']
        contrasena = formulario.cleaned_data['contrasena']

        candidato = User.objects.filter(username__iexact=nombre_ingresado).first()
        nombre_real = candidato.username if candidato else nombre_ingresado
        usuario = authenticate(request, username=nombre_real, password=contrasena)

        if usuario is not None and hasattr(usuario, 'perfil'):
            login(request, usuario)
            destino_next = request.POST.get('next') or request.GET.get('next')
            if destino_next and url_has_allowed_host_and_scheme(
                destino_next,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(destino_next)
            return redirect(obtener_ruta_inicio_por_rol(usuario))

        formulario.add_error(
            None,
            'Usuario o contraseña inválidos, o la cuenta se encuentra desactivada.',
        )

    return render(
        request,
        'cuentas/iniciar_sesion.html',
        {
            'formulario': formulario,
            'next': request.GET.get('next', ''),
        },
    )


@login_required
@require_POST
def cerrar_sesion(request):
    """Cierra voluntariamente la sesión activa del usuario."""
    logout(request)
    messages.info(request, 'Has cerrado sesión correctamente.')
    return redirect('cuentas:iniciar_sesion')


@login_required
def panel_inicio(request):
    """Vista de bienvenida según rol mientras los tableros operativos están en construcción."""
    return render(request, 'cuentas/panel_inicio.html')


@requiere_rol(RolUsuario.ADMINISTRACION)
def lista_usuarios(request):
    """Lista, filtra y ordena dinámicamente las cuentas con perfil para Administración."""
    ordenar = request.GET.get('ordenar', 'usuario')
    direccion = request.GET.get('direccion', 'asc')
    formulario = FormularioFiltroUsuarios(request.GET or None)
    hay_filtros_activos = False
    orden_activo = 'usuario'
    direccion_activa = 'asc'

    if request.GET:
        if formulario.is_valid():
            datos = formulario.cleaned_data
            hay_filtros_activos = any(
                (datos.get('busqueda'), datos.get('rol'), datos.get('estado'))
            )
            try:
                usuarios, orden_activo, direccion_activa = listar_usuarios_filtrados(
                    busqueda=datos.get('busqueda', ''),
                    rol=datos.get('rol', ''),
                    estado=datos.get('estado', ''),
                    ordenar=ordenar,
                    direccion=direccion,
                )
            except ErrorReglaNegocio as error:
                formulario.add_error(None, str(error))
                usuarios = User.objects.none()
        else:
            usuarios = User.objects.none()
    else:
        usuarios, orden_activo, direccion_activa = listar_usuarios_filtrados(
            ordenar=ordenar,
            direccion=direccion,
        )

    return render(
        request,
        'cuentas/usuarios/lista.html',
        {
            'usuarios': usuarios,
            'formulario': formulario,
            'hay_filtros_activos': hay_filtros_activos,
            'orden_actual': orden_activo or 'usuario',
            'direccion_actual': direccion_activa,
        },
    )


@requiere_rol(RolUsuario.ADMINISTRACION)
def crear_usuario_vista(request):
    """Registra una nueva cuenta de usuario y su rol."""
    formulario = FormularioCrearUsuario(request.POST or None)
    if request.method == 'POST' and formulario.is_valid():
        datos = formulario.cleaned_data
        try:
            usuario = crear_usuario(
                nombre_usuario=datos['nombre_usuario'],
                contrasena=datos['contrasena'],
                rol=datos['rol'],
                activo=datos['activo'],
            )
        except ErrorReglaNegocio as error:
            formulario.add_error(None, str(error))
        else:
            messages.success(request, f'Usuario "{usuario.username}" creado correctamente.')
            return redirect('cuentas:lista_usuarios')

    return render(
        request,
        'cuentas/usuarios/formulario.html',
        {
            'formulario': formulario,
            'titulo': 'Nuevo usuario',
            'texto_boton': 'Crear usuario',
        },
    )


@requiere_rol(RolUsuario.ADMINISTRACION)
def editar_usuario_vista(request, usuario_id):
    """Edita el nombre de usuario, rol y estado activo de una cuenta existente."""
    usuario_objetivo = get_object_or_404(
        User.objects.select_related('perfil'),
        pk=usuario_id,
        perfil__isnull=False,
    )
    datos_iniciales = {
        'nombre_usuario': usuario_objetivo.username,
        'rol': usuario_objetivo.perfil.rol,
        'activo': usuario_objetivo.is_active,
    }
    formulario = FormularioEditarUsuario(request.POST or None, initial=datos_iniciales)
    if request.method == 'POST' and formulario.is_valid():
        datos = formulario.cleaned_data
        try:
            usuario_actualizado = editar_usuario(
                usuario_id=usuario_objetivo.pk,
                nombre_usuario=datos['nombre_usuario'],
                rol=datos['rol'],
                activo=datos['activo'],
                actor=request.user,
            )
        except ErrorReglaNegocio as error:
            formulario.add_error(None, str(error))
        else:
            messages.success(
                request,
                f'Usuario "{usuario_actualizado.username}" actualizado correctamente.',
            )
            return redirect('cuentas:lista_usuarios')

    return render(
        request,
        'cuentas/usuarios/formulario.html',
        {
            'formulario': formulario,
            'titulo': f'Editar usuario: {usuario_objetivo.username}',
            'texto_boton': 'Guardar cambios',
            'usuario_objetivo': usuario_objetivo,
        },
    )


@requiere_rol(RolUsuario.ADMINISTRACION)
def restablecer_contrasena_vista(request, usuario_id):
    """Permite a Administración restablecer la contraseña de una cuenta existente."""
    usuario_objetivo = get_object_or_404(
        User.objects.select_related('perfil'),
        pk=usuario_id,
        perfil__isnull=False,
    )
    formulario = FormularioRestablecerContrasena(request.POST or None)
    if request.method == 'POST' and formulario.is_valid():
        try:
            restablecer_contrasena(
                usuario_id=usuario_objetivo.pk,
                nueva_contrasena=formulario.cleaned_data['nueva_contrasena'],
            )
        except ErrorReglaNegocio as error:
            formulario.add_error(None, str(error))
        else:
            messages.success(
                request,
                f'Contraseña de "{usuario_objetivo.username}" restablecida correctamente.',
            )
            return redirect('cuentas:lista_usuarios')

    return render(
        request,
        'cuentas/usuarios/restablecer_contrasena.html',
        {
            'formulario': formulario,
            'usuario_objetivo': usuario_objetivo,
        },
    )


@requiere_rol(RolUsuario.ADMINISTRACION)
@require_POST
def cambiar_estado_usuario_vista(request, usuario_id):
    """Activa o desactiva una cuenta de usuario desde Administración."""
    usuario_objetivo = get_object_or_404(
        User.objects.select_related('perfil'),
        pk=usuario_id,
        perfil__isnull=False,
    )
    try:
        actualizado = cambiar_estado_usuario(
            usuario_id=usuario_objetivo.pk,
            activo=not usuario_objetivo.is_active,
            actor=request.user,
        )
    except ErrorReglaNegocio as error:
        messages.error(request, str(error))
    else:
        estado_texto = 'activada' if actualizado.is_active else 'desactivada'
        messages.success(
            request,
            f'La cuenta "{actualizado.username}" fue {estado_texto} correctamente.',
        )
    return redirect('cuentas:lista_usuarios')
