# Resumen del trabajo · Tarea 4 y responsabilidad transversal

**Integrante:** Gerald Villafan Alonso · Equipo Nodo 0 · MediControl + VitalWatch
**Periodo:** del 20 al 28 de noviembre de 2026 · **Datos:** ficticios

## En una frase

Se construyó el módulo de **pronóstico de tendencias de signos vitales** de extremo a extremo (captura → MariaDB → modelo de IA → gráfica), la **base de datos única** del equipo, la **infraestructura de despliegue** por VPN y el **manual técnico**, todo probado en local.

## Ramas (sin subir a GitHub salvo la primera versión de la Tarea 4)

| Rama | Contenido | Commits nuevos |
|---|---|---|
| `tarea/04-pronostico-signos-vitales` | Módulo de pronóstico, LSTM, evaluación, `EXPLICACION.md`, pendientes del equipo | 28 sin subir (9 ya en el PR #1) |
| `transversal/esquema-mariadb` | Esquema único de MariaDB, usuarios, respaldo, datos masivos | 9 |
| `infra/despliegue` | NGINX, compose por nodo, Dokploy, comprobaciones, manual técnico | 10 propios + el esquema fusionado |

## 1. Primera versión del pronóstico (20 de noviembre)

- API en FastAPI con 4 rutas, errores 400, 404 y 503, y caché.
- Modelos **base** (promedio de 3 días), **ARIMA** y **Prophet**, comparados con validación de origen móvil.
- Reglas de coherencia **R0-R6** antes de mostrar cualquier pronóstico.
- Panel **Tendencia de signos vitales** en React (gráfica SVG propia) en VitalWatch y en el expediente.
- Pull request #1 abierto en GitHub.

## 2. Revisión del equipo (22-24 de noviembre)

- Se descargaron las ramas de todos y se armó una rama local de prueba con las 4 tareas juntas: dos conflictos (`main.jsx` y `vite.config.js`), resueltos; 34 pruebas en verde y las 4 tareas funcionando con datos (Docker y Ollama).

## 3. Correcciones según la rúbrica (28 de noviembre)

### Fase 0 · Inventario de red
- `infra/inventario.env.example` con todo **pendiente** (IP pública, dominio, nodos). El archivo real queda fuera de Git.

### Fase 1 · Esquema único de MariaDB (responsabilidad transversal)
- 7 migraciones: 13 tablas normalizadas con llaves foráneas, 3 vistas (`v_signos_diarios`, `v_asistencia_paciente`, `v_pacientes_medico`) y triggers.
- **Tabla de equivalencias de pacientes:** ids 1-6 sin cambios (Melanie y Gerald) y columna `clave` (`p01`-`p17`) para el RAG y el resumen. Médicos `rivera` y `ortega`.
- **Un usuario por módulo con permisos mínimos**, comprobados uno por uno.
- **Datos masivos reproducibles:** 300 pacientes, 113,085 mediciones y 3,915 citas de un año.
- Índices documentados con su `EXPLAIN` real. **Sin particiones**: MariaDB no permite llaves foráneas en tablas particionadas y el volumen no lo justifica.
- Respaldo diario con `mariadb-dump` (se corrigió un error que dejaba respaldos vacíos).

### Fase 2 · Módulo de extremo a extremo
- **Entrada:** `POST /api/pronostico/mediciones` valida y guarda (201 o 422 en español). Temperatura y saturación opcionales en VitalWatch y en enfermería. El análisis de atípicas de Jonathan se sigue llamando igual.
- **Proceso:** siempre lee de MariaDB; el modo demo queda solo para las pruebas.
- **Salida:** el panel se actualiza al guardar y muestra el modelo, la latencia y si la respuesta salió de la caché (`desde_cache`). Si la API no responde, la medición queda pendiente con **Reintentar envío**.
- **Latencia medida** (percentil 95): **1.35 s sin caché y 10.5 ms con caché** (metas: 2 s y 100 ms). Para lograrlo se reutiliza la conexión a MariaDB (abrirla costaba 130 ms por el cifrado TLS) y los modelos entrenan con los últimos 180 días.

### Fase 3 · PyTorch
- **LSTM global** (una red por signo, entrenada con los 300 pacientes), PyTorch 2.14.1 solo CPU. Banda del 90 % calibrada con los residuos de 14 días que la red no ve.
- Evaluación sobre MariaDB con **partición cronológica**: una prueba demuestra que ningún dato posterior al corte entra al entrenamiento.
- **Resultado:** ARIMA tuvo el menor error en los 5 signos; la LSTM quedó segunda muy cerca (1-6 %), con la banda mejor calibrada y 250 veces más rápida. **Modelo final:** ARIMA en 4 signos y LSTM en presión diastólica (ARIMA tuvo un rechazo de coherencia).
- `pronostico/EXPLICACION.md` en lenguaje sencillo con 10 preguntas y respuestas para la defensa.

### Fase 4 · Infraestructura
- **NGINX** de la nube con una ruta por servicio de todo el equipo, `/ollama` cerrado, límites para la IA y sin registro en rutas clínicas. Probado con `nginx -t` y con nodos simulados.
- **Un compose por nodo** (datos, Dokploy, IA, automatización) con puertos solo en la IP de la VPN; Ollama sin puerto publicado.
- Dockerfile del frontend (74 MB), guías del servidor y de Dokploy revisadas contra la documentación oficial (Headscale 0.29.8), y `comprobaciones.sh` que imprime `usuario@hostname` y la IP de la VPN.

### Fase 5 · Manual técnico
- Diagrama de arquitectura (Mermaid, verificado), recorrido de una petición para dos casos, lista de 26 capturas de evidencia y la sección del módulo de pronóstico.

### Fase 6 · Pendientes del equipo
- `docs/pendientes-por-integrante.md`: qué le falta a cada quien, cómo conectarse a la base única y el estado real de los commits en GitHub.

## Pruebas al cierre

| Prueba | Resultado |
|---|---|
| `pytest` (pronóstico) | 68 pasan (local y dentro de Docker) |
| `npm test` | 20 de 20, incluidas las 5 de Jonathan |
| `npm run build` | Compila |
| Recorrido en el navegador contra MariaDB | Guardar → recalcular → mostrar, también con la API caída y Reintentar |

## Estado según la rúbrica

| Criterio | Estado |
|---|---|
| Despliegue en red (VPN, nube, NGINX, Dokploy) | Parcial: todo escrito y probado en local; falta montarlo en servidores reales |
| MariaDB | Cumple en mi parte; faltan los módulos de los demás |
| Integración en `main` | Falta: subir ramas y fusionar los PR |
| Modelos de ML/DL | Cumple en mi parte (PyTorch); falta que Melanie reentrene TensorFlow |
| Ollama | Parcial: faltan los backends de Fabrizio y Daniel |
| n8n | Falta: Jonathan debe conectar el flujo a MariaDB y enviar alertas |
| Mi módulo de extremo a extremo | Cumple; faltan las capturas en la red real |
| Manual y defensa | Parcial: falta la sección de cada integrante |
| Trazabilidad individual | Parcial: mis commits cuentan; Melanie debe corregir su correo y Daniel no tiene commits |

## Pendientes

1. Subir las tres ramas y actualizar el PR (pedirlo cuando se quiera).
2. Compartir los pendientes con el equipo; lo más urgente: el correo de Melanie y los commits de Daniel.
3. Llenar `infra/inventario.env` y levantar la red real; después, tomar las capturas.
4. Estudiar `pronostico/EXPLICACION.md` para la defensa.
