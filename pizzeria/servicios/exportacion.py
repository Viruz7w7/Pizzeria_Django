import csv
import io

from django.contrib.auth.models import User
from django.utils import timezone
from fpdf import FPDF
from fpdf.fonts import FontFace
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from cuentas.models import RolUsuario
from pizzeria.models import Mesa, MetodoPago

from .consultas import _obtener_rol_autorizado, consultar_pedidos
from .excepciones import ErrorReglaNegocio
from .reportes import generar_reporte_ventas

PREFIJOS_FORMULA_PELIGROSOS = ('=', '+', '-', '@', '\t', '\r')

FORMATOS_EXPORTACION = {
    'csv': {
        'content_type': 'text/csv; charset=utf-8',
        'extension': 'csv',
    },
    'excel': {
        'content_type': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'extension': 'xlsx',
    },
    'pdf': {
        'content_type': 'application/pdf',
        'extension': 'pdf',
    },
}

ROLES_EXPORTACION_CONSULTA = (
    RolUsuario.ADMINISTRACION,
    RolUsuario.CAJA,
)


def sanitizar_celda(valor):
    """Neutraliza fórmulas en celdas de texto anteponiendo comilla simple cuando aplique."""
    if valor is None:
        return ''
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        return valor
    texto = str(valor)
    if texto and texto[0] in PREFIJOS_FORMULA_PELIGROSOS:
        return f"'{texto}"
    return texto


def _texto_pdf(valor) -> str:
    """Normaliza cadenas para renderizado seguro en Helvetica (Latin-1) con tildes y ñ."""
    if valor is None:
        return ''
    texto = str(valor).replace('—', '-').replace('–', '-').replace('…', '...')
    return texto.encode('latin-1', 'replace').decode('latin-1')


def _validar_formato(formato: str) -> str:
    """Valida el formato solicitado contra la lista blanca CSV, Excel o PDF."""
    clave = (formato or '').strip().lower()
    if clave not in FORMATOS_EXPORTACION:
        raise ErrorReglaNegocio(
            'El formato de exportación solicitado no es válido. Selecciona CSV, Excel o PDF.'
        )
    return clave


def _generar_csv(
    *,
    titulo: str,
    encabezados: list[str],
    filas: list[list],
    resumen: list[tuple[str, str]] | None = None,
) -> bytes:
    """Genera un archivo CSV codificado en UTF-8 con BOM y sanitización de fórmulas."""
    salida = io.StringIO()
    escritor = csv.writer(salida)
    if resumen:
        escritor.writerow([sanitizar_celda(titulo)])
        for etiqueta, valor in resumen:
            escritor.writerow([sanitizar_celda(etiqueta), sanitizar_celda(valor)])
        escritor.writerow([])

    escritor.writerow([sanitizar_celda(col) for col in encabezados])
    for fila in filas:
        escritor.writerow([sanitizar_celda(celda) for celda in fila])

    return salida.getvalue().encode('utf-8-sig')


def _generar_excel(
    *,
    titulo: str,
    nombre_hoja: str,
    encabezados: list[str],
    filas: list[list],
    resumen: list[tuple[str, str]] | None = None,
) -> bytes:
    """Genera un libro Excel (.xlsx) con openpyxl, estilos básicos y sanitización de fórmulas."""
    libro = Workbook()
    hoja = libro.active
    hoja.title = nombre_hoja[:31]

    fuente_negrita = Font(bold=True)
    relleno_cabecera = PatternFill(start_color='F4EFE7', end_color='F4EFE7', fill_type='solid')

    fila_actual = 1
    if resumen:
        celda_titulo = hoja.cell(row=fila_actual, column=1, value=sanitizar_celda(titulo))
        celda_titulo.font = Font(bold=True, size=12)
        fila_actual += 1
        for etiqueta, valor in resumen:
            c_etiqueta = hoja.cell(row=fila_actual, column=1, value=sanitizar_celda(etiqueta))
            c_etiqueta.font = fuente_negrita
            hoja.cell(row=fila_actual, column=2, value=sanitizar_celda(valor))
            fila_actual += 1
        fila_actual += 1

    for col_idx, encabezado in enumerate(encabezados, start=1):
        celda = hoja.cell(row=fila_actual, column=col_idx, value=sanitizar_celda(encabezado))
        celda.font = fuente_negrita
        celda.fill = relleno_cabecera
    fila_actual += 1

    for fila in filas:
        for col_idx, valor in enumerate(fila, start=1):
            hoja.cell(row=fila_actual, column=col_idx, value=sanitizar_celda(valor))
        fila_actual += 1

    for columna in hoja.columns:
        max_largo = max((len(str(c.value or '')) for c in columna), default=10)
        letra_col = columna[0].column_letter
        hoja.column_dimensions[letra_col].width = min(max(max_largo + 4, 12), 45)

    buffer = io.BytesIO()
    libro.save(buffer)
    return buffer.getvalue()


