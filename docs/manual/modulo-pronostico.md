# Módulo: pronóstico de tendencias de signos vitales

**Responsable:** Gerald Villafan Alonso (Tarea 4) · **Responsabilidad transversal:** esquema único de MariaDB · Datos ficticios.

Resumen para el manual técnico. La explicación completa, en lenguaje sencillo y con 10 preguntas y respuestas, está en `pronostico/EXPLICACION.md` (rama `tarea/04-pronostico-signos-vitales`).

## Qué hace

Toma el historial de frecuencia cardíaca, presión sistólica y diastólica, temperatura y saturación de oxígeno de un paciente, estima la tendencia de los próximos 3, 7 o 14 días con un margen de incertidumbre del 90 % y lo muestra en VitalWatch. Es apoyo para el seguimiento médico, **no un diagnóstico**.

A diferencia del módulo de Jonathan (que revisa si **una lectura ya registrada** es atípica), este **proyecta los días siguientes**. Se conectan por la columna `es_atipica`: lo que n8n marca, el pronóstico lo excluye.

## Entrada → Proceso IA → Salida

```mermaid
sequenceDiagram
  participant P as Paciente o enfermería (VitalWatch)
  participant N as NGINX (nube)
  participant A as API pronóstico (100.64.0.2:8092)
  participant M as MariaDB (100.64.0.3:3306)
  P->>N: POST /api/pronostico/mediciones (HTTPS)
  N->>A: por la VPN
  A->>A: valida tipos, paciente, fecha, rangos y presión
  A->>M: INSERT INTO signos_vitales (usuario pronostico)
  M-->>A: id (el trigger llena el nombre)
  A-->>P: 201 (o 422 con el motivo en español)
  P->>N: GET /api/pronostico/pacientes/1/signos/temperatura
  N->>A: por la VPN
  A->>M: huella de la caché (COUNT, MAX por índice)
  A->>M: historial del paciente (~400 filas, índice historial)
  A->>A: serie diaria, 180 días, ARIMA o LSTM, reglas R0-R6
  A-->>P: historial, pronóstico, banda 90 %, advertencias, desde_cache, segundos_calculo
```

| Paso | Dónde | Detalle |
|---|---|---|
| **Entrada** | VitalWatch y la valoración de enfermería (`src/main.jsx`, `src/CamposSignosOpcionales.jsx`) | Frecuencia y presión obligatorias; temperatura y saturación opcionales. `POST /api/pronostico/mediciones` valida y guarda en `signos_vitales`. Si la API no responde, la medición queda en el navegador con **Reintentar envío** |
| **Proceso IA** | `pronostico/` en el nodo Dokploy | Limpieza (sin atípicas, sin valores imposibles, sin interpolar), serie diaria, modelo elegido por la evaluación y reglas de coherencia R0-R6 |
| **Salida** | Panel **Tendencia de signos vitales** (`src/TendenciaSignos.jsx`) y la respuesta JSON | Gráfica con lo registrado, la proyección, la banda, el rango normal, las advertencias, el modelo usado y la latencia |

## Datos en MariaDB

| Tabla o vista | Columnas | Permiso del usuario `pronostico` |
|---|---|---|
| `signos_vitales` | `paciente_id`, `medido_en`, los 5 signos, `origen`, `es_atipica` | SELECT e INSERT |
| `pacientes` | `id`, `nombre` | SELECT |
| `v_pacientes_medico` | `id`, `nombre`, `medico_clave` | SELECT (lista de pacientes de un médico) |
| `v_signos_diarios` | Promedio diario por paciente | SELECT |

Consulta principal: `WHERE paciente_id = ? ORDER BY medido_en`, resuelta con el índice `historial (paciente_id, medido_en)`: unas 400 filas de 113,085.

## Modelos y elección

Cuatro modelos con la misma interfaz `ajustar(serie)` / `pronosticar(h)`: **base** (promedio de 3 días), **ARIMA** (statsmodels, 18 combinaciones, gana el menor AIC), **Prophet** y **LSTM** (PyTorch 2.14.1 en CPU, una red global por signo entrenada con los 300 pacientes, banda calibrada con los residuos de 14 días que no ve al entrenar).

Evaluación con origen móvil y partición cronológica sobre MariaDB: 40 pacientes, 4 cortes comunes (22 de octubre a 12 de noviembre de 2026), 152 ejercicios por signo y modelo. Regla: menor MAE con cobertura ≥ 75 % y sin más rechazos que el base.

| Signo | ARIMA (MAE / cobertura) | LSTM | Prophet | Base | Elegido |
|---|---|---|---|---|---|
| Frecuencia cardíaca | **3.70** / 87.7 % | 3.75 / 89.3 % | 3.89 / 83.1 % | 4.37 / 88.2 % | ARIMA |
| Presión sistólica | **4.20** / 91.0 % | 4.27 / 90.6 % | 4.47 / 85.1 % | 4.84 / 90.8 % | ARIMA |
| Presión diastólica | **2.87** / 90.9 % (1 rechazo) | 2.92 / 90.9 % | 3.10 / 86.7 % | 3.36 / 92.6 % | **LSTM** |
| Temperatura | **0.148** / 86.9 % | 0.157 / 88.2 % | 0.172 / 74.9 % | 0.176 / 85.6 % | ARIMA |
| Saturación | **0.742** / 86.6 % | 0.760 / 89.6 % | 0.815 / 79.2 % | 0.869 / 88.8 % | ARIMA |

ARIMA tuvo el menor error en los cinco signos; la LSTM quedó segunda (a 1-6 %), con la banda mejor calibrada y 250 veces más rápida al pronosticar. En diastólica la regla eligió la LSTM porque ARIMA tuvo un rechazo de coherencia y el base ninguno.

## Coherencia, latencia y seguridad

- **Reglas R0-R6:** sin pronóstico con menos de 14 días; rechazo si sale de lo físicamente posible, si el primer día salta demasiado o si la sistólica no supera a la diastólica (se usa el base y se avisa); recorte de la banda; aviso de poca precisión; aviso "Revisar en consulta" fuera del rango normal.
- **Latencia** (percentil 95, 20 pacientes): 1.35 s sin caché y 10.5 ms con caché; metas < 2 s y < 100 ms. La respuesta indica `desde_cache` para que el número mostrado no engañe.
- **Seguridad:** el puerto 8092 solo se publica en la IP de la VPN; NGINX no registra las visitas a `/api/pronostico/`; el usuario de MariaDB no puede borrar ni modificar mediciones. El prototipo no tiene inicio de sesión: en producción la API va detrás de un backend que valide sesión y rol.

## Evidencias de este módulo

Capturas 10, 11, 12, 14, 15, 16, 17, 19, 20, 21, 22 y 23 de `docs/manual/evidencias.md`.
