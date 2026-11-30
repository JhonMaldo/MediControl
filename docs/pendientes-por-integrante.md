# Pendientes por integrante

Qué le falta a cada quien según la rúbrica. **Cada quien hace los cambios en su propio código y con commits desde su propia cuenta**: si otra persona sube el trabajo, el dueño pierde puntos en el criterio 9 (trazabilidad individual). Este documento solo dice qué cambiar.

Actualizado el 28 de noviembre de 2026, después de integrar todas las ramas en `integracion/compose-local`. El profesor cambió el requisito: **ya no se usan nodos, VPN, VPS ni Dokploy**. Todo corre en una sola máquina con `docker compose up -d --build` y NGINX como puerta de entrada (ver "Ejecutar todo en local" en el `README.md`). El diseño distribuido de `infra/` queda como diseño para producción.

## Estado de los commits en GitHub

GitHub atribuye un commit a una cuenta solo si el **correo del commit** está agregado y verificado en esa cuenta. La rama de integración se armó con `git merge --no-ff`, así que conserva el autor original de cada commit.

| Integrante | Tarea | Commits en la integración | ¿Cuentan para su cuenta? |
|---|---|---|---|
| Melanie Montes García | 1. Inasistencia | 2: uno de `Codex <codex@local>` y uno de `MELANIE\melan <melanie-montes09@outlook.com>` | **No, ninguno.** El de Codex no es de una persona; el otro usa un correo que no está en su cuenta (`mel-mg09`) |
| Fabrizio Moreno Apaez | 2. RAG | 2 (`fabri`), uno del RAG y otro del resumen | Sí, cuenta `Black918` |
| Daniel Santos Mendoza | 3. Resumen | **0 propios**: el resumen lo subió `fabri` | **No tiene commits** |
| Gerald Villafan Alonso | 4. Pronóstico y esquema | 46 más los de la integración | Sí, cuenta `alonsogvg21-bit` |
| Jonathan Maldonado | Prototipo y atípicas (n8n) | 2 en `main` | Sí, cuenta `JhonMaldo` |

## Para todos

1. **Commits desde su propia cuenta**, pequeños y en varios días. Mensajes en español que digan qué cambia y por qué.
2. **Revisar el correo de Git** antes de trabajar (`git config user.email`). Ese correo debe estar en GitHub → *Settings* → *Emails*, verificado. Si se agrega, GitHub atribuye **también los commits anteriores** con ese correo.
3. **No reescribir el historial** (`rebase`, `--amend` de commits ya subidos, cambiar fechas).
4. **Secretos fuera de Git:** las contraseñas van en `.env` (ignorado); en Git solo `.env.example`.
5. **Probar con el compose integrado:** `docker compose up -d --build` y `bash infra/comprobaciones.sh --local` (debe dar 0 FALLA).
6. **Sección del manual:** cada quien agrega `docs/manual/modulo-<su-modulo>.md` (ejemplo: `docs/manual/modulo-pronostico.md`) y toma sus capturas de la sección 1 de `docs/manual/evidencias.md` (entorno local).

## Conexión a la MariaDB única (en el compose)

| Dato | Valor |
|---|---|
| Host y puerto | `mariadb:3306` dentro de la red de Docker. **No se publica fuera de Docker** |
| Base | `medicontrol` (esquema de `db/migraciones/`, datos ficticios cargados al crearla) |
| Contraseña | En `.env` (`DB_PASS_<MÓDULO>`). Nunca se sube a Git |
| Esquema, índices, vistas y permisos | `db/README.md` |

| Usuario | Módulo | Puede |
|---|---|---|
| `inasistencia` | Melanie | Leer `pacientes`, `citas` y `v_asistencia_paciente`; cambiar **solo** `citas.confirmacion`; `ALTER` solo en `citas` (temporal, ver su sección) |
| `expediente` | Fabrizio y Daniel | **Solo leer** `pacientes`, `v_pacientes_medico`, `antecedentes`, `alergias`, `medicamentos`, `laboratorios`, `consultas_previas`, `valoraciones`, `notas_soap` y `signos_vitales` |
| `automatizacion` | Jonathan | Leer `pacientes` y `signos_vitales`; cambiar **solo** `signos_vitales.es_atipica`; leer e insertar en `alertas` y cambiar `enviada_en` y `canal` |
| `pronostico` | Gerald | Leer `pacientes`, `v_pacientes_medico` y `signos_vitales`; insertar en `signos_vitales` |