def _generar_pdf(
    *,
    titulo: str,
    encabezados: list[str],
    filas: list[list],
    anchos_columnas: tuple[int, ...],
    resumen: list[tuple[str, str]] | None = None,
) -> bytes:
    """Genera un PDF tabular en orientación horizontal usando fpdf2."""
    pdf = FPDF(orientation='L', unit='mm', format='A4')
    pdf.set_auto_page_break(auto=True, margin=12)
    pdf.add_page()

    pdf.set_font('Helvetica', style='B', size=14)
    pdf.cell(0, 9, _texto_pdf(titulo), new_x='LMARGIN', new_y='NEXT')

    if resumen:
        pdf.set_font('Helvetica', size=9)
        for etiqueta, valor in resumen:
            linea = f'{etiqueta}: {valor}'
            pdf.multi_cell(0, 5.5, _texto_pdf(linea), new_x='LMARGIN', new_y='NEXT')
        pdf.ln(3)
    else:
        pdf.ln(2)

    estilo_encabezado = FontFace(emphasis='BOLD', fill_color=(244, 239, 231))
    pdf.set_font('Helvetica', size=8.5)
    with pdf.table(col_widths=anchos_columnas, headings_style=estilo_encabezado, padding=2) as tabla:
        cabecera = tabla.row()
        for col in encabezados:
            cabecera.cell(_texto_pdf(col))
        for fila in filas:
            row = tabla.row()
            for celda in fila:
                row.cell(_texto_pdf(celda))

    return bytes(pdf.output())


def _despachar_exportacion(
    *,
    formato: str,
    nombre_base: str,
    titulo: str,
    nombre_hoja: str,
    encabezados: list[str],
    filas: list[list],
    anchos_pdf: tuple[int, ...],
    resumen: list[tuple[str, str]] | None = None,
) -> tuple[bytes, str, str]:
    """Despacha uniformemente la construcción del archivo según el formato validado."""
    formato_ok = _validar_formato(formato)
    if formato_ok == 'csv':
        contenido = _generar_csv(
            titulo=titulo,
            encabezados=encabezados,
            filas=filas,
            resumen=resumen,
        )
    elif formato_ok == 'excel':
        contenido = _generar_excel(
            titulo=titulo,
            nombre_hoja=nombre_hoja,
            encabezados=encabezados,
            filas=filas,
            resumen=resumen,
        )
    else:
        contenido = _generar_pdf(
            titulo=titulo,
            encabezados=encabezados,
            filas=filas,
            anchos_columnas=anchos_pdf,
            resumen=resumen,
        )

    meta = FORMATOS_EXPORTACION[formato_ok]
    fecha_nombre = timezone.localdate().strftime('%Y%m%d')
    nombre_archivo = f"{nombre_base}_{fecha_nombre}.{meta['extension']}"
    return contenido, meta['content_type'], nombre_archivo


def _formatear_fecha_hora_local(fecha_dt) -> str:
    """Convierte un datetime aware a formato dd/mm/YYYY HH:MM en zona horaria local."""
    if fecha_dt is None:
        return 'No aplica'
    return timezone.localtime(fecha_dt).strftime('%d/%m/%Y %H:%M')


def exportar_consulta_pedidos_archivo(
    *,
    usuario: User,
    formato: str,
    numero_pedido=None,
    estado: str = '',
    mesa_id=None,
    mozo_id=None,
    fecha_inicio=None,
    fecha_fin=None,
    incluir_desactivados: bool = False,
    ordenar: str = '',
    direccion: str = 'asc',
) -> tuple[bytes, str, str]:
    """Exporta en CSV, Excel o PDF todos los pedidos filtrados permitidos para Administración y Caja."""
    rol = _obtener_rol_autorizado(usuario)
    if rol not in ROLES_EXPORTACION_CONSULTA:
        raise ErrorReglaNegocio('Tu rol no tiene permiso para exportar listados de pedidos.')

    _validar_formato(formato)
    resultado = consultar_pedidos(
        usuario=usuario,
        numero_pedido=numero_pedido,
        estado=estado,
        mesa_id=mesa_id,
        mozo_id=mozo_id,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
        incluir_desactivados=incluir_desactivados,
        ordenar=ordenar,
        direccion=direccion,
    )
    pedidos = list(resultado['pedidos'])
    if not pedidos:
        raise ErrorReglaNegocio('No existen resultados para exportar con los filtros aplicados.')

    encabezados = [
        'N.° de pedido',
        'Mesa',
        'Mozo',
        'Estado',
        'Fecha de creación',
        'Fecha de cierre',
        'Método de pago',
        'Total (S/)',
    ]
    filas = [
        [
            f'#{pedido.pk}',
            pedido.mesa.identificador,
            pedido.mozo.username,
            pedido.get_estado_display(),
            _formatear_fecha_hora_local(pedido.creado_en),
            _formatear_fecha_hora_local(pedido.cerrado_en),
            pedido.get_metodo_pago_display() if pedido.metodo_pago else 'No aplica',
            f'{pedido.total_mostrado:.2f}',
        ]
        for pedido in pedidos
    ]
    return _despachar_exportacion(
        formato=formato,
        nombre_base='consulta_pedidos',
        titulo='Consulta de Pedidos — Pizzería',
        nombre_hoja='Consulta de pedidos',
        encabezados=encabezados,
        filas=filas,
        anchos_pdf=(24, 36, 32, 30, 38, 38, 34, 25),
    )


