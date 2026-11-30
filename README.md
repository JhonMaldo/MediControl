# MediControl + VitalWatch

Prototipo local de React con un paciente y una cita de ejemplo. Los datos son ficticios y los cambios se guardan en el navegador. El selector de perfiles simula la experiencia de cada usuario. La aplicación no incorpora autenticación ni permisos de servidor y no debe usarse con expedientes reales.

## Ejecutar

```bash
npm install
npm run dev
```

Abre la dirección local que muestra Vite. Para generar la compilación estática, ejecuta `npm run build`.

## Ejecutar todo en local

Todo el proyecto en **una sola máquina** con Docker Compose: MariaDB, respaldo, pronóstico (Gerald), inasistencia (Melanie), n8n (Jonathan), Ollama para el RAG (Fabrizio) y el resumen (Daniel), el frontend compilado y NGINX como única puerta de entrada. Datos ficticios.

**Requisitos:** Docker Desktop (o Docker Engine con Compose v2), unos 25 GB libres en disco (imágenes y modelos; solo la imagen de Ollama pesa 8.5 GB) y al menos 5 GB de RAM para Docker. La primera construcción tarda unos 20 minutos.

**Pasos:**

1. Crea el archivo de contraseñas. `.env` no se sube a Git:
   ```bash
   cp .env.example .env
   ```
   Cambia todas las contraseñas (por ejemplo con `openssl rand -base64 24`). Revisa los puertos:
   - `HTTP_PORT`: puerto de la app en `127.0.0.1`. Por defecto 80; cámbialo si está ocupado (por ejemplo, por el Apache de XAMPP).
   - `N8N_EDITOR_PORT`: editor de n8n. En Windows con Hyper-V el 5678 suele estar reservado; compruébalo con `netsh interface ipv4 show excludedportrange protocol=tcp` y usa otro (por ejemplo 5990).
   - `OLLAMA_DESTINO`: a qué Ollama manda NGINX el RAG y el resumen. Por defecto `ollama:11434` (el contenedor). En computadoras con menos de 16 GB de RAM usa `host.docker.internal:11434` (Ollama instalado en Windows); ver **Antes de la demo**.
   - **En la computadora de Gerald** se usa `HTTP_PORT=80` (estaba libre), `N8N_EDITOR_PORT=5990` (Windows reserva el rango 5635-5734) y `OLLAMA_DESTINO=host.docker.internal:11434` (7.2 GB de RAM).
2. Construye y levanta todo:
   ```bash
   docker compose up -d --build
   docker compose ps          # espera a que todos digan (healthy); inasistencia tarda ~2 min porque entrena
   ```
   La base se crea sola con el esquema único y los datos históricos ficticios (300 pacientes, un año). Para usar datos reales: `DATOS_DEMO=0` en `.env` antes del primer arranque.
3. Descarga los modelos de Ollama (una sola vez, ~2.3 GB):
   ```bash
   docker compose exec ollama ollama pull nomic-embed-text
   docker compose exec ollama ollama pull llama3.2
   ```
4. Importa y publica el flujo de n8n (una sola vez):
   1. Abre `http://127.0.0.1:<N8N_EDITOR_PORT>` y crea la cuenta local del editor (sin marcar la casilla de novedades).
   2. Crea un flujo nuevo, abre el menú **…** de arriba a la derecha y elige **Import from File…** → `n8n/vitalwatch-anomalias.json`.
   3. Pulsa **Save** y después **Publish** (confirma en el diálogo).

   Por línea de comandos no funciona: n8n 2.0 rechaza el JSON del repositorio porque le falta `versionId`.
5. Abre **http://localhost** (o `http://localhost:<HTTP_PORT>`).

### Antes de la demo

En la computadora de la demostración, unos minutos antes:

1. **Abre Ollama de Windows** (menú Inicio → Ollama) si usas `OLLAMA_DESTINO=host.docker.internal:11434`. Comprueba que tiene los modelos con `ollama list` (`nomic-embed-text` y `llama3.2`; si falta alguno, `ollama pull <modelo>`).
2. **Revisa si usa GPU o CPU:** haz una pregunta y ejecuta `ollama ps`. La columna `PROCESSOR` dice `100% GPU` o `100% CPU`. Con CPU funciona, pero más lento; si la laptop está en ahorro de energía o desconectada, conéctala y usa el modo de máximo rendimiento.
3. **Calienta el modelo:** como médico, en **Expediente → Preguntar**, haz una pregunta de prueba y genera un resumen. La primera respuesta carga el modelo (cerca de un minuto); después responde en 20-30 s. El modelo se queda cargado unos minutos sin uso.
4. **Cierra otros programas** (navegadores con muchas pestañas, editores pesados, otras máquinas virtuales) para dejar memoria libre.
5. Corre `bash infra/comprobaciones.sh --local` y confirma **0 FALLA**.

