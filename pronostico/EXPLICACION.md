# Pronóstico de signos vitales: explicación para defenderlo

**Responsable:** Gerald Villafan Alonso · Tarea 4 del equipo Nodo 0 · Datos ficticios.

Este documento explica en palabras sencillas qué hace el módulo, cómo funciona por dentro y por qué se tomó cada decisión. Al final hay 10 preguntas que podría hacer el profesor, con su respuesta.

## 1. Qué hace el módulo, en una frase

Toma el historial de signos vitales de un paciente (frecuencia cardíaca, presión sistólica y diastólica, temperatura y saturación de oxígeno), estima cómo seguirán los próximos días y lo muestra en VitalWatch con un margen de incertidumbre. Es apoyo para el seguimiento médico, **no un diagnóstico**.

**Diferencia con el módulo de Jonathan:** él revisa **una lectura que ya se registró** y dice si es atípica respecto al patrón del paciente (mira el pasado y el presente). Yo **proyecto la tendencia** de los próximos días (miro hacia adelante). Su resultado me sirve: las lecturas que él marca con `es_atipica = TRUE` las excluyo del entrenamiento, para que un error o un pico aislado no desvíe la tendencia.

## 2. Entrada → Proceso → Salida

| Paso | Qué pasa | Dónde |
|---|---|---|
| Entrada | El paciente (VitalWatch) o enfermería capturan la medición; `POST /api/pronostico/mediciones` la valida y la guarda | `app.py`, `servicio.validar_medicion`, tabla `signos_vitales` |
| Proceso | Se lee el historial de MariaDB, se arma la serie diaria, se entrena o aplica el modelo y se revisan las reglas R0-R6 | `datos.py`, `preparacion.py`, `modelos.py`, `lstm.py`, `coherencia.py` |
| Salida | El panel muestra lo registrado, la proyección, la banda del 90 %, las advertencias, el modelo y la latencia | `src/TendenciaSignos.jsx` |

## 3. Qué tablas y columnas de MariaDB uso

| Tabla | Columnas | Para qué |
|---|---|---|
| `signos_vitales` | `id`, `paciente_id`, `paciente`, `medido_en`, `frecuencia_cardiaca`, `presion_sistolica`, `presion_diastolica`, `temperatura`, `saturacion_oxigeno`, `origen`, `es_atipica` | Leer el historial (SELECT) y guardar mediciones nuevas (INSERT) |
| `pacientes` | `id`, `nombre` | Saber si el paciente existe |
| `v_pacientes_medico` | `id`, `nombre`, `medico_clave` | Lista de pacientes de un médico |

Mi API entra con el usuario `pronostico`, que solo puede leer esas tablas e insertar en `signos_vitales`: no puede borrar ni modificar mediciones, ni leer citas. La consulta principal (`WHERE paciente_id = ? ORDER BY medido_en`) usa el índice `historial (paciente_id, medido_en)`.

**Cómo uso `es_atipica`:** al preparar la serie, las filas marcadas se quitan antes de calcular nada y se cuentan en `calidad_datos.mediciones_atipicas_excluidas`. Si Jonathan marca una lectura ya existente, cambia la llave de la caché y el pronóstico se recalcula.

## 4. Cómo se preparan los datos

1. Se quitan las lecturas marcadas como atípicas.
2. Los valores físicamente imposibles (temperatura 365, frecuencia 0, saturación 9.8) se dejan vacíos y se cuentan: son errores de captura.
3. Se promedia por día. **Los días sin medición se quedan vacíos; no se inventan valores (no se interpola).** Los modelos saben trabajar con huecos.
4. Los modelos ven los **últimos 180 días**. Para proyectar una o dos semanas, lo de hace un año aporta poco, y con 365 días ARIMA tardaba más de 2 segundos por signo.

## 5. Los modelos, explicados

**Modelo base (promedio de los últimos 3 días).** Es la referencia que los otros tienen que superar: si un modelo complicado no le gana a un promedio, no vale la pena. Se usan 3 días y no 7 porque con 7 la proyección se queda atrás cuando un signo empieza a subir: en una fiebre que sube 0.3 °C por día, el promedio de 7 días va casi un grado por debajo de la temperatura actual. Su banda sale de los errores que esta misma regla habría cometido en el historial del paciente.

**ARIMA(p, d, q)** (statsmodels). Predice el siguiente valor a partir de los anteriores, combinando tres ideas:
- **p** (autorregresivo): cuántos días anteriores usa. "Si ayer estuvo alto, hoy probablemente también".
- **d** (integrado): si trabaja con los valores (d=0) o con los cambios de un día a otro (d=1). Con d=1 puede seguir una subida o una bajada.
- **q** (media móvil): cuántos errores recientes usa para corregirse.