def _construir_resumen_reporte(reporte: dict) -> list[tuple[str, str]]:
    """Genera las filas clave del bloque resumen exigido en la exportación del reporte."""
    inicio = reporte['fecha_inicio']
    fin = reporte['fecha_fin']
    if inicio and fin:
        periodo = f"{inicio.strftime('%d/%m/%Y')} - {fin.strftime('%d/%m/%Y')}"
    elif inicio:
        periodo = f"Desde {inicio.strftime('%d/%m/%Y')}"
    elif fin:
        periodo = f"Hasta {fin.strftime('%d/%m/%Y')}"
    else:
        periodo = 'Sin período específico'

    filtros = reporte['filtros_limpios']
    partes_filtros: list[str] = []
    if filtros.get('metodo_pago'):
        etiqueta_mp = dict(MetodoPago.choices).get(filtros['metodo_pago'], filtros['metodo_pago'])
        partes_filtros.append(f'Método de pago: {etiqueta_mp}')
    if filtros.get('mesa_id'):
        mesa_nombre = Mesa.objects.filter(pk=filtros['mesa_id']).values_list(
            'identificador', flat=True
        ).first()
        if mesa_nombre:
            partes_filtros.append(f'Mesa: {mesa_nombre}')
    if filtros.get('mozo_id'):
        mozo_nombre = User.objects.filter(pk=filtros['mozo_id']).values_list(
            'username', flat=True
        ).first()
        if mozo_nombre:
            partes_filtros.append(f'Mozo: {mozo_nombre}')
    if reporte.get('producto_filtrado'):
        partes_filtros.append(f"Producto: {reporte['producto_filtrado']}")
    if filtros.get('incluir_desactivados'):
        partes_filtros.append('Incluye desactivados en filtros')

    filtros_texto = ', '.join(partes_filtros) if partes_filtros else 'Sin filtros adicionales'
    resumen = [
        ('Período consultado', periodo),
        ('Filtros aplicados', filtros_texto),
        ('Comandas cerradas', str(reporte['cantidad_comandas'])),
        ('Total vendido', f"S/ {reporte['total_vendido']:.2f}"),
    ]
    if reporte.get('producto_filtrado'):
        resumen.append(
            (
                'Nota aclaratoria',
                'Total calculado únicamente con las líneas del producto filtrado.',
            )
        )
    return resumen


def exportar_reporte_ventas_archivo(
    *,
    usuario: User,
    formato: str,
    fecha_inicio=None,
    fecha_fin=None,
    metodo_pago: str = '',
    mesa_id=None,
    mozo_id=None,
    producto_id=None,
    incluir_desactivados: bool = False,
    ordenar: str = '',
    direccion: str = 'asc',
) -> tuple[bytes, str, str]:
    """Exporta resumen y listado completo de platos vendidos en CSV, Excel o PDF para Administración."""
    rol = _obtener_rol_autorizado(usuario)
    if rol != RolUsuario.ADMINISTRACION:
        raise ErrorReglaNegocio('Solo Administración puede exportar el reporte de ventas.')

    _validar_formato(formato)
    reporte = generar_reporte_ventas(
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
        metodo_pago=metodo_pago,
        mesa_id=mesa_id,
        mozo_id=mozo_id,
        producto_id=producto_id,
        incluir_desactivados=incluir_desactivados,
        ordenar=ordenar,
        direccion=direccion,
    )
    platos = reporte['platos_vendidos']
    if reporte['cantidad_comandas'] == 0 or not platos:
        raise ErrorReglaNegocio('No existen resultados para exportar con los filtros aplicados.')

    encabezados = [
        'Producto',
        'Estado en carta',
        'Unidades vendidas',
        'Monto recaudado (S/)',
    ]
    filas = [
        [
            plato['producto__nombre'],
            'Disponible' if plato['producto__activo'] else 'Desactivado',
            plato['unidades_vendidas'],
            f"{plato['monto_recaudado']:.2f}",
        ]
        for plato in platos
    ]
    return _despachar_exportacion(
        formato=formato,
        nombre_base='reporte_ventas',
        titulo='Reporte de Ventas — Pizzería',
        nombre_hoja='Reporte de ventas',
        encabezados=encabezados,
        filas=filas,
        anchos_pdf=(120, 48, 50, 52),
        resumen=_construir_resumen_reporte(reporte),
    )
