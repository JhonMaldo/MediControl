# Resumen · Integración del proyecto y ejecución en local

**Integrante:** Gerald Villafan Alonso · Equipo Nodo 0 · MediControl + VitalWatch
**Fecha:** 28 de noviembre de 2026 · **Datos:** ficticios
**Rama:** `integracion/compose-local` · **Pull request:** [#5](https://github.com/JhonMaldo/MediControl/pull/5) hacia `main` (abierto, sin conflictos)

## Motivo

El profesor cambió el requisito: ya no se usan nodos, VPN, VPS ni Dokploy. Basta con que **todo corra en una sola máquina con Docker Compose** y NGINX como proxy inverso. Se integraron todas las ramas del equipo y se dejó el proyecto completo levantándose con un solo comando.

## 1. Integración de las ramas

Rama `integracion/compose-local` desde `main`, con `git merge --no-ff` (sin rebase ni squash, para conservar la autoría de cada commit):

1. `transversal/esquema-mariadb` (Gerald)
2. `tarea/04-pronostico-signos-vitales` (Gerald)
3. `tarea/01-prediccion-inasistencia` (Melanie)
4. `tarea/02-busqueda-inteligente-expediente` (Fabrizio)
5. `tarea/03-resumen-inteligente-expediente` (Daniel; commits de `fabri`)
6. `infra/despliegue` (Gerald)

**Conflictos** (solo al fusionar la 02), resueltos conservando ambos lados:
- `src/main.jsx`: los imports de Melanie y de Fabrizio en las mismas líneas.
- `vite.config.js`: las rutas `/api/pronostico` y `/ollama` en el mismo lugar del proxy.

`TAREAS.md` se conservó. Autores en la rama: Gerald (46 commits propios), `fabri` (2), Melanie (1) y Codex (1).

## 2. Módulo de Melanie con la base única (opción A)

- **Problema:** su `inasistencia/app.py` ejecuta `ALTER TABLE citas ADD COLUMN IF NOT EXISTS confirmacion` al arrancar. Con permisos mínimos falla con `ERROR 1142` y la API no arranca.
- **Solución sin tocar su código:** permiso `ALTER` **solo sobre `citas`** para el usuario `inasistencia`, marcado como temporal en `db/migraciones/900_usuarios_modulos.sh`.
- **Probado con su usuario real:**
  - su ruta de confirmación (`SELECT … FOR UPDATE` + `UPDATE`) funciona con sus permisos normales;
  - el `ALTER` se acepta en `citas` y se rechaza en cualquier otra tabla.
- **Pendiente para ella:** quitar esa línea en un commit propio; después se retira el permiso.

## 3. Docker Compose en una sola máquina

`compose.yaml` con 8 servicios en una red de Docker: `mariadb`, `respaldo`, `pronostico`, `inasistencia`, `n8n`, `ollama`, `frontend` y `nginx`.

- **Puertos:** solo se publican, en `127.0.0.1`, el de NGINX (`HTTP_PORT`, 80) y el del editor de n8n (`N8N_EDITOR_PORT`, 5990 en esta computadora porque Windows reserva el rango 5635-5734). MariaDB, Ollama y las APIs no publican ninguno.
- **Base de datos:** cada módulo entra a MariaDB con su propio usuario de permisos mínimos.
- **Contraseñas:** van en `.env` (fuera de Git, generado con valores aleatorios); `.env.example` lleva valores de ejemplo.
- **Datos ficticios:** la imagen de MariaDB los genera y los carga al crearse (`DATOS_DEMO=1`), porque la API de inasistencia entrena al arrancar y necesita citas.
- **Ollama:** limitado a un modelo cargado a la vez.
- **Arranque:** healthchecks y `depends_on: service_healthy`.

## 4. NGINX local

`infra/local/nginx/medicontrol.conf`, basado en el de producción y sin HTTPS:

| Ruta | Servicio |
|---|---|
| `/` | `frontend:80` |
| `/api/pronostico/` | `pronostico:8080` |
| `/api/inasistencia` | `inasistencia:8080` |
| `/api/vitalwatch/analyze` | `n8n:5678/webhook/vitalwatch-analyze` |
| `/ollama/` | `ollama:11434` (**temporal**, con el límite de IA) |

- **Rutas comentadas:** `/api/rag/` y `/api/resumen/`, para cuando existan los backends.
- **Encabezados:** se conservan los de seguridad, y las rutas clínicas no se registran en el log.
- **Resolución en cada petición:** NGINX resuelve los servicios con el DNS de Docker. Si uno está apagado, solo falla su ruta (502) y no toda la app. Se descubrió al reiniciar Docker y se probó apagando Ollama.

## 5. Pruebas (salidas reales)

| Prueba | Resultado |
|---|---|
| `docker compose config` / `up -d --build` | Sin errores; la primera construcción tardó ~20 min |
| `docker compose ps` | Los 8 servicios arriba; los 7 con healthcheck, healthy |
| `nginx -t` | *syntax is ok*, *test is successful* |
| `bash infra/comprobaciones.sh --local` | **21 OK · 0 FALLA** |
| `pytest` (pronóstico) | 68 pasan |
| `npm test` | 41 de 41 (incluidas las del flujo de n8n) |
| `npm run build` | Compila |
| MariaDB y Ollama desde fuera de Docker | Sin puerto publicado |
| Inasistencia (Melanie) | Entrenó con la base única: **AUC 0.730** (0.689 con su demo); agenda por NGINX |
| n8n (Jonathan) | Flujo importado y publicado por la interfaz con Chrome headless; 105 lpm sale atípica con el rombo rojo |
| Pronóstico (Gerald) | Medición guardada y pronóstico recalculado en 0.78 s |
| RAG y resumen (Fabrizio y Daniel) | **No responden a tiempo en esta computadora** (ver abajo) |
| Peticiones del navegador | Solo a `localhost` |

## 6. Limitación: el RAG y el resumen sin GPU

- **En CPU:** Ollama dentro de Docker tardó **221 s solo en cargar `llama3.2`**, y la respuesta superó los 300 s que espera NGINX (504). La app muestra "Ollama no está disponible".
- **Con GPU no se pudo:** se intentó usar la NVIDIA RTX 4050 con un `compose.gpu.yaml` opcional, pero Docker Desktop se congela al pedir la GPU, incluso con un contenedor de prueba sin Ollama. Se descartó y no se subió.
- **Conclusión:** en una computadora con más RAM o con GPU disponible para Docker, funcionan por la misma ruta `/ollama/`. El 24 de noviembre, con Ollama para Windows usando la GPU, respondían en segundos.

## 7. Documentación actualizada

- `README.md`: sección **"Ejecutar todo en local"** con los pasos exactos, los puertos de esta computadora y por qué, y la importación del flujo de n8n.
- `docs/manual/arquitectura.md`: arquitectura local con diagrama Mermaid (verificado) y la distribuida como "Diseño para producción".
- `infra/comprobaciones.sh --local`: imprime `usuario@hostname` y el estado de los contenedores.
- `docs/manual/evidencias.md`: 20 capturas para el entorno local.
- `docs/pendientes-por-integrante.md`: lo que le falta a cada quien.

## Levantar todo desde cero

```bash
git switch integracion/compose-local
cp .env.example .env              # cambiar contraseñas; en esta PC: N8N_EDITOR_PORT=5990
docker compose up -d --build
docker compose ps                 # esperar (healthy)
docker compose exec ollama ollama pull nomic-embed-text
docker compose exec ollama ollama pull llama3.2
# Flujo de n8n en http://127.0.0.1:5990: Import from File → Save → Publish
# App: http://localhost
bash infra/comprobaciones.sh --local
```

## Pendientes por integrante

- **Melanie:** quitar el `ALTER TABLE` en un commit propio, corregir el correo de sus commits en GitHub y la evidencia de SCRUM.
- **Fabrizio:** backend del RAG que lea de MariaDB y filtre por médico; probar con GPU o más RAM.
- **Daniel:** commits propios; backend del resumen; probar con GPU o más RAM.
- **Jonathan:** que n8n lea y escriba en MariaDB, alertas por Telegram o correo, Tarea 5 en `TAREAS.md`.
- **Gerald:** capturas locales de su módulo.
- **Equipo:** revisar y fusionar el PR #5; después cerrar los PR #1 a #4.

## Estado según la rúbrica

| Criterio | Estado |
|---|---|
| Despliegue (compose + NGINX en una máquina) | Cumple, salvo el RAG y el resumen en esta computadora |
| MariaDB | Cumple para pronóstico e inasistencia; faltan RAG, resumen y n8n |
| Integración en `main` | PR #5 abierto y fusionable; falta aprobarlo |
| Modelos de ML/DL | Cumple: LSTM en PyTorch y TensorFlow (AUC 0.730) |
| Ollama | Parcial: contenedor y modelos listos, sin GPU no responde a tiempo; falta el backend |
| n8n | Parcial: funciona por NGINX, sin MariaDB ni alertas |
| Módulo de Gerald | Cumple |
| Manual y defensa | Parcial: faltan las secciones de los demás y las capturas |
| Trazabilidad | Parcial: Melanie y Daniel |
