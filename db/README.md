# Base de datos única de MediControl + VitalWatch

**Responsable (responsabilidad transversal):** Gerald Villafan Alonso.

Una sola MariaDB 11.4 para todos los módulos del equipo Nodo 0. Reemplaza las dos bases separadas (`citas-db` y `signos-db`) y los datos escritos en JavaScript (`src/pacientes-demo.js` e `src/historial-demo.js`). **Todos los datos son ficticios.**

## Contenido de esta carpeta

| Archivo | Para qué |
|---|---|
| `migraciones/001…007_*.sql` | Esquema: tablas, llaves foráneas, índices, vistas y triggers. Se aplican solos la primera vez que arranca MariaDB |
| `migraciones/900_usuarios_modulos.sh` | Crea un usuario por módulo con permisos mínimos (contraseñas desde `.env`) |
| `seed/generar.py` | Genera los datos históricos ficticios como SQL (solo biblioteca estándar de Python) |
| `compose.yaml` | Nodo de datos: MariaDB y el servicio de respaldo |
| `respaldo.sh` | Respaldo con `mariadb-dump` cada 24 horas; conserva los últimos 7 |
| `.env.example` | Variables de ejemplo. El `.env` real no se sube a Git |

## Levantar la base

En el **nodo de datos**:

```bash
cp db/.env.example db/.env        # cambia TODAS las contraseñas y pon la IP de la VPN del nodo
docker compose -f db/compose.yaml up -d
docker compose -f db/compose.yaml ps            # mariadb debe decir (healthy)

# Cargar los datos históricos ficticios (unos 5 segundos)
python db/seed/generar.py > db/seed/datos.sql
docker compose -f db/compose.yaml exec -T mariadb sh -c 'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" medicontrol' < db/seed/datos.sql
```

Con la semilla por defecto (46) se generan siempre los mismos datos: **300 pacientes, 113,085 mediciones de signos vitales y 3,915 citas**, del 20 de noviembre de 2025 al 19 de noviembre de 2026, más las citas programadas del 20 de noviembre al 4 de diciembre de 2026. Para cambiar el volumen: `python db/seed/generar.py --pacientes 500`.

Para empezar de cero (borra todos los datos): `docker compose -f db/compose.yaml down -v`.

> En Windows con Git Bash, antepón `MSYS_NO_PATHCONV=1` a los `docker compose exec` que lleven rutas como `/respaldo.sh`.

## Tabla de equivalencias de pacientes

`pacientes.id` (número) es la llave que ya usan inasistencia y pronóstico. `pacientes.clave` (texto) es la llave que usan el RAG y el resumen: así pueden leer de MariaDB **sin cambiar su lógica**. Andrea López es la misma persona en todas las ramas.

| id | clave | Nombre | Médico | Venía de |
|---:|---|---|---|---|
| 1 | p01 | Andrea López | rivera | Todas las ramas |
| 2 | p13 | Laura Gómez | rivera | Inasistencia y pronóstico |
| 3 | p14 | Mateo Cruz | rivera | Inasistencia y pronóstico |
| 4 | p15 | Sofía Pérez | rivera | Inasistencia y pronóstico |
| 5 | p16 | Diego Ruiz | rivera | Inasistencia y pronóstico |
| 6 | p17 | Elena Díaz | rivera | Inasistencia y pronóstico |
| 7 | p02 | Carlos Hernández | rivera | RAG y resumen |
| 8 | p03 | María Fernández | rivera | RAG y resumen |
| 9 | p04 | José Ramírez | rivera | RAG y resumen |
| 10 | p05 | Lucía Torres | rivera | RAG y resumen |
| 11 | p06 | Miguel Sánchez | rivera | RAG y resumen |
| 12 | p07 | Rosa Martínez | rivera | RAG y resumen |
| 13 | p08 | Fernando Díaz | rivera | RAG y resumen |
| 14 | p09 | Sofía Gómez | rivera | RAG y resumen |
| 15 | p10 | Raúl Castillo | rivera | RAG y resumen |
| 16 | p11 | Elena Vargas | **ortega** | RAG y resumen |
| 17 | p12 | Tomás Ruiz | **ortega** | RAG y resumen |
| 18 a 300 | p18 a p300 | Generados | id par: rivera; id impar: ortega | `seed/generar.py` |

