from django.urls import path

from . import views

app_name = 'cuentas'

urlpatterns = [
    path('', views.inicio, name='inicio'),
    path('iniciar-sesion/', views.iniciar_sesion, name='iniciar_sesion'),
    path('cerrar-sesion/', views.cerrar_sesion, name='cerrar_sesion'),
    path('panel/', views.panel_inicio, name='panel_inicio'),
    path('administracion/usuarios/', views.lista_usuarios, name='lista_usuarios'),
    path('administracion/usuarios/nuevo/', views.crear_usuario_vista, name='crear_usuario'),
    path(
        'administracion/usuarios/<int:usuario_id>/editar/',
        views.editar_usuario_vista,
        name='editar_usuario',
    ),
    path(
        'administracion/usuarios/<int:usuario_id>/contrasena/',
        views.restablecer_contrasena_vista,
        name='restablecer_contrasena',
    ),
    path(
        'administracion/usuarios/<int:usuario_id>/estado/',
        views.cambiar_estado_usuario_vista,
        name='cambiar_estado_usuario',
    ),
]
