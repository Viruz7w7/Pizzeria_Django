from django.contrib import messages
from django.db.models import Exists, OuterRef
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from cuentas.decoradores import requiere_rol
from cuentas.models import RolUsuario
from pizzeria.forms import FormularioFiltroReporte, FormularioMesa, FormularioProducto
from pizzeria.models import DetallePedido, EstadoMesa, Mesa, Producto
from pizzeria.servicios import (
    ErrorReglaNegocio,
    crear_mesa,
    crear_producto,
    editar_mesa,
    editar_producto,
    generar_reporte_ventas,
    retirar_o_eliminar_mesa,
    retirar_o_eliminar_producto,
)


@requiere_rol(RolUsuario.ADMINISTRACION)
def lista_mesas(request):
    """Lista todas las mesas registradas (activas y desactivadas) para Administración."""
    mesas = Mesa.objects.all().order_by('-activa', 'identificador')
    return render(
        request,
        'pizzeria/administracion/mesas_lista.html',
        {
            'mesas': mesas,
            'estado_ocupada': EstadoMesa.OCUPADA,
        },
    )


@requiere_rol(RolUsuario.ADMINISTRACION)
def crear_mesa_vista(request):
    """Crea una mesa nueva en estado inicial Libre."""
    formulario = FormularioMesa(request.POST or None)
    if request.method == 'POST' and formulario.is_valid():
        datos = formulario.cleaned_data
        try:
            mesa = crear_mesa(
                identificador=datos['identificador'],
                capacidad=datos['capacidad'],
            )
        except ErrorReglaNegocio as error:
            formulario.add_error(None, str(error))
        else:
            messages.success(request, f'Mesa "{mesa.identificador}" creada correctamente.')
            return redirect('pizzeria:lista_mesas')

    return render(
        request,
        'pizzeria/administracion/mesa_form.html',
        {
            'formulario': formulario,
            'titulo': 'Nueva mesa',
            'texto_boton': 'Crear mesa',
        },
    )


@requiere_rol(RolUsuario.ADMINISTRACION)
def editar_mesa_vista(request, mesa_id):
    """Edita el identificador y la capacidad de una mesa si está Libre."""
    mesa = get_object_or_404(Mesa, pk=mesa_id)
    if mesa.estado_operativo == EstadoMesa.OCUPADA:
        messages.error(
            request,
            'No puedes editar una mesa mientras está ocupada con un pedido abierto.',
        )
        return redirect('pizzeria:lista_mesas')

    datos_iniciales = {
        'identificador': mesa.identificador,
        'capacidad': mesa.capacidad,
    }
    formulario = FormularioMesa(request.POST or None, initial=datos_iniciales)
    if request.method == 'POST' and formulario.is_valid():
        datos = formulario.cleaned_data
        try:
            mesa_actualizada = editar_mesa(
                mesa_id=mesa.pk,
                identificador=datos['identificador'],
                capacidad=datos['capacidad'],
            )
        except ErrorReglaNegocio as error:
            formulario.add_error(None, str(error))
        else:
            messages.success(
                request,
                f'Mesa "{mesa_actualizada.identificador}" actualizada correctamente.',
            )
            return redirect('pizzeria:lista_mesas')

    return render(
        request,
        'pizzeria/administracion/mesa_form.html',
        {
            'formulario': formulario,
            'titulo': f'Editar mesa: {mesa.identificador}',
            'texto_boton': 'Guardar cambios',
            'mesa': mesa,
        },
    )


@requiere_rol(RolUsuario.ADMINISTRACION)
@require_POST
def retirar_mesa_vista(request, mesa_id):
    """Desactiva una mesa con historial previo o la elimina físicamente si nunca tuvo pedidos."""
    mesa = get_object_or_404(Mesa, pk=mesa_id)
    nombre_mesa = mesa.identificador
    try:
        resultado = retirar_o_eliminar_mesa(mesa_id=mesa.pk)
    except ErrorReglaNegocio as error:
        messages.error(request, str(error))
    else:
        if resultado == 'desactivada':
            messages.info(
                request,
                f'La mesa "{nombre_mesa}" tiene historial de pedidos previos, por lo que fue desactivada para conservar el historial.',
            )
        else:
            messages.success(
                request,
                f'La mesa "{nombre_mesa}" fue eliminada definitivamente.',
            )
    return redirect('pizzeria:lista_mesas')


