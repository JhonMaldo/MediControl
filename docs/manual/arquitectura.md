# Arquitectura de MediControl + VitalWatch

El proyecto se entrega **en una sola máquina con Docker Compose**, con NGINX como única puerta de entrada (sección 1). El diseño distribuido con VPN, servidor en la nube y Dokploy se conserva como **diseño para producción** (sección 2). Datos ficticios.

## 1. Arquitectura local (entrega)

Un solo `docker compose up -d --build` levanta los 8 servicios en una red de Docker. Se hablan por **nombre de servicio** (`mariadb`, `ollama`…). Desde fuera de Docker solo se alcanzan dos puertos, ambos en `127.0.0.1`: el de NGINX y el del editor de n8n.

```mermaid
flowchart LR
  subgraph pc["PC con Docker Desktop"]
    navegador["Navegador<br/>localhost:80"]
    editor["Navegador<br/>editor de n8n :5990"]
    subgraph red["Red del compose"]
      nginx["nginx :80<br/>única puerta de entrada<br/>127.0.0.1:80"]
      frontend["frontend :80<br/>React compilado"]
      pronostico["pronostico :8080<br/>ARIMA + LSTM PyTorch"]
      inasistencia["inasistencia :8080<br/>TensorFlow"]
      n8n["n8n :5678<br/>lecturas atípicas"]
      ollama["ollama :11434<br/>nomic-embed-text · llama3.2"]
      mariadb[("mariadb :3306<br/>base única")]
      respaldo["respaldo<br/>mariadb-dump"]
    end
  end

  navegador -- "HTTP 127.0.0.1:80" --> nginx
  editor -- "127.0.0.1:5990" --> n8n
  nginx -- "/" --> frontend
  nginx -- "/api/pronostico/" --> pronostico
  nginx -- "/api/inasistencia" --> inasistencia
  nginx -- "/api/vitalwatch/analyze" --> n8n
  nginx -. "/ollama/ (temporal)" .-> ollama
  pronostico -- "usuario pronostico" --> mariadb
  inasistencia -- "usuario inasistencia" --> mariadb
  respaldo -- "usuario respaldo" --> mariadb
```

**Cómo leerlo:** la línea punteada es la ruta temporal `/ollama/` (solo deja pasar `POST /ollama/api/embed` y `POST /ollama/api/chat`; lo demás da 404): hoy el RAG y el resumen llaman a Ollama desde el navegador; cuando tengan backend, ese backend irá entre NGINX y Ollama, y leerá el expediente de MariaDB con el usuario `expediente`. n8n todavía no usa MariaDB (recibe el historial desde el navegador).

### Servicios y puertos en local

| Servicio | Dentro de Docker | Fuera de Docker | Usuario de MariaDB | Responsable |
|---|---|---|---|---|
| `nginx` | `:80` | **`127.0.0.1:${HTTP_PORT}`** (80 en la computadora de Gerald) | — | Equipo |
| `frontend` | `frontend:80` | — | — | Equipo |
| `pronostico` | `pronostico:8080` | — | `pronostico` | Gerald |
| `inasistencia` | `inasistencia:8080` | — | `inasistencia` | Melanie |
| `n8n` | `n8n:5678` | **`127.0.0.1:${N8N_EDITOR_PORT}`**, solo el editor (5990 en la computadora de Gerald: Windows reserva 5635-5734 para Hyper-V) | — (pendiente: `automatizacion`) | Jonathan |
| `ollama` | `ollama:11434` | — | — | Fabrizio y Daniel. Es el destino por defecto de `/ollama/`; en la computadora de Gerald se usa el Ollama de Windows (ver abajo) |
| `mariadb` | `mariadb:3306` | — | root solo para administrar | Gerald (esquema) |
| `respaldo` | — | — | `respaldo` | Gerald |

NGINX resuelve los nombres de servicio en cada petición (DNS interno de Docker), así que si un servicio está apagado solo falla su ruta (502) y el resto de la app sigue funcionando.

### Recorrido de una petición en local: guardar una medición y ver su pronóstico

