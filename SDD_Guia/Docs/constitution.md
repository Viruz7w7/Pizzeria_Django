# Constitución del Proyecto — Pizzería Django

1. **Simplicidad del stack:** Solo Python 3.14+, Django 6.x MVT, Templates HTML5 y CSS puro.
   Prohibido añadir paquetes externos, DRF o frameworks JS/CSS sin actualizar la spec.
2. **Spec antes que código:** Toda función o cambio de esquema debe existir primero en la spec aprobada.
   El código no inventa requisitos ni altera la spec sin solicitud explícita.
3. **Lógica separada de la interfaz:** Reglas de negocio, cálculos y estados viven en modelos o servicios.
   Las vistas (`views.py`) solo coordinan HTTP y los templates HTML solo renderizan.
4. **Política de tests:** Toda regla de negocio y flujo CRUD requiere pruebas con `django.test.TestCase`.
   Ningún cambio se acepta si `python manage.py check` o `python manage.py test` fallan.
5. **Persistencia de datos:** Todo dato usa Django ORM y migraciones versionadas (SQLite local, PostgreSQL prod).
   Prohibido usar SQL crudo o guardar estado del negocio en memoria, sesión o archivos.
6. **Idioma español:** Identificadores propios (modelos, campos, funciones, URLs) y comentarios van en español.
   Las plantillas HTML, etiquetas y mensajes al usuario también se escriben en español.
