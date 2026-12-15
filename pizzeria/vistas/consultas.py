from django.contrib import messages
from django.shortcuts import render

from Pizzeria_django.utilidades import (
    limpiar_get_desactivados,
    paginar_consulta,
    redirigir_error_exportacion,
    respuesta_archivo_descargable,
)
from cuentas.decoradores import requiere_rol
from cuentas.models import RolUsuario
from pizzeria.forms import FormularioConsultaPedidos
from pizzeria.models import Pedido
from pizzeria.servicios import (
    ErrorReglaNegocio,
    consultar_pedidos,
    exportar_consulta_pedidos_archivo,
)
from pizzeria.servicios.exportacion import ROLES_EXPORTACION_CONSULTA


def _contar_filtros_activos(filtros: dict) -> bool:
    """Indica si hay al menos un criterio efectivo de acotamiento en la consulta."""
    return any(
        (
            filtros['numero_pedido'] is not None,
            bool(filtros['estado']),
            filtros['mesa_id'] is not None,
            filtros['mozo_id'] is not None,
            filtros['fecha_inicio'] is not None,
            filtros['fecha_fin'] is not None,
        )
    )


def _sincronizar_get_tras_limpieza(request, filtros_limpios: dict, rol: str):
    """Retira filtros desactivados eliminados de request.GET y rehidrata el formulario."""
    parametros = limpiar_get_desactivados(
        request,
        filtros_limpios,
        {'mesa': 'mesa_id', 'mozo': 'mozo_id'},
    )
    return FormularioConsultaPedidos(
        parametros or None,
        rol=rol,
        incluir_desactivados=filtros_limpios['incluir_desactivados'],
    )


@requiere_rol(
    RolUsuario.ADMINISTRACION,
    RolUsuario.MOZO,
    RolUsuario.COCINA,
    RolUsuario.CAJA,
)
def consulta_pedidos(request):
    """Pantalla dedicada de solo lectura para consultar pedidos según rol con paginación."""
    rol = request.user.perfil.rol
    incluir_desactivados = bool(request.GET.get('incluir_desactivados'))
    ordenar = request.GET.get('ordenar', '')
    direccion = request.GET.get('direccion', 'asc')

    formulario = FormularioConsultaPedidos(
        request.GET or None,
        rol=rol,
        incluir_desactivados=incluir_desactivados,
    )
    hay_filtros_activos = False
    orden_activo = ''
    direccion_activa = 'asc'
    pagina_obj = None

    if request.GET:
        if formulario.is_valid():
            datos = formulario.cleaned_data
            try:
                resultado = consultar_pedidos(
                    usuario=request.user,
                    numero_pedido=datos.get('numero_pedido'),
                    estado=datos.get('estado', ''),
                    mesa_id=datos.get('mesa'),
                    mozo_id=datos.get('mozo'),
                    fecha_inicio=datos.get('fecha_inicio'),
                    fecha_fin=datos.get('fecha_fin'),
                    incluir_desactivados=bool(datos.get('incluir_desactivados')),
                    ordenar=ordenar,
                    direccion=direccion,
                )
            except ErrorReglaNegocio as error:
                formulario.add_error(None, str(error))
                pedidos_qs = Pedido.objects.none()
            else:
                pedidos_qs = resultado['pedidos']
                orden_activo = resultado['orden_actual']
                direccion_activa = resultado['direccion_actual']
                hay_filtros_activos = _contar_filtros_activos(resultado['filtros_limpios'])
                if resultado['limpio_desactivados']:
                    formulario = _sincronizar_get_tras_limpieza(
                        request, resultado['filtros_limpios'], rol
                    )
                for aviso in resultado['avisos']:
                    messages.info(request, aviso)
                pagina_obj, aviso_pagina = paginar_consulta(
                    pedidos_qs, request.GET.get('pagina'), por_pagina=10
                )
                if aviso_pagina:
                    messages.info(request, aviso_pagina)
        else:
            pedidos_qs = Pedido.objects.none()
    else:
        resultado = consultar_pedidos(usuario=request.user)
        pedidos_qs = resultado['pedidos']
        orden_activo = resultado['orden_actual']
        direccion_activa = resultado['direccion_actual']
        pagina_obj, _ = paginar_consulta(pedidos_qs, None, por_pagina=10)

    return render(
        request,
        'pizzeria/consultas/consulta_pedidos.html',
        {
            'formulario': formulario,
            'pagina_obj': pagina_obj,
            'pedidos': pagina_obj.object_list if pagina_obj is not None else pedidos_qs,
            'hay_filtros_activos': hay_filtros_activos,
            'orden_actual': orden_activo,
            'direccion_actual': direccion_activa,
            'rol_usuario': rol,
            'puede_exportar': rol in ROLES_EXPORTACION_CONSULTA,
        },
    )


@requiere_rol(RolUsuario.ADMINISTRACION, RolUsuario.CAJA)
def exportar_consulta_pedidos(request):
    """Exporta en CSV, Excel o PDF todos los pedidos filtrados permitidos para Administración o Caja."""
    rol = request.user.perfil.rol
    incluir_desactivados = bool(request.GET.get('incluir_desactivados'))
    formato = request.GET.get('formato', '')
    ordenar = request.GET.get('ordenar', '')
    direccion = request.GET.get('direccion', 'asc')

    formulario = FormularioConsultaPedidos(
        request.GET or None,
        rol=rol,
        incluir_desactivados=incluir_desactivados,
    )
    if request.GET and not formulario.is_valid():
        errores = [err for lista in formulario.errors.values() for err in lista]
        return redirigir_error_exportacion(request, 'pizzeria:consulta_pedidos', errores)

    datos = formulario.cleaned_data if request.GET else {}
    try:
        contenido, content_type, nombre_archivo = exportar_consulta_pedidos_archivo(
            usuario=request.user,
            formato=formato,
            numero_pedido=datos.get('numero_pedido'),
            estado=datos.get('estado', ''),
            mesa_id=datos.get('mesa'),
            mozo_id=datos.get('mozo'),
            fecha_inicio=datos.get('fecha_inicio'),
            fecha_fin=datos.get('fecha_fin'),
            incluir_desactivados=bool(datos.get('incluir_desactivados')),
            ordenar=ordenar,
            direccion=direccion,
        )
    except ErrorReglaNegocio as error:
        return redirigir_error_exportacion(request, 'pizzeria:consulta_pedidos', [str(error)])

    return respuesta_archivo_descargable(contenido, content_type, nombre_archivo)