| # | De → a | Dirección | Qué pasa |
|---|---|---|---|
| 1 | Navegador → NGINX | `POST http://localhost/api/pronostico/mediciones` | Límite de 60 por minuto; la ruta no se registra en el log |
| 2 | NGINX → pronóstico | `pronostico:8080` (red de Docker) | Valida tipos, paciente, fecha, rangos y presión; 422 en español si algo falla |
| 3 | Pronóstico → MariaDB | `mariadb:3306`, usuario `pronostico` | `INSERT` en `signos_vitales`; el trigger llena el nombre |
| 4 | Navegador → NGINX → pronóstico | `GET /api/pronostico/pacientes/1/signos/…` | El panel se vuelve a pedir solo |
| 5 | Pronóstico → MariaDB | `mariadb:3306` | Consulta ligera de la caché y, si cambió, el historial del paciente (índice `historial`) |
| 6 | Pronóstico → navegador | mismo camino | Proyección, banda del 90 %, advertencias, modelo y latencia (`desde_cache`) |

En la prueba del 28 de noviembre de 2026 en la computadora de Gerald: la medición se guardó y el pronóstico se recalculó en 0.78 s; la lectura de 105 lpm también pasó por n8n (`/api/vitalwatch/analyze`) y apareció como atípica.

### Ollama: a cuál manda NGINX el RAG y el resumen (`OLLAMA_DESTINO`)

La ruta temporal `/ollama/` (solo `POST` a `api/embed` y `api/chat`) va al Ollama que indique `OLLAMA_DESTINO` en `.env`:

| Valor | Ollama que responde | Cuándo usarlo |
|---|---|---|
| `ollama:11434` (**por defecto**) | El contenedor `ollama` del compose | Computadoras con 16 GB de RAM o más, o con GPU disponible para Docker |
| `host.docker.internal:11434` | Ollama instalado en Windows, fuera de Docker | Computadoras con poca RAM, como la de Gerald (es la configuración de su `.env`) |

El contenedor de Ollama **sigue en el compose** en los dos casos. NGINX alcanza al Ollama de Windows por `host.docker.internal` aunque este escuche solo en `127.0.0.1`: Docker Desktop reenvía esa dirección a la propia computadora, así que no hace falta abrir Ollama a la red (`OLLAMA_HOST=0.0.0.0`). Las restricciones de la ruta se comprobaron con los dos destinos: `tags`, `pull`, `delete`, `version` y `generate` responden 404, y un `GET` a `embed` o `chat` responde 405.

#### Diagnóstico (30 de noviembre de 2026, computadora de Gerald)

- **Equipo:** 7.2 GB de RAM física, AMD Ryzen 7 7840HS (8 núcleos, AVX-512) y archivo de paginación de 22 GB.
- **Docker:** su máquina virtual tiene 4.3 GB (`.wslconfig`: `memory=4608MB`, `swap=2GB`).
- **Ollama:** usó el motor optimizado para el procesador (`zen4`, 8 hilos).
- **Prueba:** la misma petición en todos los casos, un resumen de 303 tokens de entrada y unos 310 de respuesta con `llama3.2`.

| Caso | Carga del modelo | Generación | Total en frío | Total en caliente |
|---|---|---|---|---|
| Contenedor, todos los servicios encendidos | 107 s | 0.70 tokens/s | 561 s | más de 24 min (se detuvo) |
| Contenedor, sin inasistencia ni pronóstico | 115 s | 4.1-4.8 tokens/s | 203 s | 75 s |
| Ollama de Windows (fuera de Docker) | 22 s | 8.1 tokens/s | 64 s | 40 s |

**Qué se midió durante la generación:**

- **Dentro de la VM de Docker:** Ollama ocupaba ~2.35-2.6 GB, quedaban 418-550 MB libres y el swap apenas se usaba. En 10 s no hubo lectura de disco (4 fallos de página mayores, 0 MB).
- **Del lado de Windows:** la VM tenía **4,662 MB comprometidos pero solo 410-420 MB en RAM física**, y Windows tenía 415-568 MB libres. El resto, incluido el modelo, estaba en memoria comprimida (1,463 MB) y en el archivo de paginación.

**Causa:** Windows no tiene RAM suficiente para la VM de Docker y la saca de la memoria física. Dentro de la VM no se nota, pero cada token obliga a Windows a recuperar el modelo de la memoria comprimida o del disco. Por eso la generación cae a 0.7 tokens/s aunque el procesador esté al 900 %. Apagar dos APIs ayuda (4.8 tokens/s), pero no lo resuelve.

