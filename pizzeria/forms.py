from decimal import Decimal

from django import forms

from Pizzeria_django.utilidades import normalizar_busqueda
from pizzeria.models import EstadoMesa, MetodoPago, Producto


class FormularioMesa(forms.Form):
    """Formulario de alta y edición de mesas sin exponer el estado operativo automático."""

    identificador = forms.CharField(
        label='Identificador de mesa',
        max_length=30,
        error_messages={
            'required': 'El identificador de la mesa es obligatorio.',
            'max_length': 'El identificador de la mesa no puede superar los 30 caracteres.',
        },
    )
    capacidad = forms.IntegerField(
        label='Capacidad (personas)',
        min_value=1,
        error_messages={
            'required': 'La capacidad es obligatoria.',
            'invalid': 'La capacidad debe ser un número entero válido.',
            'min_value': 'La capacidad debe ser mayor o igual a 1.',
        },
    )

    def clean_identificador(self):
        valor = ' '.join((self.cleaned_data.get('identificador') or '').split())
        if not valor:
            raise forms.ValidationError('El identificador de la mesa es obligatorio.')
        return valor


class FormularioProducto(forms.Form):
    """Formulario de alta y edición de productos de la carta."""

    nombre = forms.CharField(
        label='Nombre del producto',
        max_length=100,
        error_messages={
            'required': 'El nombre del producto es obligatorio.',
            'max_length': 'El nombre del producto no puede superar los 100 caracteres.',
        },
    )
    precio = forms.DecimalField(
        label='Precio unitario (S/)',
        max_digits=8,
        decimal_places=2,
        min_value=Decimal('0.01'),
        error_messages={
            'required': 'El precio es obligatorio.',
            'invalid': 'Ingresa un precio numérico válido.',
            'min_value': 'El precio debe ser mayor que cero.',
            'max_digits': 'El precio no puede tener más de 8 dígitos en total.',
            'max_decimal_places': 'El precio solo admite hasta 2 decimales.',
            'max_whole_digits': 'El precio no puede superar los 6 dígitos enteros.',
        },
    )
    activo = forms.BooleanField(
        label='Disponible en carta',
        required=False,
        initial=True,
    )

    def clean_nombre(self):
        valor = ' '.join((self.cleaned_data.get('nombre') or '').split())
        if not valor:
            raise forms.ValidationError('El nombre del producto es obligatorio.')
        return valor


class FormularioAbrirPedido(forms.Form):
    """Formulario síncrono HTML5 para seleccionar cantidades enteras por producto activo."""

    def __init__(self, *args, productos, **kwargs):
        super().__init__(*args, **kwargs)
        self.productos = list(productos)
        for producto in self.productos:
            nombre_campo = f'cantidad_{producto.pk}'
            self.fields[nombre_campo] = forms.IntegerField(
                label=f'{producto.nombre} (S/ {producto.precio:.2f})',
                min_value=0,
                initial=0,
                required=False,
                widget=forms.NumberInput(attrs={'min': 0, 'step': 1}),
                error_messages={
                    'invalid': (
                        f'La cantidad para "{producto.nombre}" debe ser un número entero válido.'
                    ),
                    'min_value': (
                        f'La cantidad para "{producto.nombre}" no puede ser negativa.'
                    ),
                },
            )
            self.fields[nombre_campo].producto = producto

    def clean(self):
        datos = super().clean()
        items_seleccionados = []
        ids_activos = {producto.pk for producto in self.productos}

        for clave, valor in self.data.items():
            if not clave.startswith('cantidad_'):
                continue
            sufijo = clave.removeprefix('cantidad_')
            if not sufijo.isdigit() or int(sufijo) not in ids_activos:
                if str(valor).strip() not in ('', '0'):
                    raise forms.ValidationError(
                        'Uno de los productos seleccionados ya no está disponible en la carta.'
                    )

        for producto in self.productos:
            cantidad = datos.get(f'cantidad_{producto.pk}')
            if cantidad is not None and cantidad > 0:
                items_seleccionados.append(
                    {'producto_id': producto.pk, 'cantidad': cantidad}
                )

        if not self.errors and not items_seleccionados:
            raise forms.ValidationError(
                'Debes ingresar una cantidad mayor o igual a 1 en al menos un producto.'
            )

        datos['items_seleccionados'] = items_seleccionados
        return datos