**Qué hay detrás de NGINX** (`infra/local/nginx/medicontrol.conf`):

| Ruta | Servicio | Módulo |
|---|---|---|
| `/` | `frontend:80` | App React compilada |
| `/api/pronostico/` | `pronostico:8080` | Pronóstico de signos vitales (Gerald) |
| `/api/inasistencia` | `inasistencia:8080` | Predicción de inasistencia (Melanie) |
| `/api/vitalwatch/analyze` | `n8n:5678/webhook/vitalwatch-analyze` | Lecturas atípicas (Jonathan) |
| `/ollama/api/embed`, `/ollama/api/chat` (solo POST) | `OLLAMA_DESTINO`: `ollama:11434` (contenedor) o `host.docker.internal:11434` (Ollama de Windows) | **Temporal**: el RAG y el resumen llaman a Ollama desde el navegador; se quitará cuando tengan backend. Cualquier otra ruta de Ollama (listar, descargar o borrar modelos) da 404 |

Solo se publican dos puertos, ambos en `127.0.0.1`: el de NGINX y el del editor de n8n. MariaDB, Ollama y las APIs no publican ninguno: se alcanzan por nombre de servicio dentro de la red de Docker. Cada módulo entra a MariaDB con su propio usuario y permisos mínimos (`db/README.md`).

**Comprobar y apagar:**

```bash
bash infra/comprobaciones.sh --local   # imprime usuario@hostname, el estado de los contenedores y prueba cada ruta
docker compose stop                    # apagar sin borrar nada
docker compose down -v                 # borrar contenedores Y datos (base, modelos y n8n)
```

**Ollama en computadoras con poca RAM.** Con Ollama dentro de Docker, en la computadora de Gerald (7.2 GB de RAM, 4.3 GB para Docker) una respuesta de `llama3.2` tardó 561 s con todos los servicios encendidos y NGINX la cortaba a los 300 s: Windows mandaba casi toda la memoria de la máquina virtual de Docker a disco. Por eso ahí se usa el Ollama instalado en Windows con `OLLAMA_DESTINO=host.docker.internal:11434`: la pregunta del RAG tarda unos 20-50 s y el resumen 30-45 s, por la misma ruta `/ollama/` y con las mismas restricciones. El contenedor de Ollama sigue en el compose y es el destino por defecto en una computadora con más memoria. Detalle y números en `docs/manual/arquitectura.md`.

El diseño para producción (VPN, servidor en la nube, Dokploy y nodos separados) sigue en `infra/` y en `docs/manual/arquitectura.md`.

Las secciones de cada módulo más abajo describen además cómo se probaba cada rama por separado (perfiles de Compose y puertos 8091, 8092 o 5678 que ya no existen en el compose integrado). Para la entrega, usa esta sección.

## Recorrido de demostración

En la pantalla de inicio de sesión, selecciona un perfil y pulsa **Iniciar sesión**. Puedes cambiar de perfil desde la barra superior.

1. Cambia a **Recepción / Enfermería**, abre la cita de Andrea López y registra su llegada.
2. Captura los signos vitales, la somatometría y los síntomas. Guarda la valoración.
3. Cambia a **Médico**, abre la cita, revisa la valoración y guarda los cuatro campos de la nota SOAP.
4. Vuelve al perfil **Paciente** para consultar las indicaciones en **Mis citas**. En **VitalWatch** puedes registrar mediciones manuales y consultar el historial. En **Notas privadas** puedes guardar anotaciones personales de prueba.

El expediente muestra la valoración y la consulta registradas. Los apartados de antecedentes, alergias, medicamentos, resultados y documentos sirven como referencia visual para una versión posterior.

## Pronóstico de tendencias de signos vitales

**Responsable de la tarea:** Gerald Villafan Alonso.