Médicos (`usuarios`): **rivera** (id 1, Dra. Elena Rivera) con 157 pacientes y **ortega** (id 2, Dr. Luis Ortega) con 143. Otros usuarios: `recepcion` (id 3) y `andrea.lopez` (id 4, cuenta de la paciente 1).

Escenarios de signos vitales de los pacientes 1-6 (los mismos de la demo del pronóstico): Andrea estable; Laura, presión que sube con efecto de fin de semana; Mateo, presión que baja después de iniciar tratamiento; Sofía, infección en los últimos 12 días; Diego, saturación baja y variable; Elena, solo 10 días de historial. Los pacientes generados reciben uno de esos escenarios al azar (la mayoría, estable) y su propio nivel normal.

## Esquema

```mermaid
erDiagram
  perfiles ||--o{ usuarios : "perfil"
  usuarios ||--o{ pacientes : "médico asignado"
  usuarios |o--o| pacientes : "cuenta del paciente"
  pacientes ||--o{ citas : ""
  pacientes ||--o{ signos_vitales : ""
  pacientes ||--o{ valoraciones : ""
  pacientes ||--o{ notas_soap : ""
  pacientes ||--o{ antecedentes : ""
  pacientes ||--o{ alergias : ""
  pacientes ||--o{ medicamentos : ""
  pacientes ||--o{ laboratorios : ""
  pacientes ||--o{ consultas_previas : ""
  pacientes ||--o{ alertas : ""
  citas |o--o{ valoraciones : ""
  citas |o--o{ notas_soap : ""
  signos_vitales |o--o{ valoraciones : ""
  signos_vitales |o--o{ alertas : "lectura que la generó"
```

| Tabla | Módulo que la usa | Notas |
|---|---|---|
| `perfiles`, `usuarios` | Todos | Perfiles: paciente, recepción/enfermería, médico |
| `pacientes` | Todos | `id` numérico, `clave` de texto, `medico_id` para los permisos |
| `citas` | Inasistencia (Melanie) | Mismas columnas que `inasistencia/schema.sql`, incluida `confirmacion` |
| `signos_vitales` | Pronóstico (Gerald) y atípicas (Jonathan) | Mismas columnas que `pronostico/schema.sql` (`medido_en`, `origen`, `es_atipica`) |
| `valoraciones`, `notas_soap` | Recorrido de la consulta | Lo que hoy se guarda en el navegador |
| `antecedentes`, `alergias`, `medicamentos`, `laboratorios`, `consultas_previas` | RAG (Fabrizio) y resumen (Daniel) | Antes en `src/pacientes-demo.js` e `src/historial-demo.js` |
| `alertas` | n8n (Jonathan) | `enviada_en` es NULL mientras no se haya mandado por Telegram o correo |

## Decisiones (para defenderlas)

**1. Sin particiones en `signos_vitales`.** MariaDB no permite llaves foráneas en tablas particionadas. Particionar obligaría a quitar la llave foránea hacia `pacientes` y se perdería la garantía de que cada medición es de un paciente que existe. Con 300 pacientes y un año hay unas 113,000 filas; el índice `(paciente_id, medido_en)` lleva cada consulta directo a las ~400 filas del paciente. Las particiones convienen con decenas de millones de filas. Si algún día se necesitan, la llave primaria tendría que incluir la columna de partición (`PRIMARY KEY (id, medido_en)`).

**2. La columna `paciente` (nombre) se conserva en `citas` y `signos_vitales`.** Repetir el nombre no es normalizado, pero las APIs de inasistencia y pronóstico ya lo leen y la regla del equipo es no romper el código de los demás. Para que nunca quede distinto, **la llenan los triggers** (`007_triggers.sql`): al insertar copian el nombre desde `pacientes` y, si alguien renombra un paciente, se actualiza en las dos tablas. El trigger también rechaza un paciente inexistente con el mensaje "El paciente no existe".