**Por qué la opción B (Ollama de Windows) y no darle más memoria a WSL:**

- **Más memoria para WSL no ayuda.** Esa opción era para computadoras con 16 GB o más. Con 7.2 GB, darle 8 GB a WSL haría que Windows paginara todavía más.
- **El Ollama de Windows no pasa por la VM.** Usa la memoria de Windows directamente y responde en 40-64 s, dentro de los 300 s de NGINX, sin apagar ningún servicio.
- **No se cambiaron los modelos:** se siguen usando `nomic-embed-text` y `llama3.2`, los mismos (mismo ID) en el contenedor y en Windows.

El día de la prueba, `ollama ps` en Windows reportó `100% CPU`; el 24 de noviembre el mismo Ollama usaba la GPU NVIDIA RTX 4050. Con la GPU sería todavía más rápido; los pasos para revisarlo están en **Antes de la demo** del `README.md`. Usar la GPU desde un contenedor no fue posible: Docker Desktop se congela al pedirla, incluso con un contenedor de prueba sin Ollama.

#### Recorrido real por NGINX (`http://localhost`, como médico, con el Ollama de Windows)

| Petición | Primera vez | Con el modelo ya cargado | Llamadas a `/ollama/` |
|---|---|---|---|
| RAG: "¿Qué pacientes son alérgicos a la penicilina?" | 49.9 s | 19.8 s | 2 × `POST api/embed` y 1 × `POST api/chat`, todas 200 |
| Resumen de Andrea López | 43.2 s | 29.5 s | 1 × `POST api/chat`, 200 |

Las respuestas fueron correctas: Rosa Martínez y Andrea López, sin Tomás Ruiz, que es paciente de otro médico. El resumen cita cada dato con su registro.

## 2. Diseño para producción (distribuido)

Lo que sigue es el diseño original con VPN, servidor en la nube, Dokploy y nodos separados (`infra/`). No se usa en la entrega local, pero se conserva como referencia para un despliegue real.

Tres zonas: **Internet**, el **servidor en la nube** (la única IP pública) y los **nodos del equipo**, unidos por una VPN WireGuard que coordina Headscale. Las IP de la VPN son las de la distribución propuesta en `infra/README.md`; se confirman con `infra/inventario.env`. Datos ficticios.

### Diagrama

```mermaid
flowchart LR
  subgraph internet["Internet"]
    usuario["Navegador o celular<br/>medicontrol.duckdns.org"]
    duckdns["DuckDNS<br/>dominio → IP pública"]
  end

  subgraph nube["Nube · VPN 100.64.0.1"]
    nginx["NGINX + Certbot<br/>:80 → 301 · :443 HTTPS<br/>límites y access_log off en rutas clínicas"]
    headscale["Headscale :8080<br/>coordina la VPN"]
    ufw["UFW + fail2ban<br/>solo 22, 80, 443, 8080 y 41641/udp"]
  end

  subgraph equipo["Nodos del equipo (VPN)"]
    subgraph dokploy["Nodo Dokploy · 100.64.0.2"]
      panel["Panel Dokploy :3000"]
      frontend["Frontend (NGINX) :8080"]
      pronostico["API pronóstico :8092<br/>ARIMA + LSTM PyTorch"]
    end
    subgraph datos["Nodo de datos · 100.64.0.3"]
      mariadb[("MariaDB 11.4 :3306<br/>base única")]
      respaldo["Respaldo diario<br/>mariadb-dump"]
    end
    subgraph ia["Nodo de IA · 100.64.0.4"]
      rag["Backend RAG :8093"]
      resumen["Backend resumen :8094"]
      ollama["Ollama (contenedor)<br/>sin puerto publicado<br/>nomic-embed-text · llama3.2"]
    end
    subgraph auto["Nodo auto. · 100.64.0.5"]
      n8n["n8n :5678<br/>lecturas atípicas"]
      inasistencia["API inasistencia :8091<br/>TensorFlow"]
    end
  end

  usuario -- "paso 1: DNS" --> duckdns
  usuario -- "paso 2: HTTPS :443" --> nginx
  nginx -- "/ → :8080" --> frontend
  nginx -- "/api/pronostico/ → :8092" --> pronostico
  nginx -- "/api/inasistencia → :8091" --> inasistencia
  nginx -- "/api/vitalwatch/analyze → :5678/webhook/…" --> n8n
  nginx -- "/api/rag/ → :8093" --> rag
  nginx -- "/api/resumen/ → :8094" --> resumen
  pronostico -- "usuario pronostico · :3306" --> mariadb
  inasistencia -- "usuario inasistencia · :3306" --> mariadb
  n8n -- "usuario automatizacion · :3306" --> mariadb
  rag -- "usuario expediente · :3306" --> mariadb
  resumen -- "usuario expediente · :3306" --> mariadb
  respaldo -- "usuario respaldo" --> mariadb
  rag -- "red interna de Docker" --> ollama
  resumen -- "red interna de Docker" --> ollama
  panel -. "SSH por la VPN: despliega" .-> datos
  panel -. "SSH por la VPN" .-> ia
  panel -. "SSH por la VPN" .-> auto
  headscale -. "control de la VPN" .-> equipo
```

