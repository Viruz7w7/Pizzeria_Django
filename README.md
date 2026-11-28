# Pizzería Django — Sistema de Gestión de Pedidos en Salón

Aplicación web CRUD desarrollada con **Django** para la gestión integral de atención en salón de una pizzería (mesas, carta de productos, toma y edición de pedidos, preparación plato por plato en cocina, cobro en caja y reportes de ventas), construida bajo metodología **Spec-Driven Development (SDD)** como proyecto académico mantenible.

## Stack tecnológico

- **Lenguaje:** Python 3.14+
- **Framework:** Django 6.1.3 (arquitectura MVT clásica, sin DRF)
- **Base de datos:** SQLite para desarrollo local y PostgreSQL configurable en producción mediante `Pizzeria_django/settings.py`
- **Interfaz:** Django Templates + HTML5 + CSS puro (sin JavaScript ni frameworks CSS externos)
- **Pruebas:** `django.test.TestCase`

## Estructura del proyecto

- `Pizzeria_django/`: configuración principal y enrutamiento raíz del proyecto.
- `cuentas/`: autenticación, cierre de sesión, middleware de sesión activa, decoradores de rol y gestión de usuarios.
- `pizzeria/`: lógica y vistas del negocio (mesas, carta, pedidos, cocina, caja y reportes).
- `templates/` y `static/`: plantillas HTML5 y hoja de estilos CSS puro.
- `SDD_Guia/`: documentación SDD del proyecto (`AGENTS.md`, `Docs/constitution.md` y `specs/001-pizzeria-mvp/`).

## Estado actual de implementación

- **Fase 1 (`T-01` a `T-05`) completada:** configuración base, plantillas/CSS base, modelos, servicios, formularios, middleware, decoradores, vistas y pruebas de `cuentas`.
- **Fases 2 a 4 (`T-06` a `T-14`):** planificadas y detalladas en `SDD_Guia/specs/001-pizzeria-mvp/tasks.md`.

## Instalación y ejecución local

1. Clona el repositorio y entra al directorio del proyecto:
   ```powershell
   git clone https://github.com/Viruz7w7/Pizzeria_Django.git
   cd Pizzeria_Django
   ```
2. Crea y activa el entorno virtual:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
3. Instala la dependencia base del proyecto:
   ```powershell
   pip install -r requirements.txt
   ```
4. Aplica las migraciones en la base de datos local (`db.sqlite3` se genera localmente y no se versiona):
   ```powershell
   python manage.py migrate
   ```
5. Ejecuta las verificaciones y pruebas automatizadas:
   ```powershell
   python manage.py check
   python manage.py makemigrations --check --dry-run
   python manage.py test
   ```
6. Inicia el servidor de desarrollo:
   ```powershell
   python manage.py runserver
   ```

## Variables de entorno opcionales

Consulta [.env.example](.env.example) para configurar `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_TIME_ZONE` y los parámetros de PostgreSQL en producción.