class FormularioAgregarPlato(forms.Form):
    """Formulario para agregar un producto activo de la carta a un pedido abierto."""

    producto = forms.ModelChoiceField(
        label='Producto de la carta',
        queryset=Producto.objects.filter(activo=True).order_by('nombre'),
        empty_label='Selecciona un producto',
        error_messages={
            'required': 'Debes seleccionar un producto de la carta.',
            'invalid_choice': 'El producto seleccionado no existe o está desactivado.',
        },
    )
    cantidad = forms.IntegerField(
        label='Cantidad',
        min_value=1,
        initial=1,
        widget=forms.NumberInput(attrs={'min': 1, 'step': 1}),
        error_messages={
            'required': 'La cantidad es obligatoria.',
            'invalid': 'La cantidad debe ser un número entero válido.',
            'min_value': 'La cantidad debe ser mayor o igual a 1.',
        },
    )


class FormularioEditarCantidadPlato(forms.Form):
    """Formulario inline para ajustar la cantidad de una línea en estado No preparado."""

    cantidad = forms.IntegerField(
        label='Cantidad',
        min_value=1,
        widget=forms.NumberInput(attrs={'min': 1, 'step': 1}),
        error_messages={
            'required': 'La cantidad es obligatoria.',
            'invalid': 'La cantidad debe ser un número entero válido.',
            'min_value': 'La cantidad debe ser mayor o igual a 1.',
        },
    )


class FormularioCobro(forms.Form):
    """Formulario de selección de método de pago fijo para cerrar una comanda en Caja."""

    metodo_pago = forms.ChoiceField(
        label='Método de pago',
        choices=[('', 'Selecciona un método de pago')] + list(MetodoPago.choices),
        error_messages={
            'required': 'Debes seleccionar un método de pago.',
            'invalid_choice': 'Debes seleccionar un método de pago válido.',
        },
    )


class FormularioFiltroReporte(forms.Form):
    """Formulario de filtro por rango de fechas para reportes de Administración."""

    fecha_inicio = forms.DateField(
        label='Fecha inicial',
        required=False,
        widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
        input_formats=['%Y-%m-%d'],
        error_messages={'invalid': 'Ingresa una fecha inicial válida.'},
    )
    fecha_fin = forms.DateField(
        label='Fecha final',
        required=False,
        widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
        input_formats=['%Y-%m-%d'],
        error_messages={'invalid': 'Ingresa una fecha final válida.'},
    )

    def clean(self):
        datos = super().clean()
        fecha_inicio = datos.get('fecha_inicio')
        fecha_fin = datos.get('fecha_fin')
        if fecha_inicio and fecha_fin and fecha_inicio > fecha_fin:
            raise forms.ValidationError(
                'La fecha inicial no puede ser posterior a la fecha final.'
            )
        return datos