**Cómo leerlo:** "Nodo auto." es el nodo de automatización. Las flechas sólidas son el camino de una petición; las punteadas, el control (VPN y despliegues). Solo NGINX y Headscale reciben tráfico de Internet. Cada nodo publica sus puertos únicamente en su IP de la VPN, y Ollama no publica ninguno: solo lo alcanzan los backends de su misma red de Docker.

### Servicios y puertos

| Servicio | Nodo | IP:puerto | Quién lo alcanza | Responsable |
|---|---|---|---|---|
| NGINX + Certbot | Nube | IP pública :80, :443 | Todo Internet | Equipo (red) |
| Headscale | Nube | IP pública :8080 | Todo Internet (solo registra máquinas aprobadas) | Equipo (red) |
| Panel Dokploy | Dokploy | 100.64.0.2:3000 | La VPN | Equipo (despliegue) |
| Frontend | Dokploy | 100.64.0.2:8080 | NGINX por la VPN | Equipo |
| API pronóstico | Dokploy | 100.64.0.2:8092 | NGINX por la VPN | Gerald |
| MariaDB | Datos | 100.64.0.3:3306 | Las APIs por la VPN, cada una con su usuario | Gerald (esquema) |
| Backend RAG | IA | 100.64.0.4:8093 | NGINX por la VPN | Fabrizio |
| Backend resumen | IA | 100.64.0.4:8094 | NGINX por la VPN | Daniel |
| Ollama | IA | sin puerto publicado (`ollama:11434` en la red de Docker) | Solo los backends del nodo de IA | Fabrizio y Daniel |
| n8n | Automatización | 100.64.0.5:5678 | NGINX (solo el webhook) y la VPN (editor) | Jonathan |
| API inasistencia | Automatización | 100.64.0.5:8091 | NGINX por la VPN | Melanie |

### Recorrido de una petición

#### Caso 1: guardar una medición y ver su pronóstico (Tarea 4)

La paciente captura su temperatura en VitalWatch. Primero se guarda (pasos 1-7) y luego el panel pide el pronóstico actualizado (pasos 8-13). Tiempos medidos con la base de 300 pacientes.