**3. `signos_vitales` sin CHECK de rangos.** Los errores de captura (temperatura 365, frecuencia 0, saturación 9.8) se guardan tal cual; la limpieza del pronóstico y la vista `v_signos_diarios` los descartan. Así se puede medir cuántos errores hay en lugar de perderlos.

**4. Un usuario por módulo.** Si se filtra la contraseña de un módulo, el daño se limita a lo que ese módulo puede hacer. `'%'` permite conectar desde cualquier IP, pero el puerto 3306 solo se publica en la IP de la VPN del nodo de datos, así que desde Internet no hay forma de llegar.

## Usuarios y permisos

| Usuario | Módulo | Permisos |
|---|---|---|
| `pronostico` | Pronóstico (Gerald) | SELECT en `pacientes`, `v_pacientes_medico`, `v_signos_diarios`; SELECT e INSERT en `signos_vitales` |
| `inasistencia` | Inasistencia (Melanie) | SELECT en `pacientes`, `citas`, `v_asistencia_paciente`; UPDATE solo de la columna `confirmacion` en `citas`; **ALTER solo en `citas`, temporal** (ver nota) |
| `expediente` | RAG (Fabrizio) y resumen (Daniel) | Solo SELECT en `pacientes`, `v_pacientes_medico` y las tablas del expediente |
| `automatizacion` | n8n (Jonathan) | SELECT en `pacientes` y `signos_vitales`; UPDATE solo de `es_atipica`; SELECT e INSERT en `alertas`; UPDATE de `enviada_en` y `canal` |
| `respaldo` | `mariadb-dump` | Solo lectura y lo necesario para respaldar (`LOCK TABLES`, `SHOW VIEW`, `TRIGGER`, `EVENT`, `RELOAD`, `PROCESS`) |

**Nota sobre el ALTER temporal de `inasistencia`:** `inasistencia/app.py` ejecuta `ALTER TABLE citas ADD COLUMN IF NOT EXISTS confirmacion` en cada arranque. Sin el permiso falla con ERROR 1142 aunque la columna ya exista, y la API no arranca. Se dio `ALTER` **solo sobre `citas`** (sobre otras tablas sigue rechazado) para no tocar su código; se retira cuando Melanie quite esa línea. Su ruta de confirmación (`SELECT … FOR UPDATE` + `UPDATE`) funciona con los permisos que ya tenía (probado con el usuario real).

Comprobado: `pronostico` no puede borrar mediciones ni leer `citas` (error 1142); `inasistencia` puede cambiar `confirmacion` pero no `estado` (error 1143); `expediente` no puede insertar; `automatizacion` puede marcar `es_atipica` pero no cambiar la frecuencia cardíaca.

## Índices y la consulta que usa cada uno

Resultados de `EXPLAIN` con los datos generados (después de `ANALYZE TABLE`). `ref` y `range` significan que MariaDB fue directo a las filas por el índice; `ALL` significa que leyó toda la tabla.

| Índice | Consulta real | EXPLAIN |
|---|---|---|
| `signos_vitales.historial (paciente_id, medido_en)` | Pronóstico: `SELECT … FROM signos_vitales WHERE paciente_id = 4 ORDER BY paciente_id, medido_en, id` | `ref`, key `historial`, 415 filas de 113,085 |
| `citas.agenda (estado, programada_en)` | Inasistencia, agenda del día: `WHERE estado = 'programada' AND programada_en >= '2026-11-20' AND programada_en < '2026-11-21'` | `range`, key `agenda`, 16 filas de 3,915 |
| `citas.historial (paciente_id, resuelta_en)` | Inasistencia, variables del modelo: `WHERE h.paciente_id = 4 AND h.resuelta_en < '2026-06-01' AND h.estado = 'asistio'` | `range`, key `historial`, 7 filas |
| `alergias.fk_alergias_paciente (paciente_id)` (igual en las demás tablas del expediente) | RAG y resumen: `SELECT descripcion FROM alergias WHERE paciente_id = 1` | `ref`, 1 fila |
| `alertas.pendientes (enviada_en, creada_en)` | n8n: `WHERE enviada_en IS NULL ORDER BY creada_en LIMIT 20` | `ref`, `Using index` (no toca la tabla) |
| `laboratorios` y `consultas_previas (paciente_id, fecha)` | Resumen: estudios y consultas de un paciente por fecha | Mismo caso que `alergias`, ya ordenado por fecha |
| `pacientes.medico_nombre (medico_id, nombre)` | RAG: `SELECT id, clave, nombre FROM pacientes WHERE medico_id = 1 ORDER BY nombre` | `ALL` (ver nota) |