**Pacientes:** la tabla de equivalencias completa está en `db/README.md`. Los ids 1-6 (Andrea López a Elena Díaz) no cambian. Los pacientes del RAG conservan su clave en `pacientes.clave` (`p01` a `p12`; Andrea es `p01` e id 1).

## Melanie Montes García · Predicción de inasistencia (TensorFlow) · SCRUM

**Estado en el compose integrado:** funciona. Su API entra con el usuario `inasistencia`, arranca con `SEED_DEMO=0`, entrena con la base única (3,915 citas de 300 pacientes) y obtuvo **AUC 0.730** en el tramo reservado (0.689 con su demo). La agenda del 20 de noviembre y la confirmación de citas funcionan por NGINX.

1. **Que sus commits cuenten:** agregar `melanie-montes09@outlook.com` a su cuenta de GitHub y verificarlo, o cambiar `git config user.email` al correo de su cuenta. El commit de `Codex <codex@local>`, que trae casi todo el módulo, **no cuenta como suyo**: conviene que los siguientes cambios, desde su cuenta, sean sustanciales.
2. **Quitar el ALTER TABLE de inasistencia/app.py en un commit propio; después se retira el permiso ALTER.** La línea es:
   ```python
   cursor.execute("""ALTER TABLE citas ADD COLUMN IF NOT EXISTS confirmacion ...""")
   ```
   En la base única la columna ya existe. Con permisos mínimos, el usuario `inasistencia` fallaba con `ERROR 1142: ALTER command denied` (probado) y la API no arrancaba. Para que funcione hoy sin tocar su código, `db/migraciones/900_usuarios_modulos.sh` le da `ALTER` **solo sobre `citas`**, marcado como temporal. Cuando ella quite la línea, se borra ese `GRANT`. Su ruta de confirmación (`SELECT … FOR UPDATE` + `UPDATE`) ya funciona con sus permisos normales (probado con su usuario).
3. **Reportar la evaluación** con los datos de la base única (AUC 0.730 con 3,915 citas) en su sección del manual.
4. **SCRUM:** evidencia del tablero físico (fotos con fecha de cada columna y de los post-its de cada integrante).
5. Su sección del manual y sus capturas (L12 y L15 de `docs/manual/evidencias.md`).

## Fabrizio Moreno Apaez · Búsqueda inteligente (RAG con Ollama)

**Estado en el compose integrado:** funciona por NGINX. Sus llamadas a Ollama pasan por la ruta **temporal** `/ollama/` (solo `POST` a `api/embed` y `api/chat`), que va al Ollama indicado en `OLLAMA_DESTINO`. En la computadora de Gerald (7.2 GB de RAM) se usa el Ollama de Windows, porque dentro de Docker `llama3.2` tardaba más de 9 minutos (ver `docs/manual/arquitectura.md`). Ahí la pregunta sobre penicilina tardó 49.9 s la primera vez y 19.8 s con el modelo cargado, y respondió bien (Rosa Martínez y Andrea López, sin Tomás Ruiz).

1. **Medir los tiempos en la computadora de la demostración** y anotarlos en su sección del manual (con `ollama ps` para saber si usó GPU o CPU).
2. **Mover las llamadas a Ollama a un backend** (servicio `rag` en `compose.yaml`, ruta `/api/rag/`, que ya está comentada en `infra/local/nginx/medicontrol.conf`). Ollama queda en `http://ollama:11434` dentro de la red de Docker. Cuando exista, se quita la ruta temporal `/ollama/`.
3. **Leer el expediente de MariaDB** con el usuario `expediente` en lugar de `src/pacientes-demo.js` e `src/historial-demo.js`. Para no cambiar su lógica, usar `pacientes.clave` como id y `v_pacientes_medico.medico_clave` como `medicoId`.
4. **Filtrar por médico en el servidor**, no en el navegador.
5. **Justificar los modelos** con datos: RAM, latencia y pruebas contra alucinaciones. Dato del 24 de noviembre, con Ollama para Windows usando la GPU: la pregunta sobre penicilina tardó 160 s la primera vez (carga del modelo) y respondió bien (Rosa Martínez y Andrea López, sin Tomás Ruiz, que es de otro médico).
6. **No subir el trabajo de Daniel:** el commit del resumen es de `fabri`; Daniel debe hacer los suyos.
7. Su sección del manual y sus capturas (L18).