class FormularioFiltroMesas(forms.Form):
    """Formulario GET para filtrar mesas por identificador, estado, disponibilidad y capacidad."""

    busqueda = forms.CharField(
        label='Identificador',
        max_length=60,
        required=False,
        widget=forms.TextInput(attrs={'placeholder': 'Buscar por identificador...'}),
    )
    estado_operativo = forms.ChoiceField(
        label='Estado operativo',
        required=False,
        choices=[('', 'Todos los estados')] + list(EstadoMesa.choices),
        error_messages={'invalid_choice': 'El estado operativo seleccionado no es válido.'},
    )
    disponibilidad = forms.ChoiceField(
        label='Disponibilidad',
        required=False,
        choices=[
            ('', 'Todas'),
            ('ACTIVA', 'Activa'),
            ('DESACTIVADA', 'Desactivada'),
        ],
        error_messages={'invalid_choice': 'La disponibilidad seleccionada no es válida.'},
    )
    capacidad_min = forms.IntegerField(
        label='Capacidad mínima',
        required=False,
        min_value=1,
        widget=forms.NumberInput(attrs={'min': 1, 'step': 1, 'placeholder': 'Mín.'}),
        error_messages={
            'invalid': 'La capacidad mínima debe ser un número entero válido.',
            'min_value': 'La capacidad mínima debe ser mayor o igual a 1.',
        },
    )
    capacidad_max = forms.IntegerField(
        label='Capacidad máxima',
        required=False,
        min_value=1,
        widget=forms.NumberInput(attrs={'min': 1, 'step': 1, 'placeholder': 'Máx.'}),
        error_messages={
            'invalid': 'La capacidad máxima debe ser un número entero válido.',
            'min_value': 'La capacidad máxima debe ser mayor o igual a 1.',
        },
    )

    def clean_busqueda(self):
        return normalizar_busqueda(self.cleaned_data.get('busqueda', ''))

    def clean(self):
        datos = super().clean()
        capacidad_min = datos.get('capacidad_min')
        capacidad_max = datos.get('capacidad_max')
        if (
            capacidad_min is not None
            and capacidad_max is not None
            and capacidad_min > capacidad_max
        ):
            raise forms.ValidationError(
                'La capacidad mínima no puede ser mayor que la capacidad máxima.'
            )
        return datos


class FormularioFiltroCarta(forms.Form):
    """Formulario GET para filtrar productos de carta por nombre, disponibilidad y precio."""

    busqueda = forms.CharField(
        label='Producto',
        max_length=120,
        required=False,
        widget=forms.TextInput(attrs={'placeholder': 'Buscar por nombre...'}),
    )
    disponibilidad = forms.ChoiceField(
        label='Disponibilidad',
        required=False,
        choices=[
            ('', 'Todas'),
            ('ACTIVO', 'Disponible'),
            ('DESACTIVADO', 'Desactivado'),
        ],
        error_messages={'invalid_choice': 'La disponibilidad seleccionada no es válida.'},
    )
    precio_min = forms.DecimalField(
        label='Precio mínimo (S/)',
        required=False,
        max_digits=8,
        decimal_places=2,
        min_value=Decimal('0.01'),
        widget=forms.NumberInput(attrs={'min': '0.01', 'step': '0.01', 'placeholder': 'Mín.'}),
        error_messages={
            'invalid': 'Ingresa un precio mínimo numérico válido.',
            'min_value': 'El precio mínimo debe ser mayor que cero.',
            'max_digits': 'El precio mínimo no puede tener más de 8 dígitos en total.',
            'max_decimal_places': 'El precio mínimo solo admite hasta 2 decimales.',
            'max_whole_digits': 'El precio mínimo no puede superar los 6 dígitos enteros.',
        },
    )
    precio_max = forms.DecimalField(
        label='Precio máximo (S/)',
        required=False,
        max_digits=8,
        decimal_places=2,
        min_value=Decimal('0.01'),
        widget=forms.NumberInput(attrs={'min': '0.01', 'step': '0.01', 'placeholder': 'Máx.'}),
        error_messages={
            'invalid': 'Ingresa un precio máximo numérico válido.',
            'min_value': 'El precio máximo debe ser mayor que cero.',
            'max_digits': 'El precio máximo no puede tener más de 8 dígitos en total.',
            'max_decimal_places': 'El precio máximo solo admite hasta 2 decimales.',
            'max_whole_digits': 'El precio máximo no puede superar los 6 dígitos enteros.',
        },
    )

    def clean_busqueda(self):
        return normalizar_busqueda(self.cleaned_data.get('busqueda', ''))

    def clean(self):
        datos = super().clean()
        precio_min = datos.get('precio_min')
        precio_max = datos.get('precio_max')
        if (
            precio_min is not None
            and precio_max is not None
            and precio_min > precio_max
        ):
            raise forms.ValidationError(
                'El precio mínimo no puede ser mayor que el precio máximo.'
            )
        return datos


