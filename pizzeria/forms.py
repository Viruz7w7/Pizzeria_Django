from decimal import Decimal

from django import forms
from django.contrib.auth.models import User

from Pizzeria_django.utilidades import normalizar_busqueda
from cuentas.models import RolUsuario
from pizzeria.models import EstadoMesa, EstadoPedido, Mesa, MetodoPago, Producto
from pizzeria.servicios import ESTADOS_VISIBLES_POR_ROL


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


def _validar_rango_fechas_formulario(datos: dict) -> dict:
    """Valida que la fecha inicial no sea posterior a la fecha final en formularios de filtro."""
    fecha_inicio = datos.get('fecha_inicio')
    fecha_fin = datos.get('fecha_fin')
    if fecha_inicio and fecha_fin and fecha_inicio > fecha_fin:
        raise forms.ValidationError(
            'La fecha inicial no puede ser posterior a la fecha final.'
        )
    return datos


class _CampoSelectorOpcionalLimpiable(forms.ChoiceField):
    """Selector de entidades activas que acepta IDs existentes para limpieza automática (RF-6)."""

    def __init__(self, *args, ids_aceptados: set[str] | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.ids_aceptados = ids_aceptados or set()

    def valid_value(self, value):
        if str(value) in self.ids_aceptados:
            return True
        return super().valid_value(value)


def _construir_opciones_selector(
    *,
    registros,
    etiqueta_vacia: str,
    atributo_nombre: str,
    atributo_activo: str,
    sufijo_inactivo: str,
    incluir_desactivados: bool,
) -> tuple[list[tuple[str, str]], set[str]]:
    """Arma opciones visibles para <select> y el conjunto completo de IDs aceptados."""
    opciones = [('', etiqueta_vacia)]
    ids_aceptados = {''}
    for obj in registros:
        id_str = str(obj.pk)
        ids_aceptados.add(id_str)
        activo = bool(getattr(obj, atributo_activo))
        if activo or incluir_desactivados:
            nombre = str(getattr(obj, atributo_nombre))
            etiqueta = nombre if activo else f'{nombre} ({sufijo_inactivo})'
            opciones.append((id_str, etiqueta))
    return opciones, ids_aceptados


def _configurar_selectores_entidad(
    formulario: forms.Form,
    *,
    incluir_desactivados: bool,
    incluir_mozo: bool = True,
    incluir_producto: bool = False,
) -> None:
    """Puebla selectores de mesa, mozo y/o producto respetando el toggle incluir_desactivados."""
    opciones_mesas, ids_mesas = _construir_opciones_selector(
        registros=Mesa.objects.order_by('-activa', 'identificador'),
        etiqueta_vacia='Todas las mesas',
        atributo_nombre='identificador',
        atributo_activo='activa',
        sufijo_inactivo='Desactivada',
        incluir_desactivados=incluir_desactivados,
    )
    formulario.fields['mesa'].choices = opciones_mesas
    formulario.fields['mesa'].ids_aceptados = ids_mesas

    if not incluir_mozo:
        formulario.fields.pop('mozo', None)
    else:
        opciones_mozos, ids_mozos = _construir_opciones_selector(
            registros=User.objects.filter(perfil__rol=RolUsuario.MOZO).order_by(
                '-is_active', 'username'
            ),
            etiqueta_vacia='Todos los mozos',
            atributo_nombre='username',
            atributo_activo='is_active',
            sufijo_inactivo='Desactivado',
            incluir_desactivados=incluir_desactivados,
        )
        formulario.fields['mozo'].choices = opciones_mozos
        formulario.fields['mozo'].ids_aceptados = ids_mozos

    if incluir_producto:
        opciones_prod, ids_prod = _construir_opciones_selector(
            registros=Producto.objects.order_by('-activo', 'nombre'),
            etiqueta_vacia='Todos los productos',
            atributo_nombre='nombre',
            atributo_activo='activo',
            sufijo_inactivo='Desactivado',
            incluir_desactivados=incluir_desactivados,
        )
        formulario.fields['producto'].choices = opciones_prod
        formulario.fields['producto'].ids_aceptados = ids_prod


class FormularioFiltroReporte(forms.Form):
    """Formulario de filtros avanzados para el Reporte de Ventas de Administración."""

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
    metodo_pago = forms.ChoiceField(
        label='Método de pago',
        required=False,
        choices=[('', 'Todos los métodos')] + list(MetodoPago.choices),
        error_messages={'invalid_choice': 'Debes seleccionar un método de pago válido.'},
    )
    mesa = _CampoSelectorOpcionalLimpiable(
        label='Mesa',
        required=False,
        choices=[('', 'Todas las mesas')],
        error_messages={'invalid_choice': 'La mesa seleccionada no es válida.'},
    )
    mozo = _CampoSelectorOpcionalLimpiable(
        label='Mozo',
        required=False,
        choices=[('', 'Todos los mozos')],
        error_messages={'invalid_choice': 'El mozo seleccionado no es válido.'},
    )
    producto = _CampoSelectorOpcionalLimpiable(
        label='Producto',
        required=False,
        choices=[('', 'Todos los productos')],
        error_messages={'invalid_choice': 'El producto seleccionado no es válido.'},
    )
    incluir_desactivados = forms.BooleanField(
        label='Incluir desactivados en filtros',
        required=False,
        initial=False,
    )

    def __init__(self, *args, incluir_desactivados: bool = False, **kwargs):
        super().__init__(*args, **kwargs)
        _configurar_selectores_entidad(
            self,
            incluir_desactivados=incluir_desactivados,
            incluir_mozo=True,
            incluir_producto=True,
        )

    def clean(self):
        return _validar_rango_fechas_formulario(super().clean())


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


class FormularioConsultaPedidos(forms.Form):
    """Formulario GET de solo consulta para pedidos, adaptado al rol y al selector RF-6."""

    numero_pedido = forms.IntegerField(
        label='N.° de pedido',
        required=False,
        min_value=1,
        widget=forms.NumberInput(attrs={'min': 1, 'step': 1, 'placeholder': 'Ej. 15'}),
        error_messages={
            'invalid': 'El número de pedido debe ser un número entero válido.',
            'min_value': 'El número de pedido debe ser mayor o igual a 1.',
        },
    )
    estado = forms.ChoiceField(
        label='Estado',
        required=False,
        choices=[('', 'Todos los estados permitidos')],
        error_messages={
            'invalid_choice': 'El estado seleccionado no está permitido para tu rol.',
        },
    )
    mesa = _CampoSelectorOpcionalLimpiable(
        label='Mesa',
        required=False,
        choices=[('', 'Todas las mesas')],
        error_messages={'invalid_choice': 'La mesa seleccionada no es válida.'},
    )
    mozo = _CampoSelectorOpcionalLimpiable(
        label='Mozo',
        required=False,
        choices=[('', 'Todos los mozos')],
        error_messages={'invalid_choice': 'El mozo seleccionado no es válido.'},
    )
    fecha_inicio = forms.DateField(
        label='Fecha creación desde',
        required=False,
        widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
        input_formats=['%Y-%m-%d'],
        error_messages={'invalid': 'Ingresa una fecha inicial válida.'},
    )
    fecha_fin = forms.DateField(
        label='Fecha creación hasta',
        required=False,
        widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
        input_formats=['%Y-%m-%d'],
        error_messages={'invalid': 'Ingresa una fecha final válida.'},
    )
    incluir_desactivados = forms.BooleanField(
        label='Incluir desactivados en filtros',
        required=False,
        initial=False,
    )

    def __init__(self, *args, rol: str, incluir_desactivados: bool = False, **kwargs):
        super().__init__(*args, **kwargs)
        etiquetas_estados = dict(EstadoPedido.choices)
        estados_permitidos = ESTADOS_VISIBLES_POR_ROL.get(rol, ())
        self.fields['estado'].choices = [('', 'Todos los estados permitidos')] + [
            (estado, etiquetas_estados[estado]) for estado in estados_permitidos
        ]
        _configurar_selectores_entidad(
            self,
            incluir_desactivados=incluir_desactivados,
            incluir_mozo=(rol != RolUsuario.MOZO),
            incluir_producto=False,
        )

    def clean(self):
        return _validar_rango_fechas_formulario(super().clean())


