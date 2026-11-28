from django.contrib import admin

from .models import PerfilUsuario


@admin.register(PerfilUsuario)
class PerfilUsuarioAdmin(admin.ModelAdmin):
    """Configuración básica de visualización en el panel de administración."""

    list_display = ('usuario', 'rol', 'creado_en')
    list_filter = ('rol',)
    search_fields = ('usuario__username',)