Se prueban p ∈ {0, 1, 2} y q ∈ {0, 1}, con d=0 y nivel constante, o d=1 sin o con tendencia: 18 combinaciones. Gana la de menor **AIC** (criterio de información de Akaike): un puntaje que premia explicar bien el historial y castiga usar más parámetros de los necesarios. Menor AIC = mejor equilibrio entre ajustarse y no complicarse. Por eso cada paciente y signo puede terminar con una versión distinta.

**Prophet** (Meta). Descompone la serie en tendencia + estacionalidad semanal. Se usa sin estacionalidad diaria ni anual, con estacionalidad semanal solo si hay 21 días o más, y con `changepoint_prior_scale=0.05` (cambios de tendencia moderados).

**LSTM (PyTorch).** Una red neuronal recurrente: lee los últimos 28 días uno por uno, va guardando un "resumen" de lo que ha visto (su estado) y al final produce los próximos 30 días.
- **Es un modelo global:** hay una red por signo, entrenada con las series de **todos** los pacientes. Una red por paciente tendría ~180 días para aprender unos 6,000 pesos: memorizaría el ruido y habría que entrenarla en cada petición.
- **Normalización por paciente:** antes de entrar a la red, cada ventana se centra en el promedio del propio paciente y se divide entre su variación. Así un paciente con pulso habitual de 90 y otro de 65 se ven parecidos y la red aprende la *forma* de las tendencias, no los valores.
- **Entrada por día:** valor normalizado, una marca de "hubo medición" (para que la red sepa que un hueco es hueco y no un cero) y el día de la semana (para el efecto de fin de semana).
- **Encaja en la misma interfaz:** `ajustar(serie)` no entrena nada; solo guarda la serie del paciente. `pronosticar(h)` normaliza sus últimos 28 días, corre la red ya entrenada y regresa el resultado en las unidades del paciente.
- **Banda del 90 %:** se reservan los últimos 14 días antes del corte (la red no los ve al entrenar). Ahí se mide cuánto se equivoca y se toman los cuantiles 5 % y 95 % de esos errores, para cada día del horizonte. Es una calibración con datos que la red no vio, sin suponer que el error tiene forma de campana.
- Los pesos se guardan en `modelos_entrenados/lstm_<signo>.pt` (unos 30 KB cada uno) y la API los carga al arrancar. Se regeneran con `python entrenar_lstm.py`.

## 6. Cómo se evaluaron

**Validación de origen móvil.** No basta con ver si un modelo "se ve bien": hay que comprobar qué tanto acierta con datos que no vio. Se simula el pasado:
1. Se elige una fecha de corte.
2. Cada modelo se entrena **solo con lo anterior** a esa fecha.
3. Pronostica los 7 días siguientes.
4. Se compara contra lo que realmente se registró esos días.

Se repite con 4 cortes (los últimos 4 bloques de 7 días). Las fechas de corte son las **mismas para todos los pacientes**: así, al entrenar la LSTM global para un corte, ningún dato posterior a ese corte entra, ni siquiera de otro paciente (**partición cronológica**). Una prueba automática lo comprueba: entrenar con las series completas o recortadas al corte da exactamente la misma red.

**Métricas:**
- **MAE** (error absoluto medio): en promedio, por cuánto se equivocó, en la unidad del signo. "Se equivoca en promedio 4 lpm".
- **RMSE** (raíz del error cuadrático medio): parecido, pero castiga más los errores grandes. Si el RMSE es mucho mayor que el MAE, hay errores grandes ocasionales.
- **Cobertura:** de los valores reales, qué porcentaje cayó dentro de la banda. Con una banda del 90 % debería acercarse a 90 %. Si es mucho menor, la banda es demasiado angosta y da una falsa seguridad.
- **Rechazos:** cuántas veces las reglas de coherencia descartaron el pronóstico.
- **Tiempo:** cuánto tarda cada pronóstico.

**Regla de elección por signo:** gana el de **menor MAE**, siempre que tenga **cobertura de al menos 75 %** y **no más rechazos que el base**. Si ninguno cumple, se usa el base.

## 7. Resultados y modelo elegido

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

## 8. Reglas de coherencia (antes de mostrar cualquier pronóstico)