Un modelo local de series de tiempo analiza el historial de cada paciente (frecuencia cardíaca, presión sistólica y diastólica, temperatura y saturación de oxígeno) y estima la tendencia de los próximos días con un margen de incertidumbre del 90 %. Es apoyo para el seguimiento médico, **no un diagnóstico**. Los datos son ficticios.

**Recorrido de extremo a extremo:**

1. **Entrada:** en **Paciente → VitalWatch** o en la **valoración de enfermería** se capturan frecuencia, presión y, opcionales, temperatura y saturación. La app llama a `POST /api/pronostico/mediciones`, que valida y guarda en la tabla `signos_vitales` de la MariaDB única. Después se sigue llamando al análisis de atípicas de n8n igual que antes.
2. **Proceso:** la API lee el historial del paciente en MariaDB, arma la serie diaria, entrena el modelo elegido con los últimos 180 días y verifica el resultado con las reglas R0-R6.
3. **Salida:** el panel **Tendencia de signos vitales** (en VitalWatch, fijo en Andrea López, y en **Médico → Expediente → Signos**, con los pacientes de la Dra. Rivera) se vuelve a pedir solo y muestra la nueva medición, la proyección, el modelo usado y la latencia. Si la API no responde, la medición queda en el navegador con el botón **Reintentar envío**.

**Levantarlo:** forma parte de `docker compose up -d --build` (ver **Ejecutar todo en local**). La API no publica puerto: se usa por NGINX en `http://localhost/api/pronostico/`, entra a MariaDB con el usuario `pronostico` y carga las 5 redes LSTM al arrancar (`docker compose logs pronostico`).

Para desarrollar el frontend con Vite contra la API, levanta la base de `db/compose.yaml` (puerto 3307) y la API sin Docker como se indica abajo; Vite reenvía `/api/pronostico` a `http://127.0.0.1:8092` (o a `PRONOSTICO_API_ORIGIN`).

**Sin Docker** (la API en Python, contra la misma base):

```bash
cd pronostico
python -m venv .venv && .venv/Scripts/activate   # en Linux o macOS: source .venv/bin/activate
pip install -r requirements.txt
DB_HOST=127.0.0.1 DB_PORT=3307 DB_USER=pronostico DB_PASSWORD=... uvicorn app:app --port 8092
python -m pytest            # pruebas (usan datos ficticios en memoria, no necesitan MariaDB)
```

Sin `DB_HOST` la API responde 503: nunca muestra datos de demostración por accidente. El modo en memoria (`PRONOSTICO_MODO_DEMO=1`) existe solo para las pruebas. La API ya no inserta datos demo al arrancar; los datos históricos se cargan una vez con `db/seed/generar.py`.

### API

| Ruta | Respuesta |
|---|---|
| `GET /api/pronostico/salud` | `{"estado": "ok", "modulo": "pronostico", "origen_datos": "mariadb"}` (`"sin_configurar"` si falta `DB_HOST`) |
| `GET /api/pronostico/pacientes?medico=rivera` | `[{"id": 1, "nombre": "Andrea López"}, …]`. Sin `medico`, todos |
| `POST /api/pronostico/mediciones` | Guarda una medición. 201 con la medición guardada; 422 con `error` y `detalles` en español |
| `GET /api/pronostico/pacientes/{id}?horizonte=7` | Los 5 signos del paciente, con la regla R6 aplicada |
| `GET /api/pronostico/pacientes/{id}/signos/{signo}?horizonte=7&modelo=` | Un signo. `modelo` es opcional: `base`, `arima` o `prophet` |

El horizonte va de 1 a 30 días (la interfaz ofrece 3, 7 y 14). Un signo, horizonte o modelo no válidos reciben 400, un paciente inexistente recibe 404 y una base de datos inaccesible recibe 503.

El POST revisa que el paciente exista, que la fecha sea válida y no esté en el futuro, que el origen sea `paciente` o `enfermeria`, que cada signo esté en su rango posible (frecuencia y presiones como enteros), que la sistólica y la diastólica vengan juntas y que la sistólica sea mayor. Temperatura y saturación son opcionales.

**Caché y latencia.** La llave de la caché es paciente, signo, horizonte, modelo, número de mediciones, última `medido_en` y número de atípicas; se obtiene con una consulta ligera que resuelve el índice, sin leer el historial. Una medición nueva cambia la llave y obliga a recalcular. Cada respuesta trae `desde_cache` y `segundos_calculo` (lo que tardó esa respuesta, incluida la lectura de MariaDB), y el panel los muestra: "calculado en 0.92 s" o "respuesta desde caché en 6 ms".

