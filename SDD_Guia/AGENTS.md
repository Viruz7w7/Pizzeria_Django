# AGENTS.md — Sistema de Gestión de Pedidos en Mesas (Pizzería)

## 1. Proyecto
Aplicación web CRUD construida con Django para que los mozos gestionen mesas, 
tomen pedidos, actualicen estados y cierren cuentas en una pizzería.
Toda funcionalidad debe alinearse primero con la spec activa en `SDD_Guia/specs/`. Si un requisito 
no está especificado, preguntar antes de asumir.

## 2. Stack Tecnológico
- **Lenguaje:** Python 3.14+
- **Framework:** Django 6.x (arquitectura MVT clásica, sin DRF salvo que se indique lo contrario)
- **Base de Datos:** SQLite para el desarrollo local, PostgreSQL para producción (configurable vía `settings.py`)
- **Frontend:** Django Templates + CSS puro + HTML5 (sin frameworks JS salvo que se indique lo contrario)
- **Testing:** `django.test.TestCase`

## 3. Comandos
- levantar servidor: `python manage.py runserver`
- Crear migraciones: `python manage.py makemigrations`
- Aplicar migraciones: `python manage.py migrate`
- Ejecutar pruebas: `python manage.py test`
- Verificar problemas de Django: `python manage.py check`

## 4. Estilo
- seguir PEP8
- Nombres de codigo en español
- Plantillas HTML en español, mensajes de usuario en español

## 5. Reglas 
- Lee `SDD_Guia/Docs/constitution.md` y la spec activa en `SDD_Guia/specs/` antes de tocar código.
- No añadas dependencias ni cambies el formato de la base de datos sin actualizar antes la spec.
- No modifiques archivos dentro de `SDD_Guia/specs/` salvo petición explícita.

## 6. Al terminar cualquier tarea
- Ejecuta `python manage.py test` y confirma en tu respuesta que todo pasa.

