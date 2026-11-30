# Evidencias para el manual técnico

La entrega corre **en una sola máquina con Docker Compose** (sección 1). La sección 2 conserva la lista para el diseño distribuido de producción (VPN, nube y Dokploy). Cada captura lleva anotaciones: flechas, recuadros o tablas.

## 1. Entorno local (entrega)

### Antes de cada captura de terminal

En Git Bash, desde la carpeta del proyecto, ejecuta esta línea para que queden a la vista quién, dónde y el estado de los contenedores (en local no hay IP de la VPN):

```bash
echo "$(whoami)@$(hostname) · $(date '+%F %T')"; docker compose ps --format 'table {{.Service}}\t{{.Status}}\t{{.Ports}}'
```

En las capturas del navegador, deja esa terminal visible junto a la ventana o pega las dos en la misma figura. **Anotaciones mínimas:** un recuadro sobre `usuario@hostname`, otro sobre el estado `(healthy)` y una flecha con "qué demuestra" hacia el dato importante.

### Lista de capturas

| # | Comando o pantalla | Qué debe verse | Qué anotar |
|---|---|---|---|
| **Contenedores y red** ||||
| L1 | `bash infra/comprobaciones.sh --local` | El encabezado con `usuario@hostname`, la tabla de contenedores y **21 OK · 0 FALLA** | Recuadro en el encabezado y en el resultado |
| L2 | `docker compose ps` | Los 8 servicios `Up`, 7 `(healthy)`; solo `127.0.0.1:80->80` (nginx) y `127.0.0.1:5990->5678` (editor de n8n) | Flecha a los dos puertos: "lo único publicado, y solo en 127.0.0.1" |
| L3 | `docker compose port mariadb 3306` y `docker compose port ollama 11434` | Sin puerto publicado (respuesta vacía o error) | Texto: "MariaDB y Ollama solo dentro de Docker" |
| L4 | `docker compose exec nginx nginx -t` y las líneas `location` de `infra/local/nginx/medicontrol.conf` | *syntax is ok*, *test is successful* y cada ruta con su servicio | Una flecha de cada `location` a su servicio en el diagrama de `arquitectura.md` |
| **Base de datos** ||||
| L5 | `docker compose exec mariadb sh -c 'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" medicontrol -e "SHOW FULL TABLES"'` | 13 tablas y 3 vistas | Recuadro en las vistas |
| L6 | Mismo acceso: `SELECT * FROM v_signos_diarios WHERE paciente_id = 4 AND fecha >= '2026-11-14' ORDER BY fecha;` | La fiebre de Sofía Pérez (temperatura hasta 38.5 °C) | Flecha en la temperatura |
| L7 | `EXPLAIN SELECT id, medido_en, temperatura FROM signos_vitales WHERE paciente_id = 4 ORDER BY paciente_id, medido_en, id;` | `key = historial`, unas 400 filas de 113,085 | Recuadro en `key` y `rows` |
| L8 | `SHOW GRANTS FOR 'pronostico'@'%'; SHOW GRANTS FOR 'inasistencia'@'%';` | Permisos mínimos; en `inasistencia`, el `ALTER` solo sobre `citas` (temporal) | Flecha al `ALTER`: "temporal, hasta que Melanie quite su ALTER TABLE" |
| L9 | `docker compose exec respaldo ls -la /respaldos` | Un `medicontrol-AAAAMMDD-HHMMSS.sql.gz` de ~1.7 MB | Recuadro en el archivo |
| **Módulos de IA** ||||
| L10 | `docker compose logs pronostico \| grep -E "LSTM\|disponible"` | Las 5 LSTM cargadas y "datos: mariadb" | Recuadro en "datos: mariadb" |
| L11 | Salidas guardadas de `pronostico/resultados/` (evaluación de 4 modelos y latencia) y `pronostico/modelos_entrenados/entrenamiento.json` | Tabla de MAE y cobertura; modelo elegido por signo; p95 de 1.35 s y 10.5 ms | Recuadro en el ganador de cada signo |
| L12 | `docker compose logs inasistencia \| grep -E "AUC\|disponible"` | "AUC en el tramo cronológico reservado: 0.730" | Flecha: "TensorFlow entrenado con la base única" |
| L13 | `docker compose exec ollama ollama list` | `nomic-embed-text` y `llama3.2` dentro del contenedor | Recuadro en los dos modelos |
| L14 | Navegador: `http://127.0.0.1:5990` (editor de n8n) | El flujo de lecturas atípicas **publicado** | Flecha al nodo Webhook |
| **La app en el navegador (`http://localhost`)** ||||
| L15 | Recepción / Enfermería → Citas del día | **Prioridad de confirmación** con las citas del 20/11 ordenadas por riesgo | Recuadro en la probabilidad más alta |
| L16 | Paciente → VitalWatch → registrar 105 lpm con temperatura y saturación | **Atípica** con el rombo rojo (n8n) y, en **Tendencia de signos vitales**, "Medición guardada…" y la latencia | Flecha al rombo: "n8n"; flecha a la tendencia: "pronóstico recalculado" |
| L17 | Médico → Expediente → Signos → Sofía Pérez → Temperatura | Proyección de la fiebre y el aviso "Revisar en consulta" (R5) | Recuadro en el aviso |
| L18 | Médico → Expediente → Preguntar y Resumen IA (después de **Antes de la demo** del README) | La respuesta con sus fuentes y el resumen con citas; junto, una terminal con `ollama ps` (GPU o CPU) y `docker compose exec nginx printenv OLLAMA_DESTINO` | Texto: qué Ollama respondió y cuánto tardó |
| L19 | Herramientas de desarrollo (F12) → Red | Todas las peticiones van a `localhost` (ninguna a otro servidor ni a un puerto de Docker) | Recuadro en la columna de dominio |
| **Trazabilidad** ||||
| L20 | `git log --no-merges --format='%an <%ae>' origin/main..HEAD \| sort \| uniq -c` | Los commits de cada integrante conservados en la rama de integración | Tabla: autor → número de commits |