Metas por signo y petición: **menos de 2 s sin caché y menos de 100 ms con caché** (percentil 95). Medido con `python medir_latencia.py` sobre la base con 300 pacientes (20 pacientes al azar × 5 signos, resultado en `pronostico/resultados/latencia.json`):

| Signo | Sin caché, mediana / p95 | Con caché, mediana / p95 |
|---|---:|---:|
| Frecuencia cardíaca | 0.85 s / 1.15 s | 6.1 ms / 6.8 ms |
| Presión sistólica | 0.87 s / 1.05 s | 5.8 ms / 8.2 ms |
| Presión diastólica | 0.79 s / 1.01 s | 6.4 ms / 7.8 ms |
| Temperatura | 1.10 s / 1.33 s | 6.4 ms / 8.0 ms |
| Saturación de oxígeno | 0.91 s / 1.04 s | 6.1 ms / 7.7 ms |

Con los modelos elegidos (ARIMA en cuatro signos y LSTM en diastólica, que pronostica en 4 ms), la medición repetida da p95 de 1.35 s sin caché y 10.5 ms con caché. Para llegar ahí se hicieron dos cambios medidos. (1) Abrir una conexión a MariaDB costaba ~130 ms, casi todo en preparar el cifrado TLS, y la consulta de la caché solo 2 ms: ahora cada hilo de la API reutiliza su conexión (con `autocommit`, para ver siempre las mediciones nuevas). (2) Con un año completo ARIMA pasaba de 2 s; los modelos se entrenan con los últimos 180 días, suficiente para proyectar una o dos semanas. La primera petición después de arrancar la API tarda más porque carga las librerías.

```bash
curl -f http://localhost/api/pronostico/salud
curl -f 'http://localhost/api/pronostico/pacientes?medico=rivera'
curl -f 'http://localhost/api/pronostico/pacientes/4/signos/temperatura?horizonte=3'
curl -f 'http://localhost/api/pronostico/pacientes/2?horizonte=7'
```

Respuesta real de la tercera consulta contra la MariaDB única (Sofía Pérez, temperatura), pedida por segunda vez, por eso `desde_cache` es `true`. Aquí solo se muestran los últimos 3 días del historial; la API devuelve los 365. `segundos_calculo` cambia en cada ejecución:

```json
{
  "paciente_id": 4,
  "paciente": "Sofía Pérez",
  "signo": "temperatura",
  "nombre": "Temperatura",
  "unidad": "°C",
  "rango_referencia": [36.0, 37.5],
  "nivel_confianza": 0.9,
  "horizonte": 3,
  "historial": [
    {"fecha": "2026-11-17", "valor": 38.3},
    {"fecha": "2026-11-18", "valor": null},
    {"fecha": "2026-11-19", "valor": 38.5}
  ],
  "pronostico": [
    {"fecha": "2026-11-20", "valor": 38.5, "inferior": 38.25, "superior": 38.75},
    {"fecha": "2026-11-21", "valor": 38.5, "inferior": 38.15, "superior": 38.85},
    {"fecha": "2026-11-22", "valor": 38.5, "inferior": 38.07, "superior": 38.93}
  ],
  "modelo_usado": "arima",
  "descripcion_modelo": "ARIMA(0, 1, 0) tendencia='n'",
  "advertencias": [
    {
      "regla": "R5",
      "tipo": "aviso",
      "mensaje": "Revisar en consulta: la tendencia proyectada termina en 38.5 °C, por encima del rango de referencia (36.0-37.5)."
    }
  ],
  "calidad_datos": {
    "dias_totales": 365,
    "dias_con_dato": 293,
    "porcentaje_huecos": 19.7,
    "valores_descartados": 0,
    "mediciones_atipicas_excluidas": 0
  },
  "nota": "Proyección estadística de apoyo para el seguimiento del paciente. No es un diagnóstico.",
  "desde_cache": true,
  "segundos_calculo": 0.006
}
```

### Evaluación de los modelos

`pronostico/evaluar_modelos.py` compara cuatro modelos con validación de origen móvil y **partición cronológica**: 4 fechas de corte comunes a todos los pacientes (los últimos 4 bloques de 7 días); en cada corte los modelos se entrenan solo con datos anteriores, pronostican 7 días y se comparan con lo registrado. Los resultados se guardan en `pronostico/resultados/evaluacion.csv` y `pronostico/resultados/modelo_elegido.json`, que el servicio lee al responder (si no existe, usa ARIMA).