@requiere_rol(RolUsuario.ADMINISTRACION)
def lista_carta(request):
    """Lista los productos de la carta con su disponibilidad para Administración."""
    productos = Producto.objects.annotate(
        tiene_pedidos=Exists(DetallePedido.objects.filter(producto_id=OuterRef('pk')))
    ).order_by('-activo', 'nombre')
    return render(
        request,
        'pizzeria/administracion/carta_lista.html',
        {'productos': productos},
    )


@requiere_rol(RolUsuario.ADMINISTRACION)
def crear_producto_vista(request):
    """Registra un nuevo producto en la carta."""
    formulario = FormularioProducto(request.POST or None)
    if request.method == 'POST' and formulario.is_valid():
        datos = formulario.cleaned_data
        try:
            producto = crear_producto(
                nombre=datos['nombre'],
                precio=datos['precio'],
                activo=datos['activo'],
            )
        except ErrorReglaNegocio as error:
            formulario.add_error(None, str(error))
        else:
            messages.success(request, f'Producto "{producto.nombre}" agregado a la carta.')
            return redirect('pizzeria:lista_carta')

    return render(
        request,
        'pizzeria/administracion/producto_form.html',
        {
            'formulario': formulario,
            'titulo': 'Nuevo producto',
            'texto_boton': 'Crear producto',
        },
    )


@requiere_rol(RolUsuario.ADMINISTRACION)
def editar_producto_vista(request, producto_id):
    """Actualiza un producto de la carta conservando precios históricos en pedidos previos."""
    producto = get_object_or_404(Producto, pk=producto_id)
    datos_iniciales = {
        'nombre': producto.nombre,
        'precio': producto.precio,
        'activo': producto.activo,
    }
    formulario = FormularioProducto(request.POST or None, initial=datos_iniciales)
    if request.method == 'POST' and formulario.is_valid():
        datos = formulario.cleaned_data
        try:
            producto_actualizado = editar_producto(
                producto_id=producto.pk,
                nombre=datos['nombre'],
                precio=datos['precio'],
                activo=datos['activo'],
            )
        except ErrorReglaNegocio as error:
            formulario.add_error(None, str(error))
        else:
            messages.success(
                request,
                f'Producto "{producto_actualizado.nombre}" actualizado correctamente.',
            )
            return redirect('pizzeria:lista_carta')

    return render(
        request,
        'pizzeria/administracion/producto_form.html',
        {
            'formulario': formulario,
            'titulo': f'Editar producto: {producto.nombre}',
            'texto_boton': 'Guardar cambios',
            'producto': producto,
        },
    )


@requiere_rol(RolUsuario.ADMINISTRACION)
@require_POST
def retirar_producto_vista(request, producto_id):
    """Desactiva el producto si fue pedido antes o lo elimina físicamente si no tiene historial."""
    producto = get_object_or_404(Producto, pk=producto_id)
    nombre_producto = producto.nombre
    try:
        resultado = retirar_o_eliminar_producto(producto_id=producto.pk)
    except ErrorReglaNegocio as error:
        messages.error(request, str(error))
    else:
        if resultado == 'desactivado':
            messages.info(
                request,
                f'El producto "{nombre_producto}" tiene pedidos registrados, por lo que fue desactivado conservando el historial.',
            )
        else:
            messages.success(
                request,
                f'El producto "{nombre_producto}" fue eliminado definitivamente.',
            )
    return redirect('pizzeria:lista_carta')


@requiere_rol(RolUsuario.ADMINISTRACION)
def reportes_ventas(request):
    """Muestra el resumen de ventas cerradas y platos más vendidos filtrados por fecha."""
    reporte = None
    hay_filtro = 'fecha_inicio' in request.GET or 'fecha_fin' in request.GET

    if hay_filtro:
        formulario = FormularioFiltroReporte(request.GET)
        if formulario.is_valid():
            try:
                reporte = generar_reporte_ventas(
                    fecha_inicio=formulario.cleaned_data.get('fecha_inicio'),
                    fecha_fin=formulario.cleaned_data.get('fecha_fin'),
                )
            except ErrorReglaNegocio as error:
                formulario.add_error(None, str(error))
    else:
        reporte = generar_reporte_ventas()
        formulario = FormularioFiltroReporte(
            initial={
                'fecha_inicio': reporte['fecha_inicio'],
                'fecha_fin': reporte['fecha_fin'],
            }
        )

    return render(
        request,
        'pizzeria/administracion/reportes.html',
        {
            'formulario': formulario,
            'reporte': reporte,
        },
    )