**Nota sobre `medico_nombre`:** con estos datos, rivera tiene 157 de 300 pacientes (más de la mitad), así que MariaDB calcula que leer toda la tabla es más rápido que ir por el índice, y está bien. El índice sirve cuando cada médico tiene una parte pequeña de los pacientes, que es lo normal en una clínica con varios médicos.

**Vista `v_signos_diarios`:** al consultarla con `WHERE paciente_id = 4`, MariaDB pasa ese filtro adentro de la vista y usa el índice `historial` (415 filas), en lugar de agrupar las 113,085.

## Vistas analíticas

**`v_signos_diarios`**: promedio por paciente y día, sin lecturas atípicas ni valores imposibles. Es la misma serie diaria que arma el pronóstico. Ejemplo, la fiebre de Sofía Pérez:

```sql
SELECT * FROM v_signos_diarios WHERE paciente_id = 4 AND fecha >= '2026-11-14' ORDER BY fecha;
```

| fecha | mediciones | frecuencia_cardiaca | presion_sistolica | presion_diastolica | temperatura | saturacion_oxigeno |
|---|---:|---:|---:|---:|---:|---:|
| 2026-11-14 | 1 | 87.0 | 117.0 | 77.0 | NULL | 95.0 |
| 2026-11-15 | 2 | 86.5 | 119.5 | 77.0 | 37.90 | 95.5 |
| 2026-11-16 | 1 | 91.0 | 118.0 | 75.0 | 38.30 | 95.0 |
| 2026-11-17 | 1 | 96.0 | 118.0 | 77.0 | 38.30 | 94.0 |
| 2026-11-19 | 2 | 107.0 | 118.5 | 75.5 | 38.50 | 94.0 |

**`v_asistencia_paciente`**: citas resueltas, asistencias, inasistencias, cancelaciones y tasa de inasistencia por paciente.

| paciente_id | clave | nombre | citas_resueltas | asistencias | inasistencias | cancelaciones | tasa_inasistencia |
|---:|---|---|---:|---:|---:|---:|---:|
| 1 | p01 | Andrea López | 13 | 6 | 5 | 2 | 0.455 |
| 2 | p13 | Laura Gómez | 14 | 10 | 3 | 1 | 0.231 |
| 4 | p15 | Sofía Pérez | 12 | 4 | 8 | 0 | 0.667 |

**`v_pacientes_medico`**: cada paciente con su médico. El RAG y el resumen la usan para filtrar por permisos en el servidor.

## Respaldo

El servicio `respaldo` ejecuta `mariadb-dump --single-transaction` (copia consistente sin bloquear las tablas) cada 24 horas y guarda `db/respaldos/medicontrol-AAAAMMDD-HHMMSS.sql.gz`, conservando los 7 más recientes. Con los datos generados pesa unos 1.7 MB.

```bash
# Respaldo inmediato
docker compose -f db/compose.yaml exec respaldo bash /respaldo.sh --una-vez
# Restaurar un respaldo
gunzip -c db/respaldos/medicontrol-AAAAMMDD-HHMMSS.sql.gz | docker compose -f db/compose.yaml exec -T mariadb sh -c 'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" medicontrol'
```

Si el volcado falla (por ejemplo, contraseña equivocada), no se guarda ningún archivo y se reintenta en el siguiente ciclo.