## 2. Diseño para producción (distribuido)

No se usa en la entrega local. Se conserva para un despliegue real con VPN, servidor en la nube y Dokploy.

Lista de capturas en el orden en que conviene tomarlas (cada una depende de que la anterior funcione). La rúbrica pide que **cada captura muestre `usuario@hostname`, la IP de la VPN y anotaciones** (flechas, recuadros o tablas).

### Antes de cada captura de terminal

Ejecuta esta línea en la terminal de la máquina, para que queden a la vista quién, dónde y la IP de la VPN:

```bash
echo "$(whoami)@$(hostname) · VPN $(tailscale ip -4 2>/dev/null || ip -4 -o addr show tailscale0 | awk '{print $4}') · $(date '+%F %T')"
```

En las capturas del navegador, deja visible una terminal con esa misma línea al lado de la ventana (o en la esquina), o pega la captura del navegador junto a la de esa terminal en la misma figura.

**Anotaciones mínimas:** un recuadro rojo sobre `usuario@hostname` y otro sobre la IP `100.64.0.x`, y una flecha con el texto de "qué demuestra" hacia el dato importante. Herramientas: la herramienta Recortes de Windows, Flameshot en Linux o cualquier editor de imágenes.

### Lista de capturas

| # | Máquina | Comando o pantalla | Qué debe verse | Qué anotar |
|---|---|---|---|---|
| **Red y nube** |||||
| 1 | Servidor en la nube | `headscale nodes list` | Las 5 máquinas *online* con su IP 100.64.0.x | Recuadro en cada nodo y su IP; flecha: "todos en línea" |
| 2 | Servidor en la nube | `ufw status verbose` y `systemctl list-timers --all \| grep ufw` | `Status: active`, solo 22, 80, 443, 8080, 41641/udp y `tailscale0`; ningún temporizador `ufw-rescate` | Recuadro en la lista de puertos; flecha: "sin temporizador de rescate" |
| 3 | Servidor en la nube | `nginx -t` y `cat /etc/nginx/sites-available/medicontrol` (los `upstream`) | *syntax is ok*, *test is successful* y cada `upstream` con una IP 100.64.0.x | Una flecha de cada `upstream` al nodo de la tabla de `docs/manual/arquitectura.md` |
| 4 | Servidor en la nube | `certbot certificates` | El certificado del dominio y su fecha de vencimiento | Recuadro en el dominio y la fecha |
| 5 | Cada nodo (5 capturas) | `tailscale ip -4` y `docker ps --format 'table {{.Names}}\t{{.Ports}}'` | Su IP de la VPN y que **cada puerto publicado empieza con esa IP** (nunca `0.0.0.0`); en el nodo de IA, Ollama sin puertos | Recuadro en la columna de puertos; flecha: "solo en la VPN" |
| **Dokploy** |||||
| 6 | Navegador en una máquina de la VPN | Panel de Dokploy `http://100.64.0.2:3000` → **Servers** | Los nodos remotos registrados con su IP de la VPN | Recuadro en cada servidor y su IP |
| 7 | Navegador | Dokploy → proyecto → los 4 servicios Docker Compose | `medicontrol-datos`, `-app`, `-ia`, `-automatizacion` desplegados (en verde) | Flecha de cada servicio a su nodo |
| 8 | Navegador | Dokploy → un servicio → **Logs** o **Deployments** | Un despliegue exitoso desde el repositorio | Recuadro en la rama y el commit desplegado |
| **Base de datos (nodo de datos)** |||||
| 9 | Nodo de datos | `docker exec -it $(docker ps -qf name=mariadb) mariadb -uroot -p medicontrol -e "SHOW FULL TABLES;"` | Las 13 tablas y las 3 vistas | Recuadro en las vistas `v_signos_diarios`, `v_asistencia_paciente`, `v_pacientes_medico` |
| 10 | Nodo de datos | `SELECT * FROM v_signos_diarios WHERE paciente_id = 4 AND fecha >= '2026-11-14' ORDER BY fecha;` | La fiebre de Sofía Pérez: la temperatura sube a 38.5 °C | Flecha en la columna de temperatura: "la vista arma la serie diaria" |
| 11 | Nodo de datos | `EXPLAIN SELECT id, medido_en, temperatura FROM signos_vitales WHERE paciente_id = 4 ORDER BY paciente_id, medido_en, id;` | `type = ref`, `key = historial`, unas 400 filas (de 113,000) | Recuadro en `key` y `rows`; texto: "usa el índice, no lee toda la tabla" |
| 12 | Nodo de datos | `SHOW GRANTS FOR 'pronostico'@'%';` | Solo SELECT en las tablas que usa e INSERT en `signos_vitales` | Flecha: "permisos mínimos" |
| 13 | Nodo de datos | `docker exec $(docker ps -qf name=respaldo) ls -la /respaldos` | Un respaldo `medicontrol-AAAAMMDD-HHMMSS.sql.gz` de ~1.7 MB | Recuadro en el archivo y su tamaño |
| **Modelos de IA del pronóstico (Gerald)** |||||
| 14 | Nodo Dokploy | `docker exec $(docker ps -qf name=pronostico) python entrenar_lstm.py` (o la salida guardada de su última corrida) | Las 6 épocas de cada signo con su pérdida, ~89,000 ejemplos de entrenamiento y ~3,900 de calibración por signo | Recuadro en las pérdidas y en "ejemplos"; flecha: "LSTM de PyTorch entrenada con MariaDB" |
| 15 | Nodo Dokploy | `docker exec $(docker ps -qf name=pronostico) python evaluar_modelos.py` (tarda ~37 min; o la salida guardada) | La tabla de MAE, RMSE, cobertura y rechazos de base, ARIMA, Prophet y LSTM, y el modelo elegido por signo | Recuadro en el ganador de cada signo; flecha en la cobertura de Prophet en temperatura (74.9 %) |
| 16 | Nodo Dokploy | `docker exec $(docker ps -qf name=pronostico) python medir_latencia.py` | p95 sin caché < 2 s y con caché < 100 ms: **CUMPLE** | Recuadro en las dos líneas "CUMPLE" |
| 17 | Nodo Dokploy | `docker logs $(docker ps -qf name=pronostico) \| head` | "LSTM de … cargada" para los 5 signos y "API de pronóstico disponible (datos: mariadb)" | Recuadro en "datos: mariadb" |
| **Automatización (Jonathan)** |||||
| 18 | Navegador en una máquina de la VPN | Editor de n8n `http://100.64.0.5:5678` con el flujo abierto | El flujo de lecturas atípicas publicado (nodo Webhook y nodos de código) | Flecha del Webhook a la ruta `/webhook/vitalwatch-analyze` |
| **Aplicación por Internet** |||||
| 19 | Navegador (cualquier red) | `https://DOMINIO` → Paciente → VitalWatch | El candado HTTPS y el panel **Tendencia de signos vitales** con la banda del 90 % y "calculado en … s" | Recuadro en el candado, en la banda y en la latencia |
| 20 | Navegador | Registrar una medición con temperatura | "Medición guardada. La tendencia se actualizó…" y el punto nuevo en la gráfica | Flecha al punto nuevo: "Entrada → IA → Salida" |
| 21 | Nodo de datos | `SELECT id, paciente, medido_en, temperatura, origen FROM signos_vitales ORDER BY id DESC LIMIT 3;` | La medición del paso 20 guardada en MariaDB | Flecha entre esta captura y la 20: "la misma medición" |
| 22 | Navegador | Médico → Expediente → Signos, paciente Sofía Pérez, temperatura | Proyección de la fiebre y el aviso "Revisar en consulta" (R5) | Recuadro en el aviso |
| 23 | Navegador, herramientas de desarrollo (F12) → Red | La petición a `/api/pronostico/...` | `desde_cache` y `segundos_calculo` en la respuesta, y que **ninguna** petición va a `/ollama` ni a un puerto 100.64 | Recuadro en `desde_cache` |
| **Comprobaciones finales** |||||
| 24 | Servidor en la nube | `bash comprobaciones.sh` | El encabezado con `usuario@hostname` e IP de `tailscale0`, y el resultado con 0 FALLA | Recuadro en el encabezado y en el resumen |
| 25 | Una PC **fuera** de la VPN | `curl -m 5 http://IP_PUBLICA:3306`, `:8091`, `:8092`, `:11434`, `:5678` y `curl -I http://DOMINIO/` | Los 5 puertos sin respuesta; el dominio responde `301` hacia `https://` | Tabla en la figura: puerto → "cerrado" |
| 26 | Celular con datos móviles (sin Wi-Fi) | Abrir el dominio y entrar a VitalWatch | La app carga por HTTPS fuera de la red de la escuela o la casa | Flecha: "datos móviles, no la misma red" |

**Ojo con las capturas 14 y 15:** correr `entrenar_lstm.py` o `evaluar_modelos.py` dentro del contenedor reescribe sus archivos en ese contenedor. El servicio relee `resultados/modelo_elegido.json` en cada petición, así que una evaluación nueva cambia el modelo usado de inmediato. Las redes LSTM ya cargadas no cambian hasta reiniciar, y al reiniciar el contenedor vuelve a los archivos de la imagen. Si solo necesitas la evidencia, usa las salidas guardadas.

### Capturas que ya existen (pruebas locales)

Sirven de referencia para saber qué debe verse; **no sustituyen** las capturas en la red real porque no muestran la VPN.

- Diagrama renderizado: `docs/manual/diagrama-arquitectura.png`.
- Salidas guardadas de la evaluación, el entrenamiento y la latencia: `pronostico/resultados/` y `pronostico/modelos_entrenados/entrenamiento.json` (rama `tarea/04-pronostico-signos-vitales`).