- **base:** promedio de los últimos 3 valores. Con 7 se quedaba atrás cuando un signo empieza a subir, como en la fiebre.
- **arima** (statsmodels): p ∈ {0, 1, 2}, q ∈ {0, 1}, d=0 con tendencia `c` o d=1 con tendencia `n` o `t`. Gana el de menor AIC.
- **prophet:** banda del 90 %, estacionalidad semanal con 21 días o más, `changepoint_prior_scale=0.05`.
- **lstm** (PyTorch 2.14.1, CPU): una red global por signo, entrenada con todos los pacientes; banda calibrada con los cuantiles de los residuos en 14 días que la red no ve. Los pesos (27 KB cada uno) están en `pronostico/modelos_entrenados/` y se regeneran con `python entrenar_lstm.py`. Detalle en `pronostico/EXPLICACION.md`.

**Regla de elección por signo:** el menor MAE con una cobertura de la banda de al menos 75 % y sin más rechazos que el base. Si ninguno cumple, se usa el base.

Evaluación del 2026-11-28 leyendo la **MariaDB única** (`"origen_datos": "mariadb"`): 40 pacientes (los 6 de la demostración y 34 al azar con semilla 46), cortes 2026-10-22, 2026-10-29, 2026-11-05, 2026-11-12, 152 ejercicios por signo y modelo (unos 800 valores comparados). La LSTM se reentrenó en cada corte con los 300 pacientes (19 minutos en total); su "tiempo por pronóstico" no incluye ese entrenamiento, que se hace una sola vez y fuera de línea (unos 60 s por signo). La corrida completa tardó 37 minutos. En **negritas**, el modelo elegido.

| Signo | Modelo | MAE | RMSE | Cobertura | Rechazos | Tiempo por pronóstico | Mejora vs. base |
|---|---|---:|---:|---:|---:|---:|---:|
| Frecuencia cardíaca | base | 4.365 | 5.476 | 88.2 % | 0.0 % | 8 ms | 0.0 % |
| Frecuencia cardíaca | **arima** | 3.703 | 4.787 | 87.7 % | 0.0 % | 0.96 s | 15.1 % |
| Frecuencia cardíaca | prophet | 3.889 | 5.076 | 83.1 % | 0.0 % | 0.29 s | 10.9 % |
| Frecuencia cardíaca | lstm | 3.747 | 4.893 | 89.3 % | 0.0 % | 4 ms | 14.2 % |
| Presión sistólica | base | 4.842 | 6.104 | 90.8 % | 0.0 % | 9 ms | 0.0 % |
| Presión sistólica | **arima** | 4.197 | 5.295 | 91.0 % | 0.0 % | 0.94 s | 13.3 % |
| Presión sistólica | prophet | 4.472 | 5.605 | 85.1 % | 0.0 % | 0.27 s | 7.6 % |
| Presión sistólica | lstm | 4.267 | 5.379 | 90.6 % | 0.0 % | 4 ms | 11.9 % |
| Presión diastólica | base | 3.362 | 4.222 | 92.6 % | 0.0 % | 8 ms | 0.0 % |
| Presión diastólica | arima | 2.872 | 3.613 | 90.9 % | 0.7 % | 0.94 s | 14.6 % |
| Presión diastólica | prophet | 3.103 | 3.874 | 86.7 % | 0.0 % | 0.27 s | 7.7 % |
| Presión diastólica | **lstm** | 2.921 | 3.647 | 90.9 % | 0.0 % | 4 ms | 13.1 % |
| Temperatura | base | 0.176 | 0.238 | 85.6 % | 0.0 % | 8 ms | 0.0 % |
| Temperatura | **arima** | 0.148 | 0.230 | 86.9 % | 0.0 % | 1.33 s | 15.8 % |
| Temperatura | prophet | 0.172 | 0.254 | 74.9 % | 0.7 % | 0.28 s | 2.1 % |
| Temperatura | lstm | 0.157 | 0.249 | 88.2 % | 0.0 % | 4 ms | 10.3 % |
| Saturación de oxígeno | base | 0.869 | 1.100 | 88.8 % | 0.0 % | 8 ms | 0.0 % |
| Saturación de oxígeno | **arima** | 0.742 | 0.961 | 86.6 % | 0.0 % | 1.02 s | 14.6 % |
| Saturación de oxígeno | prophet | 0.815 | 1.047 | 79.2 % | 0.0 % | 0.28 s | 6.2 % |
| Saturación de oxígeno | lstm | 0.760 | 0.984 | 89.6 % | 0.0 % | 4 ms | 12.5 % |

