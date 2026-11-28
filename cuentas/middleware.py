from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.models import User
from django.shortcuts import redirect

from .models import RolUsuario


class VerificarSesionActivaMiddleware:
    """Verifica en cada petición que el usuario con sesión abierta siga activo y con rol válido."""

    def __init__(self, get_response):
        self.get_response = get_response

    def _cerrar_sesion_invalida(self, request):
        """Limpia la sesión inválida y redirige al inicio de sesión con aviso en español."""
        logout(request)
        messages.error(
            request,
            'Tu cuenta fue desactivada o no cuenta con un rol válido. Inicia sesión nuevamente.',
        )
        return redirect('cuentas:iniciar_sesion')

    def __call__(self, request):
        if request.user.is_authenticated:
            usuario_bd = (
                User.objects.select_related('perfil')
                .filter(pk=request.user.pk)
                .first()
            )
            perfil = getattr(usuario_bd, 'perfil', None) if usuario_bd else None
            rol_valido = perfil is not None and perfil.rol in RolUsuario.values

            if usuario_bd is None or not usuario_bd.is_active or not rol_valido:
                return self._cerrar_sesion_invalida(request)

            # Mantiene el usuario y su perfil sincronizados con la base de datos en esta petición
            request.user = usuario_bd
        elif '_auth_user_id' in request.session:
            # Si Django rechazó la sesión porque la cuenta fue desactivada, limpia sesión y avisa
            return self._cerrar_sesion_invalida(request)

        return self.get_response(request)
