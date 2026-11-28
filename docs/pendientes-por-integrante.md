# Pendientes por integrante

Instrucciones para conectar cada módulo a la MariaDB única. Cada quien hace los cambios **en su propio código y con commits desde su propia cuenta**; este documento solo dice qué cambiar. Se irá completando en la Fase 6.

## Conexión a la MariaDB única (todos)

- **Host:** la IP de la VPN del nodo de datos (ver `infra/inventario.env`), **puerto 3306**, base `medicontrol`.
- **Usuario:** uno por módulo, con permisos mínimos (detalle en `db/README.md`, sección "Usuarios y permisos"). La contraseña la entrega quien administra el nodo de datos; nunca se sube a Git.
- **Pacientes:** la tabla de equivalencias está en `db/README.md`. Los ids numéricos 1-6 no cambian; los pacientes del RAG conservan su clave `p01`-`p12` en la columna `pacientes.clave`.
- **Datos demo:** con la base única **ningún módulo inserta sus propios datos demo**. Los datos ficticios se cargan una sola vez con `db/seed/generar.py`.

## Melanie Montes García (predicción de inasistencia)

- Arrancar la API con **`CITAS_SEED_DEMO=0`**: la tabla `citas` ya viene llena con un año de citas de 300 pacientes, incluidas las programadas del 20 de noviembre de 2026.
- Conectarse con el usuario **`inasistencia`** (`DB_USER=inasistencia`). Puede leer `citas` y `pacientes` y cambiar solo la columna `confirmacion`.
- **Quitar o proteger el `ALTER TABLE citas ADD COLUMN IF NOT EXISTS confirmacion …`** que se ejecuta al arrancar (`inasistencia/app.py`). En la base única la columna ya existe, y el usuario `inasistencia` no tiene permiso `ALTER`, así que esa línea fallaría y la API no arrancaría.
- Su tabla `citas` se conserva con las mismas columnas. Se agregó `medico_id` (opcional) y una llave foránea hacia `pacientes`.

## Gerald Villafan Alonso (pronóstico de signos vitales)

- Hecho: la API usa el usuario **`pronostico`** y ya no inserta datos demo al arrancar (equivale a `PRONOSTICO_SEED_DEMO=0` siempre; la variable se quitó porque ya no hay nada que desactivar). Sin `DB_HOST` responde 503.
