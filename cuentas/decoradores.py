from functools import wraps

from django.contrib.auth.decorators import login_required
from django.shortcuts import render


def requiere_rol(*roles_permitidos):
    """Permite el acceso solo a usuarios autenticados cuyo rol vigente esté en la lista."""

    def decorador(vista_func):
        @login_required
        @wraps(vista_func)
        def wrapper(request, *args, **kwargs):
            perfil = getattr(request.user, 'perfil', None)
            if perfil is None or perfil.rol not in roles_permitidos:
                return render(request, '403.html', status=403)
            return vista_func(request, *args, **kwargs)

        return wrapper

    return decorador