| Signo | Modelo elegido | Motivo |
|---|---|---|
| Frecuencia cardíaca | arima | Menor MAE entre los aptos (3.703, cobertura 87.7 %, mejora vs base 15.1 %) |
| Presión sistólica | arima | Menor MAE entre los aptos (4.197, cobertura 91.0 %, mejora vs base 13.3 %) |
| Presión diastólica | lstm | Menor MAE entre los aptos (2.921, cobertura 90.9 %, mejora vs base 13.1 %); no aptos: arima (cobertura 90.9 %, rechazos 0.7 %) |
| Temperatura | arima | Menor MAE entre los aptos (0.148, cobertura 86.9 %, mejora vs base 15.8 %); no aptos: prophet (cobertura 74.9 %, rechazos 0.7 %) |
| Saturación de oxígeno | arima | Menor MAE entre los aptos (0.742, cobertura 86.6 %, mejora vs base 14.6 %) |

**Qué dicen los resultados:**
- **ARIMA tuvo el menor error en los cinco signos.** Se equivoca entre 13 % y 16 % menos que el modelo base.
- **La LSTM quedó en segundo lugar en los cinco signos, muy cerca de ARIMA** (entre 1 % y 6 % más de error). A cambio, su banda es la mejor calibrada (cobertura de 88-91 %, la más cercana al 90 % prometido) y pronostica en 4 ms contra ~1 s de ARIMA, unas 250 veces más rápido, porque ya está entrenada.
- **Presión diastólica: ganó la LSTM por la regla de rechazos, no por el error.** ARIMA tuvo un error un poco menor (2.872 contra 2.921 mmHg, 1.7 %), pero en 1 de 152 ejercicios una regla de coherencia rechazó su pronóstico (0.7 %) y el modelo base no tuvo ninguno. La regla dice "no más rechazos que el base", así que ARIMA quedó fuera en ese signo. Se respetó la regla tal como se definió antes de ver los resultados: cambiarla después para que gane otro modelo sería acomodar la evaluación.
- **Prophet** mejoró respecto a la evaluación con datos demo (ahora tiene un año de historia), pero siguió por detrás de ARIMA y de la LSTM en los cinco signos, y en temperatura quedó descalificado (cobertura 74.9 %, menos del 75 %).
- **El base** es el más rápido y su banda cubre bien, pero es el que más se equivoca.
- Ningún modelo tuvo problemas de coherencia graves: el único con rechazos fue ARIMA en diastólica (0.7 %) y Prophet en temperatura (0.7 %).

**Comparación con la evaluación anterior** (6 pacientes, 120 días, datos en memoria): entonces ARIMA ganó los cinco signos y no había LSTM. Con 300 pacientes y un año en MariaDB, ARIMA sigue siendo el más preciso, y la LSTM, que necesita muchos ejemplos para aprender, pasó a ser competitiva: con datos de 6 pacientes no habría tenido con qué entrenar.

**Por qué este modelo final:** ARIMA para frecuencia, sistólica, temperatura y saturación, porque es el de menor error con una banda confiable y sin rechazos. LSTM para diastólica, porque ARIMA tuvo un rechazo y la regla prioriza la coherencia sobre una diferencia de error de 1.7 %. Si el profesor pregunta si la LSTM "perdió": perdió en error por poco en cuatro signos, ganó en calibración de la banda y en velocidad, y la regla definida de antemano la eligió en un signo.

### Reglas de coherencia

Se aplican antes de mostrar cualquier pronóstico. Si una proyección se rechaza o el modelo falla, se usa el modelo base y se avisa. Cada advertencia lleva `regla`, `tipo` y `mensaje`.

| Regla | Condición | Resultado |
|---|---|---|
| R0 | Menos de 14 días con dato | `sin_pronostico`: "Sin proyección para este signo" con el motivo |
| R1 | Algún valor proyectado fuera del rango posible | `rechazo`, se usa el base |
| R2 | El primer valor se aleja del promedio de los últimos 3 registros más de 4 × mediana de la variación diaria + 0.5 × desviación estándar | `rechazo`, se usa el base |
| R3 | Valor y banda fuera del rango posible | Se recortan al rango posible |
| R4 | El ancho de la banda supera 1.5 veces el rango del último mes | `aviso` de poca precisión |
| R5 | El valor final queda fuera del rango de referencia | `aviso` "Revisar en consulta" |
| R6 | La sistólica proyectada no es mayor que la diastólica | `rechazo` de ambas, se usa el base |

