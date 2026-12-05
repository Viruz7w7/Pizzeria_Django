from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.urls import NoReverseMatch, reverse

from Pizzeria_django.utilidades import normalizar_busqueda, resolver_orden

from .models import PerfilUsuario, RolUsuario

LONGITUD_MINIMA_CONTRASENA = 8

COLUMNAS_ORDEN_USUARIOS = {
    'usuario': 'username',
    'rol': 'perfil__rol',
    'estado': 'is_active',
}

RUTAS_INICIO_POR_ROL = {
    RolUsuario.ADMINISTRACION: 'cuentas:lista_usuarios',
    RolUsuario.MOZO: 'pizzeria:tablero_mozo',
    RolUsuario.COCINA: 'pizzeria:tablero_cocina',
    RolUsuario.CAJA: 'pizzeria:tablero_caja',
}


class ErrorReglaNegocio(Exception):
    """Excepción de dominio para rechazar operaciones que violan reglas de negocio."""


def _normalizar_nombre_usuario(nombre_usuario: str) -> str:
    """Limpia espacios extremos y valida que el nombre de usuario no esté vacío."""
    nombre_limpio = (nombre_usuario or '').strip()
    if not nombre_limpio:
        raise ErrorReglaNegocio('El nombre de usuario es obligatorio.')
    return nombre_limpio


def _validar_rol(rol: str) -> str:
    """Verifica que el rol pertenezca al conjunto de roles permitidos."""
    if rol not in RolUsuario.values:
        raise ErrorReglaNegocio('Debes seleccionar un rol válido.')
    return rol


def _validar_contrasena(contrasena: str) -> str:
    """Verifica que la contraseña cumpla la longitud mínima exigida."""
    if not contrasena or len(contrasena) < LONGITUD_MINIMA_CONTRASENA:
        raise ErrorReglaNegocio(
            f'La contraseña debe tener al menos {LONGITUD_MINIMA_CONTRASENA} caracteres.'
        )
    return contrasena


def _validar_unicidad_usuario(nombre_limpio: str, usuario_excluido_id: int | None = None) -> None:
    """Impide registrar nombres duplicados sin distinguir mayúsculas ni minúsculas."""
    consulta = User.objects.filter(username__iexact=nombre_limpio)
    if usuario_excluido_id is not None:
        consulta = consulta.exclude(pk=usuario_excluido_id)
    if consulta.exists():
        raise ErrorReglaNegocio('Ya existe una cuenta con ese nombre de usuario.')


def _obtener_usuario_bloqueado(usuario_id: int) -> User:
    """Obtiene un usuario con bloqueo transaccional o lanza un error de negocio legible."""
    try:
        return User.objects.select_for_update().select_related('perfil').get(pk=usuario_id)
    except User.DoesNotExist as exc:
        raise ErrorReglaNegocio('La cuenta de usuario solicitada no existe.') from exc


def _asegurar_perfil(usuario: User, rol_por_defecto: str) -> PerfilUsuario:
    """Obtiene el perfil existente del usuario o lo crea si aún no existía."""
    try:
        return usuario.perfil
    except PerfilUsuario.DoesNotExist:
        return PerfilUsuario(usuario=usuario, rol=rol_por_defecto)


def _validar_administradores_activos(
    usuario_objetivo: User,
    nuevo_activo: bool,
    nuevo_rol: str,
    actor: User | None = None,
) -> None:
    """Impide autodesactivación del administrador actual y dejar cero administradores activos."""
    if actor is not None and actor.pk == usuario_objetivo.pk and not nuevo_activo:
        raise ErrorReglaNegocio(
            'No puedes desactivar tu propia cuenta mientras mantienes la sesión abierta.'
        )

    perfil_actual = getattr(usuario_objetivo, 'perfil', None)
    era_admin_activo = (
        usuario_objetivo.is_active
        and perfil_actual is not None
        and perfil_actual.rol == RolUsuario.ADMINISTRACION
    )
    seguira_admin_activo = nuevo_activo and nuevo_rol == RolUsuario.ADMINISTRACION

    if era_admin_activo and not seguira_admin_activo:
        otros_admins = (
            PerfilUsuario.objects.filter(
                rol=RolUsuario.ADMINISTRACION,
                usuario__is_active=True,
            )
            .exclude(usuario_id=usuario_objetivo.pk)
            .count()
        )
        if otros_admins == 0:
            raise ErrorReglaNegocio(
                'Debe permanecer al menos una cuenta activa con rol Administración.'
            )


