from django.contrib.auth.models import User
from django.db import models


class RolUsuario(models.TextChoices):
    """Roles operativos permitidos dentro de la pizzería."""

    MOZO = 'MOZO', 'Mozo'
    COCINA = 'COCINA', 'Cocina'
    CAJA = 'CAJA', 'Caja'
    ADMINISTRACION = 'ADMINISTRACION', 'Administración'


class PerfilUsuario(models.Model):
    """Extiende al usuario estándar de Django con su rol de negocio."""

    usuario = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='perfil',
        verbose_name='Usuario',
    )
    rol = models.CharField(
        max_length=20,
        choices=RolUsuario.choices,
        verbose_name='Rol',
    )
    creado_en = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Fecha de creación',
    )

    class Meta:
        verbose_name = 'Perfil de usuario'
        verbose_name_plural = 'Perfiles de usuario'
        ordering = ['usuario__username']

    def __str__(self):
        return f'{self.usuario.username} ({self.get_rol_display()})'