Rangos posibles y de referencia: frecuencia 30-220 / 60-100 lpm, sistólica 60-260 / 90-130 mmHg, diastólica 30-160 / 60-85 mmHg, temperatura 33-43 / 36.0-37.5 °C y saturación 70-100 / 95-100 %. Los valores fuera del rango posible (por ejemplo, una temperatura de 365) se toman como errores de captura y se descartan. Las series se agrupan por día y los días sin medición quedan vacíos, sin interpolar.

### Relación con la detección de lecturas atípicas

La tabla `signos_vitales` tiene la columna `es_atipica`. La marca el módulo de lecturas atípicas de n8n. Este módulo no detecta atípicas: solo excluye las filas que ya llegan marcadas y las cuenta en `calidad_datos.mediciones_atipicas_excluidas`. Así, una lectura que el equipo ya identificó como atípica no desvía la tendencia. En los datos generados hay 305 mediciones marcadas; Andrea López tiene dos.

### Cargar datos reales

El esquema está en `db/migraciones/` y los datos se cargan en la MariaDB única (ver `db/README.md`). La API de pronóstico no inserta datos propios: solo lee `signos_vitales` y guarda las mediciones que llegan por el POST. Con un historial distinto, conviene repetir la evaluación sobre esos datos con `python evaluar_modelos.py` (con las variables `DB_*` apuntando a la base) y volver a construir la imagen para que lleve el nuevo `resultados/modelo_elegido.json`.

### Seguridad y limitaciones

- El prototipo no tiene autenticación. Por eso la API no publica puerto: solo se alcanza a través de NGINX (en producción, por la VPN). En producción, esta API debe ir detrás del backend, que valida la sesión y el rol. El backend también debe garantizar que un paciente solo consulte su propio historial.
- El horizonte útil es corto. Más allá de unos días, la banda se ensancha y la proyección tiende al nivel reciente.
- El modelo no anticipa cambios que todavía no empiezan. Solo prolonga lo que ya se ve en el historial.
- La primera petición de cada combinación tarda más: alrededor de 1 segundo por signo con ARIMA, unos 2 con Prophet y unos 4 para los 5 signos de un paciente. Las siguientes salen de la caché.
- Temperatura y saturación son opcionales en los formularios: si casi nadie las captura, sus series tendrán más huecos y menos pronósticos.
- Los datos son ficticios y las cifras de la evaluación dependen de ellos.

Post-it para el tablero físico: **Pronóstico de signos vitales — Gerald Villafan Alonso**. La verificación consiste en levantar MariaDB y la API, revisar la tendencia en VitalWatch y en el expediente, y comparar con la evaluación.

## Detección de lecturas atípicas con n8n

VitalWatch guarda cada lectura y envía la frecuencia cardíaca y hasta 30 frecuencias anteriores de la misma paciente a n8n. El flujo valida la entrada, calibra el patrón personal y evalúa la lectura con dos criterios. Usa un modelo no supervisado de dos vecinos más cercanos (k-NN) para medir la similitud local, y la mediana y la desviación absoluta mediana (MAD) para medir la separación respecto al patrón general. Clasifica una lectura como atípica cuando ambos criterios coinciden. Con menos de cuatro lecturas previas informa que necesita más historial. El rombo rojo indica una desviación respecto al patrón personal y sirve para revisar la lectura. Esta demo utiliza datos ficticios.

El último nodo devuelve la clasificación, una explicación, el tamaño de la muestra y, cuando hay historial suficiente, las distancias y los umbrales usados. React utiliza el campo `status` para marcar el punto en la gráfica.

Si ya instalaste una versión anterior del flujo, desactiva su publicación antes de publicar la nueva. Ambas versiones usan la misma ruta de webhook. Puedes renombrar el flujo anterior para identificarlo al importar la nueva versión.

### Arrancar la automatización

