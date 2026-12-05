def normalizar_busqueda(texto: str) -> str:
    """Colapsa espacios múltiples y recorta extremos; solo espacios devuelve cadena vacía."""
    return ' '.join((texto or '').split())


def resolver_orden(
    ordenar: str,
    direccion: str,
    columnas_validas: dict[str, str],
    orden_defecto: tuple[str, ...],
    desempate: str = 'id',
) -> tuple[tuple[str, ...], str, str]:
    """Valida columna y sentido contra una lista blanca evitando ordenamientos inseguros."""
    clave = (ordenar or '').strip()
    sentido = 'desc' if (direccion or '').strip().lower() == 'desc' else 'asc'

    campo_orm = columnas_validas.get(clave)
    if not campo_orm:
        return orden_defecto, '', 'asc'

    prefijo = '-' if sentido == 'desc' else ''
    criterio = f'{prefijo}{campo_orm}'
    criterio_desempate = f'-{desempate}' if sentido == 'desc' else desempate
    return (criterio, criterio_desempate), clave, sentido