@transaction.atomic
def crear_usuario(
    *,
    nombre_usuario: str,
    contrasena: str,
    rol: str,
    activo: bool = True,
) -> User:
    """Crea una cuenta de usuario y su perfil de rol tras validar todas las reglas de RF-2."""
    nombre_limpio = _normalizar_nombre_usuario(nombre_usuario)
    _validar_unicidad_usuario(nombre_limpio)
    _validar_contrasena(contrasena)
    _validar_rol(rol)

    try:
        usuario = User.objects.create_user(
            username=nombre_limpio,
            password=contrasena,
            is_active=activo,
        )
        PerfilUsuario.objects.create(usuario=usuario, rol=rol)
    except IntegrityError as exc:
        raise ErrorReglaNegocio('Ya existe una cuenta con ese nombre de usuario.') from exc

    return usuario


@transaction.atomic
def editar_usuario(
    *,
    usuario_id: int,
    nombre_usuario: str,
    rol: str,
    activo: bool,
    actor: User | None = None,
) -> User:
    """Actualiza nombre de usuario, rol y estado activo protegiendo al último administrador."""
    usuario = _obtener_usuario_bloqueado(usuario_id)
    nombre_limpio = _normalizar_nombre_usuario(nombre_usuario)
    _validar_unicidad_usuario(nombre_limpio, usuario_excluido_id=usuario.pk)
    _validar_rol(rol)
    _validar_administradores_activos(usuario, activo, rol, actor=actor)

    usuario.username = nombre_limpio
    usuario.is_active = activo
    try:
        usuario.save(update_fields=['username', 'is_active'])
    except IntegrityError as exc:
        raise ErrorReglaNegocio('Ya existe una cuenta con ese nombre de usuario.') from exc

    perfil = _asegurar_perfil(usuario, rol)
    perfil.rol = rol
    perfil.save()
    return usuario


@transaction.atomic
def restablecer_contrasena(*, usuario_id: int, nueva_contrasena: str) -> User:
    """Restablece la contraseña de un usuario validando la longitud mínima de 8 caracteres."""
    usuario = _obtener_usuario_bloqueado(usuario_id)
    _validar_contrasena(nueva_contrasena)
    usuario.set_password(nueva_contrasena)
    usuario.save(update_fields=['password'])
    return usuario


@transaction.atomic
def cambiar_estado_usuario(
    *,
    usuario_id: int,
    activo: bool,
    actor: User | None = None,
) -> User:
    """Activa o desactiva una cuenta protegiendo la sesión propia y al último administrador."""
    usuario = _obtener_usuario_bloqueado(usuario_id)
    perfil = getattr(usuario, 'perfil', None)
    if perfil is None:
        raise ErrorReglaNegocio('El usuario no tiene un rol asignado.')

    _validar_administradores_activos(usuario, activo, perfil.rol, actor=actor)
    usuario.is_active = activo
    usuario.save(update_fields=['is_active'])
    return usuario


def obtener_ruta_inicio_por_rol(usuario: User) -> str:
    """Devuelve la URL de inicio según el rol vigente del usuario."""
    perfil = getattr(usuario, 'perfil', None)
    if perfil is None:
        return reverse('cuentas:iniciar_sesion')

    nombre_ruta = RUTAS_INICIO_POR_ROL.get(perfil.rol, 'cuentas:panel_inicio')
    try:
        return reverse(nombre_ruta)
    except NoReverseMatch:
        return reverse('cuentas:panel_inicio')


def listar_usuarios_filtrados(
    *,
    busqueda: str = '',
    rol: str = '',
    estado: str = '',
    ordenar: str = 'usuario',
    direccion: str = 'asc',
):
    """Filtra y ordena cuentas de usuario con rol asignado mediante lógica Y."""
    consulta = User.objects.select_related('perfil').filter(perfil__isnull=False)

    busqueda_limpia = normalizar_busqueda(busqueda)
    if busqueda_limpia:
        consulta = consulta.filter(username__icontains=busqueda_limpia)

    if rol:
        if rol not in RolUsuario.values:
            raise ErrorReglaNegocio('Debes seleccionar un rol válido.')
        consulta = consulta.filter(perfil__rol=rol)

    if estado:
        if estado not in ('ACTIVO', 'DESACTIVADO'):
            raise ErrorReglaNegocio('El estado de cuenta seleccionado no es válido.')
        consulta = consulta.filter(is_active=(estado == 'ACTIVO'))

    criterios_orden, orden_activo, direccion_activa = resolver_orden(
        ordenar=ordenar,
        direccion=direccion,
        columnas_validas=COLUMNAS_ORDEN_USUARIOS,
        orden_defecto=('username', 'id'),
    )
    return consulta.order_by(*criterios_orden), orden_activo, direccion_activa