1. Desde la carpeta del proyecto, ejecuta `docker compose up -d`.
2. Abre `http://localhost:5678` y configura el usuario local de n8n en el primer arranque. Crea un flujo e importa [vitalwatch-anomalias.json](n8n/vitalwatch-anomalias.json) con **Import from File**. Guarda y pulsa **Publish** para habilitar la URL de producción.
3. Arranca o reinicia React con `npm run dev`. Vite reenvía la solicitud al webhook local. Si n8n está en otra dirección, inicia Vite con `N8N_ORIGIN=http://host:puerto npm run dev`.
4. Desde el perfil **Paciente**, abre **VitalWatch** y registra una frecuencia de **105 lpm** con fecha igual o posterior a la última del historial inicial. Usa, por ejemplo, 120/80 mmHg para completar el formulario. Con los cuatro valores iniciales de la demo debe aparecer **Atípica** junto a la lectura y un rombo rojo en la gráfica.

Si el puerto 5678 ya está ocupado por la instancia donde publicaste el flujo, usa esa instancia y omite Docker Compose. Si quieres una instancia separada, ejecuta `N8N_HOST_PORT=5679 docker compose up -d`, abre `http://localhost:5679` e importa y publica el flujo en esa instancia. Inicia React con `N8N_ORIGIN=http://127.0.0.1:5679 npm run dev`.

Si n8n está apagado o el flujo no está publicado, la lectura se guarda y muestra **Análisis no disponible** con opción de reintentar. La configuración de Compose desactiva el guardado del contenido de las ejecuciones. Si sirves `dist` fuera de Vite, configura el servidor para reenviar `POST /api/vitalwatch/analyze` a `/webhook/vitalwatch-analyze` de n8n.

Puedes comprobar el webhook publicado con estos datos ficticios:

```bash
curl --fail-with-body http://127.0.0.1:5678/webhook/vitalwatch-analyze \
  -H 'Content-Type: application/json' \
  -d '{"pulse":105,"history":[74,79,72,76]}'
```

Se espera una respuesta JSON con `"status":"atypical"`, `"direction":"above"` y los detalles de ambos criterios en `evidence`. El flujo usa la [URL de producción del nodo Webhook](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.webhook/). Ejecuta `npm test` para verificar el código exportado del nodo de n8n y el contrato del cliente sin levantar Docker.

## Predicción de inasistencia a citas

**Responsable de la tarea:** Melanie Montes García.

En **Recepción / Enfermería → Citas del día**, el panel **Prioridad de confirmación** muestra las citas programadas de la fecha seleccionada ordenadas por probabilidad estimada de inasistencia.

1. Ejecuta `docker compose --profile inasistencia up -d --build prediccion-citas`.
2. Revisa `docker compose logs -f prediccion-citas` hasta que indique que la API está disponible. El servicio crea el histórico ficticio en MariaDB cuando la tabla está vacía y entrena TensorFlow al arrancar.
3. Ejecuta `npm run dev` y abre la agenda del **20 de noviembre de 2026**. También puedes consultar `curl -f 'http://127.0.0.1:8091/api/inasistencia?fecha=2026-11-20'`.

La API `GET /api/inasistencia?fecha=AAAA-MM-DD` devuelve la fecha y una lista `citas` ordenada de mayor a menor probabilidad, con `id`, `paciente`, `hora` y `probabilidad` (entre 0 y 1). Una fecha inválida recibe 400 y una base de datos inaccesible recibe 503. Las predicciones corresponden al panel de MariaDB. El recorrido original de valoración y consulta usa sus propios datos de demostración.

El modelo aprende con citas que terminaron en asistencia o inasistencia. Las cancelaciones previas sí se cuentan entre las variables; solo se incluyen eventos resueltos antes de reservar cada cita. El 20 % cronológicamente más reciente se reserva para evaluar AUC cuando contiene ambas clases. Las cifras de la demo provienen de datos sintéticos. Para probar otro historial, usa el esquema de `inasistencia/schema.sql`, carga registros compatibles y arranca con `CITAS_SEED_DEMO=0`.

### Tablero físico del equipo

Melanie coordina el seguimiento con tres columnas: **Pendiente**, **En proceso** y **Terminada**. Cada post-it lleva el nombre de la actividad y su responsable. Mueve el post-it al iniciar o terminar la actividad y registra qué falta verificar. Para esta tarea, el post-it puede decir **Predicción de inasistencia — Melanie Montes García**. La verificación consiste en levantar MariaDB y TensorFlow y revisar la agenda de recepción.
