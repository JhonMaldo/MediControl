# Pendientes por integrante

Qué le falta a cada quien según la rúbrica y cómo conectarse a la MariaDB única. **Cada quien hace los cambios en su propio código y con commits desde su propia cuenta**: si otra persona sube el trabajo, el dueño pierde puntos en el criterio 9 (trazabilidad individual). Este documento solo dice qué cambiar.

Revisado el 28 de noviembre de 2026 contra las ramas de GitHub (`git fetch`) y la API de GitHub.

## Estado de los commits en GitHub

GitHub atribuye un commit a una cuenta solo si el **correo del commit** está agregado y verificado en esa cuenta.

| Integrante | Tarea | Rama | Commits | ¿Cuentan para su cuenta? |
|---|---|---|---|---|
| Melanie Montes García | 1. Inasistencia | `tarea/01-prediccion-inasistencia` | 2: uno de `Codex <codex@local>` y uno de `MELANIE\melan <melanie-montes09@outlook.com>` | **No, ninguno.** El de Codex no es de una persona; el otro usa un correo que no está en su cuenta (`mel-mg09` abrió el PR #4, pero el commit no aparece como suyo) |
| Fabrizio Moreno Apaez | 2. RAG | `tarea/02-busqueda-inteligente-expediente` | 1 | Sí, cuenta `Black918` |
| Daniel Santos Mendoza | 3. Resumen | `tarea/03-resumen-inteligente-expediente` | **0 propios**: los 2 commits de su rama son de `fabri` (`Black918`), incluido el del RAG | **No tiene commits** |
| Gerald Villafan Alonso | 4. Pronóstico | `tarea/04-pronostico-signos-vitales` | 9 en GitHub y 27 más en local, sin subir | Sí, cuenta `alonsogvg21-bit` |
| Jonathan Maldonado | Prototipo y atípicas (n8n) | `main` | 2 | Sí, cuenta `JhonMaldo` |

## Para todos

1. **Commits desde su propia cuenta**, pequeños y en varios días (no uno gigante al final). Mensajes en español que digan qué cambia y por qué.
2. **Revisar el correo de Git** antes de trabajar:
   ```bash
   git config user.email          # el correo que firmará los commits
   ```
   Ese correo debe estar en GitHub → *Settings* → *Emails*, verificado. Si no está, agregarlo: GitHub atribuye **también los commits anteriores** que usaban ese correo.
3. **No reescribir el historial** (`rebase`, `--amend` de commits ya subidos, cambiar fechas).
4. **Secretos fuera de Git:** contraseñas de MariaDB, tokens de Telegram o DuckDNS y llaves SSH van en `.env` (ignorado) o en Dokploy; en Git solo `.env.example`.
5. **Datos ficticios:** decirlo en la interfaz y en la documentación.
6. **Sección del manual:** cada quien agrega `docs/manual/modulo-<su-modulo>.md` (ver `docs/manual/modulo-pronostico.md` como ejemplo) y toma sus capturas de `docs/manual/evidencias.md`.

## Conexión a la MariaDB única

| Dato | Valor |
|---|---|
| Host | IP de la VPN del nodo de datos (`NODO_DATOS_VPN_IP` en `infra/inventario.env`; de ejemplo, `100.64.0.3`) |
| Puerto y base | `3306`, `medicontrol` |
| Contraseña | La entrega quien administra el nodo de datos. Nunca se sube a Git |
| Esquema, índices, vistas y permisos | `db/README.md` |
| Probarla en local | `db/compose.yaml` + `db/seed/generar.py` (300 pacientes, un año de datos) |

| Usuario | Módulo | Puede |
|---|---|---|
| `inasistencia` | Melanie | Leer `pacientes`, `citas` y `v_asistencia_paciente`; cambiar **solo** `citas.confirmacion`; `ALTER` solo en `citas` (temporal, ver su sección) |
| `expediente` | Fabrizio y Daniel | **Solo leer** `pacientes`, `v_pacientes_medico`, `antecedentes`, `alergias`, `medicamentos`, `laboratorios`, `consultas_previas`, `valoraciones`, `notas_soap` y `signos_vitales` |
| `automatizacion` | Jonathan | Leer `pacientes` y `signos_vitales`; cambiar **solo** `signos_vitales.es_atipica`; leer e insertar en `alertas` y cambiar `enviada_en` y `canal` |
| `pronostico` | Gerald | Leer `pacientes`, `v_pacientes_medico` y `signos_vitales`; insertar en `signos_vitales` |

**Pacientes:** la tabla de equivalencias completa está en `db/README.md`. Los ids numéricos 1-6 (Andrea López a Elena Díaz) no cambian. Los pacientes del RAG conservan su clave en `pacientes.clave` (`p01` a `p12`; Andrea es `p01` e id 1). Laura, Mateo, Sofía Pérez, Diego y Elena Díaz recibieron `p13` a `p17`. Del 18 al 300 son generados, la mitad de `rivera` y la mitad de `ortega`.

**Datos demo:** con la base única ningún módulo inserta sus propios datos. Se cargan una sola vez con `db/seed/generar.py`.

## Melanie Montes García · Predicción de inasistencia (TensorFlow) · SCRUM

1. **Que sus commits cuenten:** agregar `melanie-montes09@outlook.com` a su cuenta de GitHub (*Settings* → *Emails*) y verificarlo, o cambiar `git config user.email` al correo de su cuenta para los próximos commits. El primer commit (`Codex <codex@local>`), que trae casi todo el módulo, **no cuenta como suyo** en ningún caso: conviene que los siguientes cambios, desde su cuenta, sean sustanciales (conexión a la base única, evaluación, evidencias).
2. **Quitar el ALTER TABLE de inasistencia/app.py en un commit propio; después se retira el permiso ALTER.** La línea es:
   ```python
   cursor.execute("""ALTER TABLE citas ADD COLUMN IF NOT EXISTS confirmacion ...""")
   ```
   En la base única la columna ya existe. Con permisos mínimos, el usuario `inasistencia` fallaba con `ERROR 1142: ALTER command denied` (probado) y la API no arrancaba. Para que funcione hoy sin tocar su código, `db/migraciones/900_usuarios_modulos.sh` le da `ALTER` **solo sobre `citas`**, marcado como temporal. Cuando ella quite la línea, se borra ese `GRANT`. Su ruta de confirmación (`SELECT … FOR UPDATE` + `UPDATE`) ya funciona con sus permisos normales (probado con su usuario).
3. **Apuntar a la MariaDB única:** `DB_HOST` = IP de la VPN del nodo de datos, `DB_USER=inasistencia`, `DB_NAME=medicontrol`, y arrancar con **`CITAS_SEED_DEMO=0`** (su API lo recibe como `SEED_DEMO=0`). Ya está así en `infra/nodos/automatizacion/compose.yaml`. Sus servicios `citas-db` y `prediccion-citas` del `compose.yaml` de la raíz dejan de hacer falta.
4. **Su tabla `citas` se conserva igual**, incluida `confirmacion`. Se agregaron `medico_id` (opcional) y una llave foránea hacia `pacientes`. **Probado:** su consulta de variables (`FEATURE_QUERY`, agenda del 20 de noviembre) funciona sin cambios con el usuario `inasistencia`.
5. **Volver a entrenar y reportar el AUC** con los datos de la base única: 3,915 citas de 300 pacientes en un año (2,289 asistencias, 1,200 inasistencias y 313 cancelaciones), contra 960 de 6 pacientes en su demo.
6. **SCRUM:** evidencia del tablero físico (fotos con fecha de cada columna Pendiente, En proceso y Terminada, y de los post-its de cada integrante) y una sección en el manual.
7. Su sección del manual y sus capturas (agenda de recepción por Internet, entrenamiento de TensorFlow, AUC).

## Fabrizio Moreno Apaez · Búsqueda inteligente (RAG con Ollama)

1. **Mover las llamadas a Ollama del navegador a un backend** en el nodo de IA. Hoy `src/rag.js` llama a `/ollama` desde el navegador (proxy de Vite): en producción eso dejaría Ollama expuesto a Internet. En `infra/` ya está:
   - el servicio `rag` comentado en `infra/nodos/ia/compose.yaml` (puerto 8093; Ollama en `http://ollama:11434` dentro de la red de Docker, sin puerto publicado);
   - la ruta **`/api/rag/`** en NGINX (`infra/nube/nginx/medicontrol.conf`), con límite de 6 peticiones por minuto y espera de 190 s. **El nombre es una propuesta: confirmarlo o cambiarlo en NGINX.**
2. **Leer el expediente de MariaDB** en lugar de `src/pacientes-demo.js` e `src/historial-demo.js`, con el usuario `expediente`. Para no cambiar su lógica, usar `pacientes.clave` como id (`p01`…) y `v_pacientes_medico.medico_clave` como `medicoId` (`rivera`, `ortega`). Antecedentes, alergias, medicamentos, laboratorios y consultas previas están en sus tablas, una fila por elemento, con los mismos textos que tenía en JavaScript.
3. **Filtrar por médico en el servidor**, no en el navegador (hoy `pacientesAutorizados()` filtra en el navegador). Mientras no haya inicio de sesión real, el backend recibe el médico y nunca devuelve registros de pacientes de otro médico.
4. **Justificar los modelos** `nomic-embed-text` y `llama3.2` con datos: RAM o VRAM que ocupan, latencia y pruebas contra alucinaciones (preguntas cuya respuesta no está en el expediente, donde el modelo debe decir que no hay información en vez de inventar). Datos medidos en la prueba local del 24 de noviembre de 2026: `llama3.2` pesa 2.0 GB y `nomic-embed-text` 274 MB; la pregunta "¿Qué pacientes son alérgicos a la penicilina?" tardó 160 s la primera vez (cargando los modelos, en una computadora con poca RAM) y respondió bien: Rosa Martínez y Andrea López, sin Tomás Ruiz, que es de otro médico.
5. **No subir el trabajo de Daniel:** la rama de la Tarea 3 contiene el commit del RAG y el del resumen, los dos de `fabri`. Daniel debe hacer sus propios commits (ver su sección).
6. Su sección del manual y sus capturas.

## Daniel Santos Mendoza · Resumen inteligente (Ollama)

1. **Hacer sus propios commits desde su cuenta.** Hoy no tiene ninguno: el módulo de resumen (`src/resumen.js`) lo subió la cuenta `fabri` y su rama incluye también el commit del RAG. Lo más claro para el profesor es que Daniel haga desde su cuenta los cambios de esta lista (backend, lectura de MariaDB, pruebas y documentación).
2. **Backend en el nodo de IA**, igual que Fabrizio: servicio `resumen` (puerto 8094) en `infra/nodos/ia/compose.yaml` y ruta **`/api/resumen/`** en NGINX (nombre propuesto, por confirmar). El navegador ya no llama a `/ollama`.
3. **Leer de MariaDB** con el usuario `expediente` (las mismas tablas que el RAG) y **filtrar por médico en el servidor**.
4. **Justificar `llama3.2`** para resúmenes: RAM, latencia (en la prueba local, 4 s con el modelo ya cargado) y verificación de que el resumen solo diga lo que está en los registros (`verificarResumen()` ya marca afirmaciones sin cita; reportar cuántas veces ocurre).
5. Su sección del manual y sus capturas.

## Jonathan Maldonado · Lecturas atípicas (k-NN en n8n)

1. **Leer el historial de MariaDB** en lugar de recibirlo del navegador. Hoy el webhook recibe `{pulse, history}` desde `src/vitalwatch.js`; con la base única puede recibir solo el id de la medición o del paciente y leer las 30 frecuencias anteriores de `signos_vitales` con el usuario `automatizacion` (nodo MySQL de n8n).
2. **Marcar `es_atipica = TRUE`** en `signos_vitales` cuando la lectura sea atípica (su usuario solo puede cambiar esa columna). El pronóstico ya excluye esas filas y las cuenta en `mediciones_atipicas_excluidas`.
3. **Registrar en `alertas`** (`tipo = 'lectura_atipica'`, `signo_vital_id`, `mensaje`) y **mandar la alerta por Telegram o correo**; después, llenar `enviada_en` y `canal`. El token del bot o la contraseña del correo van en las credenciales de n8n, nunca en el JSON del flujo ni en Git.
4. **Correr en el nodo de automatización por la VPN:** ya está en `infra/nodos/automatizacion/compose.yaml`, con la telemetría de n8n apagada (`N8N_DIAGNOSTICS_ENABLED=false`) y `WEBHOOK_URL` con el dominio. NGINX solo publica `/api/vitalwatch/analyze` → `/webhook/vitalwatch-analyze`; el editor queda dentro de la VPN.
5. **Importar el flujo desde la interfaz** (*Import from File* → *Publish*). En n8n 2.0, `n8n import:workflow` rechaza el JSON del repositorio porque le falta `versionId`. Para importarlo por consola, conviene exportarlo de nuevo desde n8n 2.0, así lo incluye.
6. **Agregarse como Tarea 5 en `TAREAS.md`** (hoy dice "Por definir"), con su alcance y su rama.
7. Su sección del manual y sus capturas (flujo de n8n, una alerta recibida en Telegram o correo, `es_atipica` marcada en MariaDB).

## Gerald Villafan Alonso · Pronóstico de signos vitales · Esquema único de MariaDB

Hecho (ramas `transversal/esquema-mariadb`, `tarea/04-pronostico-signos-vitales` e `infra/despliegue`):

- Esquema único con migraciones, índices con `EXPLAIN`, vistas, usuarios por módulo, respaldo y datos masivos (`db/`).
- El pronóstico lee y escribe en MariaDB con el usuario `pronostico`, ya no inserta datos demo (equivale a `PRONOSTICO_SEED_DEMO=0` siempre) y sin `DB_HOST` responde 503.
- Entrada (`POST /api/pronostico/mediciones`), salida con latencia y `desde_cache`, LSTM de PyTorch, evaluación sobre MariaDB y `pronostico/EXPLICACION.md`.
- Infraestructura (`infra/`) y manual (`docs/manual/`).

Pendiente:

- Subir las ramas: hoy en GitHub solo está la primera versión de la Tarea 4 (PR #1). Seguir con commits en días distintos.
- Tomar las capturas de su módulo en la red real (`docs/manual/evidencias.md`).

## Equipo

1. **Repartir las responsabilidades transversales que faltan**, cada una con un responsable y sus commits:
   - Git y fusiones a `main` (revisar y aceptar los PR, resolver conflictos).
   - Despliegue en Dokploy (`infra/dokploy/README.md`).
   - Red: servidor en la nube, Headscale, NGINX y Certbot (`infra/nube/README.md`).
   - Ya asignadas: SCRUM (Melanie) y esquema de MariaDB (Gerald).
2. **Llenar `infra/inventario.env`** (IP pública, dominio, computadora y RAM de cada nodo) y confirmar la distribución de `infra/README.md`.
3. **Orden de fusión a `main` sugerido**, del que menos cambia `src/main.jsx` al que más:
   1. `transversal/esquema-mariadb` (no toca la app).
   2. `tarea/01-prediccion-inasistencia` (2 líneas de `main.jsx`) y `tarea/04-pronostico-signos-vitales` (9 agregadas y 3 cambiadas).
   3. `tarea/03-resumen-inteligente-expediente`, que ya incluye la 02 (100 líneas de `main.jsx`; la 02 sola cambia 58).
   4. `infra/despliegue`.
4. **Conflictos que ya se sabe que aparecen** (probados el 24 de noviembre en una rama de integración local; se resuelven conservando ambos lados):
   - `src/main.jsx`: los imports de la 01 y de la 03 caen en las mismas líneas. Dejar todos los imports.
   - `vite.config.js`: la ruta `/api/pronostico` y la ruta `/ollama` caen en el mismo lugar del objeto `proxy`. Dejar las dos y cuidar la llave `},` que cierra cada ruta.

   Con esa resolución pasaron las 34 pruebas de `npm test`, compiló y las cuatro tareas funcionaron con datos.
5. **Cuidado con `TAREAS.md`:** las ramas 01, 02 y 03 salen de un commit anterior a ese archivo, así que `git diff main..rama` lo muestra como "borrado". Una fusión normal **no** lo borra (esas ramas nunca lo tocaron), pero si en un conflicto alguien elige "quedarse con la versión de la rama" para todo, sí se perdería. Revisar que siga existiendo después de cada fusión.