## Daniel Santos Mendoza · Resumen inteligente (Ollama)

**Estado en el compose integrado:** funciona por NGINX, igual que el RAG. En la computadora de Gerald, con el Ollama de Windows, el resumen de Andrea López tardó 43.2 s la primera vez y 29.5 s con el modelo cargado, y citó cada dato con su registro.

1. **Hacer sus propios commits desde su cuenta.** Hoy no tiene ninguno.
2. **Backend** (servicio `resumen` en `compose.yaml`, ruta `/api/resumen/`, ya comentada en el NGINX local) que lea de MariaDB con el usuario `expediente` y filtre por médico en el servidor.
3. **Justificar `llama3.2`** para resúmenes con los tiempos medidos, la RAM que usa y cuántas veces `verificarResumen()` marca afirmaciones sin cita.
4. Su sección del manual y sus capturas (L18).

## Jonathan Maldonado · Lecturas atípicas (k-NN en n8n)

**Estado en el compose integrado:** funciona. El flujo se importó y publicó desde el editor (`http://127.0.0.1:<N8N_EDITOR_PORT>`), y por NGINX una lectura de 105 lpm sale atípica (rombo rojo en VitalWatch), 78 lpm típica y con poco historial "historial insuficiente". La telemetría de n8n está apagada.

1. **Leer el historial de MariaDB** en lugar de recibirlo del navegador, con el usuario `automatizacion` (nodo MySQL de n8n; host `mariadb`, puerto 3306, contraseña `DB_PASS_AUTOMATIZACION` del `.env`).
2. **Marcar `es_atipica = TRUE`** en `signos_vitales`. El pronóstico ya excluye esas filas.
3. **Registrar en `alertas`** y **mandar la alerta por Telegram o correo**. El token o la contraseña van en las credenciales de n8n, nunca en el JSON ni en Git.
4. **Exportar de nuevo el flujo desde n8n 2.0** para que el JSON incluya `versionId` y se pueda importar por consola (hoy solo por la interfaz).
5. **Agregarse como Tarea 5 en `TAREAS.md`** (hoy dice "Por definir").
6. Su sección del manual y sus capturas (L14 y L16).

## Gerald Villafan Alonso · Pronóstico de signos vitales · Esquema único de MariaDB

Hecho:

- Esquema único (`db/`), pronóstico de extremo a extremo con ARIMA, Prophet y LSTM de PyTorch, evaluación sobre MariaDB y `pronostico/EXPLICACION.md`.
- Rama `integracion/compose-local`: las 6 ramas fusionadas con `--no-ff`, `compose.yaml` para una sola máquina, NGINX local, `.env.example`, comprobaciones en modo local (21 OK) y documentación.

Pendiente:

- Subir la rama de integración y abrir el PR a `main` (cuando se apruebe).
- Tomar las capturas locales de su módulo (`docs/manual/evidencias.md`, sección 1).

## Equipo

1. **Revisar y fusionar el PR de `integracion/compose-local`** a `main`. Ya contiene las ramas 01, 02, 03, 04, el esquema y la infraestructura, así que los PR #1 a #4 quedan cubiertos por él y se pueden cerrar después.
2. **Repartir las responsabilidades transversales que faltan** (Git y fusiones a `main`). SCRUM (Melanie) y esquema de MariaDB (Gerald) ya están asignadas. Despliegue y red quedan opcionales: el diseño distribuido de `infra/` ya no se pide.
3. **Conflictos que aparecieron al integrar** (resueltos conservando ambos lados): `src/main.jsx` (imports de la 01 y la 02 en las mismas líneas) y `vite.config.js` (rutas `/api/pronostico` y `/ollama` en el mismo lugar del `proxy`). `TAREAS.md` se conservó.
4. **Computadora para la demostración:** seguir **Antes de la demo** del `README.md` (abrir Ollama de Windows, revisar GPU o CPU con `ollama ps`, calentar el modelo y cerrar otros programas). En una computadora con 16 GB o más se puede dejar `OLLAMA_DESTINO=ollama:11434`.