| Regla | Qué revisa | Qué pasa |
|---|---|---|
| R0 | Menos de 14 días con dato | No se pronostica; se explica por qué |
| R1 | Algún valor fuera de lo físicamente posible | Se rechaza y se usa el base |
| R2 | El primer día se aleja del promedio de los últimos 3 registros más de 4 × la variación diaria típica + 0.5 × la desviación estándar del paciente | Se rechaza y se usa el base |
| R3 | La banda se sale del rango posible (por ejemplo, saturación > 100 %) | Se recorta |
| R4 | La banda es más ancha que 1.5 veces lo que varió el paciente en el último mes | Aviso de poca precisión |
| R5 | El valor final queda fuera del rango normal | Aviso "Revisar en consulta" |
| R6 | La sistólica proyectada no supera a la diastólica | Se rechazan ambas y se usa el base |

La idea: un modelo estadístico puede producir números que matemáticamente salen bien pero médicamente no tienen sentido. Estas reglas son el filtro.

## 9. Latencia

Metas: menos de 2 s por signo sin caché y menos de 100 ms con caché (percentil 95). Medido con 20 pacientes de la base masiva: 1.33 s y 8 ms. Dos decisiones lo hicieron posible: reutilizar la conexión a MariaDB (abrirla costaba 130 ms por el cifrado TLS) y entrenar con 180 días en lugar de 365. La respuesta trae `desde_cache` para que la latencia que se muestra no engañe.

## 10. Preguntas que podría hacer el profesor

**1. ¿Por qué no usaste solo la LSTM, si es "inteligencia artificial" de verdad?**
Porque la elección se hizo con datos y no por moda. Las cuatro opciones compitieron con la misma regla y los mismos datos; el resultado está en la sección 7. Un modelo más complejo no es automáticamente mejor: con series cortas y ruidosas, un modelo estadístico bien ajustado suele competir muy bien.

**2. ¿Qué significa ARIMA(1, 1, 1)?**
Que usa el valor del día anterior (p=1), trabaja con los cambios de un día a otro en vez de los valores (d=1, así puede seguir una tendencia) y se corrige con el error del día anterior (q=1). Lo eligió el AIC entre 18 combinaciones para ese paciente y signo.

**3. ¿Cómo sabes que tu evaluación no hace trampa?**
Por la partición cronológica: en cada corte los modelos solo ven datos anteriores a esa fecha, con la misma fecha para todos los pacientes. Además hay una prueba automática que entrena la LSTM con las series completas y con las series recortadas al corte, y verifica que la red es idéntica: si se colara un dato del futuro, la red cambiaría.

**4. ¿Por qué un modelo global y no uno por paciente?**
Un paciente tiene ~180 días; la red tiene ~6,000 pesos. Con tan pocos datos memorizaría el ruido. El modelo global aprende de 300 pacientes (unos 89,000 ejemplos por signo) los patrones generales, y la normalización por paciente lo adapta a cada uno. Además no hay que entrenar en cada petición.

**5. ¿Qué es la banda del 90 % y cómo sabes que funciona?**
Es el rango donde esperamos que caiga el valor real 9 de cada 10 veces. Se comprueba con la cobertura: en la evaluación se cuenta cuántos valores reales cayeron dentro. Si un modelo dice "90 %" pero atina mucho menos, su banda es engañosa y la regla lo descarta.

**6. ¿Por qué el modelo base promedia 3 días y no 7?**
Con 7 la proyección reacciona tarde: si la fiebre sube 0.3 °C por día, el promedio de 7 días va casi un grado atrás. Con 3 días se adapta más rápido y sigue siendo estable ante el ruido.

**7. ¿Qué pasa si el paciente no se midió varios días?**
Esos días quedan vacíos: no se inventan valores. ARIMA los maneja con el filtro de Kalman, Prophet los ignora y la LSTM recibe una marca de "sin dato". Si hay menos de 14 días con dato, no se pronostica (regla R0).

**8. ¿En qué se diferencia tu módulo del de Jonathan?**
Él revisa una lectura ya registrada y dice si es atípica (k-NN y MAD en n8n). Yo proyecto los próximos días. Me conecto a su trabajo por la columna `es_atipica`: lo que él marca, yo lo excluyo del entrenamiento.

**9. ¿Por qué no particionaste la tabla `signos_vitales`?**
En MariaDB una tabla particionada no puede tener llaves foráneas, y perderíamos la garantía de que cada medición es de un paciente que existe. Con ~113,000 filas el índice `(paciente_id, medido_en)` basta: cada consulta lee unas 400 filas.

**10. ¿Esto puede diagnosticar a un paciente?**
No. Es una proyección estadística: no sabe de medicamentos, síntomas ni contexto, y no anticipa cambios que todavía no empiezan. Por eso el panel dice "no es un diagnóstico" y el aviso R5 pide revisar en consulta, no da una conclusión médica.