| # | De → a | Dirección y puerto | Protocolo | Qué pasa |
|---|---|---|---|---|
| 1 | Navegador → DuckDNS | `medicontrol.duckdns.org` | DNS | Traduce el dominio a la IP pública del servidor |
| 2 | Navegador → NGINX | `IP_PUBLICA:443`, `POST /api/pronostico/mediciones` | HTTPS | NGINX descifra, aplica el límite de 60 peticiones por minuto y **no registra** la visita (`access_log off`) |
| 3 | NGINX → API pronóstico | `100.64.0.2:8092` | HTTP dentro de la VPN (WireGuard, `tailscale0`) | Viaja cifrado por el túnel; llegan `X-Forwarded-For` y `X-Forwarded-Proto` |
| 4 | API: validación | contenedor `:8080` | — | Revisa tipos, que el paciente exista, la fecha, los rangos y que la sistólica sea mayor. Si algo falla: **422** con el mensaje en español |
| 5 | API → MariaDB | `100.64.0.3:3306` | MariaDB por la VPN | `INSERT INTO signos_vitales` con el usuario `pronostico` (solo puede leer e insertar) |
| 6 | MariaDB: trigger | — | — | `signos_nombre_paciente` copia el nombre del paciente; si no existe, rechaza con "El paciente no existe" |
| 7 | API → navegador | mismo camino de regreso | HTTPS | **201** con la medición guardada. El navegador sigue llamando al análisis de atípicas de n8n como antes |
| 8 | Navegador → NGINX | `GET /api/pronostico/pacientes/1/signos/temperatura?horizonte=7` | HTTPS | El panel `TendenciaSignos` se vuelve a pedir solo |
| 9 | NGINX → API | `100.64.0.2:8092` | HTTP en la VPN | — |
| 10 | API → MariaDB | `100.64.0.3:3306` | MariaDB | Consulta ligera de la caché (`COUNT`, `MAX(medido_en)` por el índice `historial`, ~2 ms). Hay una medición más: **la caché no sirve** |
| 11 | API → MariaDB | `100.64.0.3:3306` | MariaDB | Lee las ~400 filas del paciente (`WHERE paciente_id = ? ORDER BY medido_en`, índice `historial`) |
| 12 | API: modelo | contenedor | — | Serie diaria sin atípicas, últimos 180 días, modelo elegido (ARIMA para temperatura), reglas R0-R6. ~1 s |
| 13 | API → navegador | mismo camino de regreso | HTTPS | JSON con historial, pronóstico, banda del 90 %, advertencias, `desde_cache: false` y `segundos_calculo`. La gráfica muestra el punto nuevo y la proyección |

Si la paciente vuelve a abrir el panel sin nuevas mediciones, el paso 10 encuentra la respuesta en la caché y los pasos 11-12 no ocurren: responde en ~8 ms con `desde_cache: true`. Si el nodo Dokploy está apagado, NGINX responde **502** en el paso 3 y la app muestra "El servicio de pronóstico no está disponible" con **Reintentar**; la medición queda en el navegador con **Reintentar envío**.

#### Caso 2: pedir un resumen del expediente a Ollama (Tarea 3)

> **Arquitectura objetivo.** Hoy el resumen se arma en el navegador y llama a Ollama directo por `/ollama` (solo sirve en desarrollo). Esta tabla describe el camino una vez que Daniel mueva esas llamadas a su backend en el nodo de IA (ver `docs/pendientes-por-integrante.md`). La ruta `/api/resumen/` es una propuesta por acordar.

| # | De → a | Dirección y puerto | Protocolo | Qué pasa |
|---|---|---|---|---|
| 1 | Navegador → DuckDNS | `medicontrol.duckdns.org` | DNS | Dominio → IP pública |
| 2 | Navegador → NGINX | `IP_PUBLICA:443`, `POST /api/resumen/…` | HTTPS | Límite estricto: **6 por minuto** (zona `medicontrol_ia`), espera hasta **190 s**, sin registro de acceso |
| 3 | NGINX → backend resumen | `100.64.0.4:8094` | HTTP dentro de la VPN | — |
| 4 | Backend → MariaDB | `100.64.0.3:3306` | MariaDB por la VPN | Con el usuario `expediente` (solo lectura): revisa en `v_pacientes_medico` que el médico tenga permiso y lee antecedentes, alergias, medicamentos, laboratorios y consultas previas |
| 5 | Backend → Ollama | `http://ollama:11434/api/chat` | HTTP en la red interna de Docker | El modelo (`llama3.2`) redacta el resumen a partir de los registros. Ollama no es alcanzable desde fuera de esta red |
| 6 | Backend: verificación | contenedor | — | Revisa que el resumen cite los registros originales; si no, lo marca con una advertencia |
| 7 | Backend → navegador | mismo camino de regreso | HTTPS | Resumen y registros originales. En la prueba local: ~4 s con el modelo ya cargado y hasta ~3 min la primera vez en una computadora con poca RAM |

Si el modelo tarda más de 190 s, NGINX responde **504**; si alguien manda muchas peticiones seguidas, desde la cuarta recibe **429**.
