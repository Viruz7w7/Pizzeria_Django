from django import forms

from Pizzeria_django.utilidades import normalizar_busqueda

from .models import RolUsuario
from .servicios import LONGITUD_MINIMA_CONTRASENA


def _limpiar_nombre_usuario(valor: str) -> str:
    """Normaliza espacios extremos y valida que el campo no quede en blanco."""
    nombre_limpio = (valor or '').strip()
    if not nombre_limpio:
        raise forms.ValidationError('El nombre de usuario es obligatorio.')
    return nombre_limpio


def _validar_coincidencia_contrasenas(
    datos: dict,
    campo_clave: str,
    campo_confirmacion: str,
) -> dict:
    """Verifica en formularios que ambas contraseñas ingresadas coincidan."""
    clave = datos.get(campo_clave)
    confirmacion = datos.get(campo_confirmacion)
    if clave and confirmacion and clave != confirmacion:
        raise forms.ValidationError('Las contraseñas ingresadas no coinciden.')
    return datos


OPCIONES_ROL = [('', 'Selecciona un rol')] + list(RolUsuario.choices)


class FormularioInicioSesion(forms.Form):
    """Formulario de autenticación con usuario y contraseña."""

    nombre_usuario = forms.CharField(
        label='Nombre de usuario',
        max_length=150,
        widget=forms.TextInput(
            attrs={
                'autocomplete': 'username',
                'autocorrect': 'off',
                'autocapitalize': 'none',
                'spellcheck': 'false',
            }
        ),
        error_messages={'required': 'Ingresa tu nombre de usuario.'},
    )
    contrasena = forms.CharField(
        label='Contraseña',
        widget=forms.PasswordInput(attrs={'autocomplete': 'current-password'}),
        error_messages={'required': 'Ingresa tu contraseña.'},
    )

    def clean_nombre_usuario(self):
        return _limpiar_nombre_usuario(self.cleaned_data.get('nombre_usuario', ''))


class FormularioCrearUsuario(forms.Form):
    """Formulario de alta de usuario y asignación de rol para Administración."""

    nombre_usuario = forms.CharField(
        label='Nombre de usuario',
        max_length=150,
        widget=forms.TextInput(
            attrs={
                'autocomplete': 'off',
                'autocorrect': 'off',
                'autocapitalize': 'none',
                'spellcheck': 'false',
            }
        ),
        error_messages={'required': 'El nombre de usuario es obligatorio.'},
    )
    contrasena = forms.CharField(
        label='Contraseña',
        min_length=LONGITUD_MINIMA_CONTRASENA,
        widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
        help_text=f'Mínimo {LONGITUD_MINIMA_CONTRASENA} caracteres.',
        error_messages={
            'required': 'La contraseña es obligatoria.',
            'min_length': (
                f'La contraseña debe tener al menos {LONGITUD_MINIMA_CONTRASENA} caracteres.'
            ),
        },
    )
    confirmar_contrasena = forms.CharField(
        label='Confirmar contraseña',
        widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
        error_messages={'required': 'Confirma la contraseña.'},
    )
    rol = forms.ChoiceField(
        label='Rol',
        choices=OPCIONES_ROL,
        error_messages={
            'required': 'Debes seleccionar un rol.',
            'invalid_choice': 'Debes seleccionar un rol válido.',
        },
    )
    activo = forms.BooleanField(
        label='Cuenta activa',
        required=False,
        initial=True,
    )

    def clean_nombre_usuario(self):
        return _limpiar_nombre_usuario(self.cleaned_data.get('nombre_usuario', ''))

    def clean(self):
        datos = super().clean()
        return _validar_coincidencia_contrasenas(datos, 'contrasena', 'confirmar_contrasena')


class FormularioEditarUsuario(forms.Form):
    """Formulario de edición de usuario, rol y estado activo para Administración."""

    nombre_usuario = forms.CharField(
        label='Nombre de usuario',
        max_length=150,
        widget=forms.TextInput(
            attrs={
                'autocomplete': 'off',
                'autocorrect': 'off',
                'autocapitalize': 'none',
                'spellcheck': 'false',
            }
        ),
        error_messages={'required': 'El nombre de usuario es obligatorio.'},
    )
    rol = forms.ChoiceField(
        label='Rol',
        choices=OPCIONES_ROL,
        error_messages={
            'required': 'Debes seleccionar un rol.',
            'invalid_choice': 'Debes seleccionar un rol válido.',
        },
    )
    activo = forms.BooleanField(
        label='Cuenta activa',
        required=False,
    )

    def clean_nombre_usuario(self):
        return _limpiar_nombre_usuario(self.cleaned_data.get('nombre_usuario', ''))


class FormularioRestablecerContrasena(forms.Form):
    """Formulario de restablecimiento de contraseña para Administración."""

    nueva_contrasena = forms.CharField(
        label='Nueva contraseña',
        min_length=LONGITUD_MINIMA_CONTRASENA,
        widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
        help_text=f'Mínimo {LONGITUD_MINIMA_CONTRASENA} caracteres.',
        error_messages={
            'required': 'La nueva contraseña es obligatoria.',
            'min_length': (
                f'La contraseña debe tener al menos {LONGITUD_MINIMA_CONTRASENA} caracteres.'
            ),
        },
    )
    confirmar_contrasena = forms.CharField(
        label='Confirmar nueva contraseña',
        widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
        error_messages={'required': 'Confirma la nueva contraseña.'},
    )

    def clean(self):
        datos = super().clean()
        return _validar_coincidencia_contrasenas(
            datos, 'nueva_contrasena', 'confirmar_contrasena'
        )


class FormularioFiltroUsuarios(forms.Form):
    """Formulario GET para filtrar cuentas de usuario por nombre parcial, rol y estado."""

    busqueda = forms.CharField(
        label='Nombre de usuario',
        max_length=150,
        required=False,
        widget=forms.TextInput(
            attrs={
                'placeholder': 'Buscar por usuario...',
                'autocorrect': 'off',
                'autocapitalize': 'none',
                'spellcheck': 'false',
            }
        ),
    )
    rol = forms.ChoiceField(
        label='Rol',
        required=False,
        choices=[('', 'Todos los roles')] + list(RolUsuario.choices),
        error_messages={'invalid_choice': 'Debes seleccionar un rol válido.'},
    )
    estado = forms.ChoiceField(
        label='Estado',
        required=False,
        choices=[
            ('', 'Todos los estados'),
            ('ACTIVO', 'Activo'),
            ('DESACTIVADO', 'Desactivado'),
        ],
        error_messages={'invalid_choice': 'El estado seleccionado no es válido.'},
    )

    def clean_busqueda(self):
        return normalizar_busqueda(self.cleaned_data.get('busqueda', ''))

