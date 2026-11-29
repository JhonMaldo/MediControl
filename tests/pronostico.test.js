import assert from 'node:assert/strict';
import test from 'node:test';
import {
  LIENZO, calcularGrafica, cuerpoMedicion, escala, eventosPronostico, hayPendientes, obtenerPacientes, obtenerPronostico,
  registrarMedicion, reintentarPendientes, signosOpcionales, textoLatencia, urlPronostico, validarRespuesta,
} from '../src/pronostico.js';

function respuesta(cambios = {}) {
  return {
    paciente_id: 4, paciente: 'Sofía Pérez', signo: 'temperatura', nombre: 'Temperatura', unidad: '°C',
    rango_referencia: [36, 37.5], nivel_confianza: 0.9,
    historial: [
      { fecha: '2026-11-15', valor: 36.6 }, { fecha: '2026-11-16', valor: null },
      { fecha: '2026-11-17', valor: 37.4 }, { fecha: '2026-11-18', valor: 38 }, { fecha: '2026-11-19', valor: 38.4 },
    ],
    pronostico: [
      { fecha: '2026-11-20', valor: 38.5, inferior: 38, superior: 39 },
      { fecha: '2026-11-21', valor: 38.6, inferior: 37.8, superior: 39.4 },
    ],
    modelo_usado: 'arima', descripcion_modelo: "ARIMA(1, 1, 0) tendencia='n'",
    advertencias: [{ regla: 'R5', tipo: 'aviso', mensaje: 'Revisar en consulta' }],
    calidad_datos: {}, nota: 'No es un diagnóstico.',
    ...cambios,
  };
}

function simularFetch(t, estado, cuerpo) {
  const llamadas = [];
  t.mock.method(globalThis, 'fetch', async (url, opciones) => {
    llamadas.push({ url, opciones });
    return { ok: estado >= 200 && estado < 300, status: estado, json: async () => cuerpo };
  });
  return llamadas;
}

test('arma la URL de un signo con horizonte y modelo opcional', () => {
  assert.equal(urlPronostico(4, 'temperatura', 7), '/api/pronostico/pacientes/4/signos/temperatura?horizonte=7');
  assert.equal(urlPronostico(2, 'presion_sistolica', 14, 'prophet'),
    '/api/pronostico/pacientes/2/signos/presion_sistolica?horizonte=14&modelo=prophet');
  assert.throws(() => urlPronostico(1, 'glucosa', 7));
  assert.throws(() => urlPronostico('1/../../x', 'temperatura', 7));
});

test('valida la respuesta y rechaza datos incompletos o incoherentes', () => {
  assert.equal(validarRespuesta(respuesta()).signo, 'temperatura');
  assert.doesNotThrow(() => validarRespuesta(respuesta({ pronostico: [] })));
  assert.throws(() => validarRespuesta(null));
  assert.throws(() => validarRespuesta(respuesta({ signo: 'glucosa' })));
  assert.throws(() => validarRespuesta(respuesta({ historial: [{ fecha: '19/11/2026', valor: 1 }] })));
  assert.throws(() => validarRespuesta(respuesta({ pronostico: [{ fecha: '2026-11-20', valor: 40, inferior: 38, superior: 39 }] })));
  assert.throws(() => validarRespuesta(respuesta({ advertencias: 'R5' })));
});

test('la escala es redonda e incluye todos los valores', () => {
  const e = escala([36.6, 39.4, 36, 37.5]);
  assert.ok(e.bajo <= 36 && e.alto >= 39.4);
  assert.equal(e.marcas.length, 4);
  assert.equal(e.marcas[0], e.alto);
  assert.deepEqual(e.marcas, [40.5, 39, 37.5, 36]);            // intervalos iguales y redondos
  assert.deepEqual(escala([60, 100, 152.9]).marcas, [160, 120, 80, 40]);
  const plano = escala([95, 95]);
  assert.ok(plano.alto > plano.bajo);
});

test('calcula las coordenadas de la banda y une la proyección con el último registro', () => {
  const g = calcularGrafica(respuesta());
  assert.equal(g.puntos.length, 4);                       // el hueco no se dibuja como punto
  assert.equal(g.proyectados.length, 2);
  const ultimo = g.puntos.at(-1);
  assert.ok(g.lineaProyeccion.startsWith(`${ultimo.x.toFixed(1)},${ultimo.y.toFixed(1)}`));
  assert.equal(g.separador, ultimo.x);
  for (const p of g.proyectados) {
    assert.ok(p.ySuperior <= p.y && p.y <= p.yInferior);  // en SVG, más arriba = y menor
    assert.ok(p.x > ultimo.x && p.x <= LIENZO.derecha + 1e-9);
    assert.ok(p.ySuperior >= LIENZO.arriba - 1e-9 && p.yInferior <= LIENZO.abajo + 1e-9);
  }
  // La banda: 1 punto de arranque + superior + inferior
  assert.equal(g.banda.split(' ').length, 1 + 2 * g.proyectados.length);
  assert.equal(g.puntos[0].x, LIENZO.izquierda);
  assert.ok(Math.abs(g.proyectados.at(-1).x - LIENZO.derecha) < 1e-9);
  assert.ok(g.referencia.alto > 0);
});

test('sin pronóstico solo dibuja lo registrado', () => {
  const g = calcularGrafica(respuesta({ pronostico: [] }));
  assert.equal(g.banda, '');
  assert.equal(g.lineaProyeccion, '');
  assert.equal(g.separador, null);
  assert.equal(calcularGrafica(respuesta({ historial: [{ fecha: '2026-11-19', valor: null }], pronostico: [] })), null);
});

test('pide el pronóstico con señal de cancelación y valida el resultado', async t => {
  const llamadas = simularFetch(t, 200, respuesta());
  const datos = await obtenerPronostico({ pacienteId: 4, signo: 'temperatura', horizonte: 7 });
  assert.equal(datos.paciente, 'Sofía Pérez');
  assert.equal(llamadas[0].url, '/api/pronostico/pacientes/4/signos/temperatura?horizonte=7');
  assert.ok(llamadas[0].opciones.signal instanceof AbortSignal);
});

test('lanza un error cuando la API falla o responde algo inválido', async t => {
  simularFetch(t, 503, { error: 'La base de signos vitales no está disponible.' });
  await assert.rejects(obtenerPronostico({ pacienteId: 1, signo: 'temperatura', horizonte: 7 }), /no disponible/);
  await assert.rejects(obtenerPacientes(), /no disponible/);
  t.mock.restoreAll();
  simularFetch(t, 200, { cosa: 1 });
  await assert.rejects(obtenerPronostico({ pacienteId: 1, signo: 'temperatura', horizonte: 7 }), /no válida/);
  t.mock.restoreAll();
  t.mock.method(globalThis, 'fetch', async () => { throw new TypeError('fetch failed'); });
  await assert.rejects(obtenerPronostico({ pacienteId: 1, signo: 'temperatura', horizonte: 7 }), /fetch failed/);
});

test('la lista de pacientes se valida', async t => {
  simularFetch(t, 200, [{ id: 1, nombre: 'Andrea López' }]);
  assert.deepEqual(await obtenerPacientes(), [{ id: 1, nombre: 'Andrea López' }]);
  t.mock.restoreAll();
  simularFetch(t, 200, [{ id: '1' }]);
  await assert.rejects(obtenerPacientes(), /no válida/);
});

// ---------------------------------------------------------------------------
// Entrada: mediciones que se guardan en MariaDB
// ---------------------------------------------------------------------------
const lectura = { id: 'x', date: '2026-11-20', pulse: 105, systolic: 120, diastolic: 80, temperature: 38.4, source: 'Paciente' };
const ahora = new Date(2026, 10, 20, 9, 5);

function escuchar(tipo) {
  const recibidos = [];
  const oyente = evento => recibidos.push(evento.detail);
  eventosPronostico.addEventListener(tipo, oyente);
  return { recibidos, dejar: () => eventosPronostico.removeEventListener(tipo, oyente) };
}

test('lee los campos opcionales del formulario', () => {
  assert.deepEqual(signosOpcionales({ temperature: '38.4', saturation: '' }), { temperature: 38.4 });
  assert.deepEqual(signosOpcionales({ temperature: ' ', saturation: '95' }), { saturation: 95 });
  assert.deepEqual(signosOpcionales({}), {});
});

test('arma el cuerpo de la medición con la hora de captura y el origen', () => {
  assert.deepEqual(cuerpoMedicion(lectura, 1, ahora), {
    paciente_id: 1, medido_en: '2026-11-20T09:05', origen: 'paciente', frecuencia_cardiaca: 105,
    presion_sistolica: 120, presion_diastolica: 80, temperatura: 38.4, saturacion_oxigeno: null,
  });
  assert.equal(cuerpoMedicion({ ...lectura, source: 'Enfermería' }, 1, ahora).origen, 'enfermeria');
});

test('una medición guardada avisa para recalcular el pronóstico', async t => {
  const llamadas = simularFetch(t, 201, { id: 9, paciente: 'Andrea López' });
  const evento = escuchar('guardada');
  assert.equal(await registrarMedicion(lectura, { ahora }), 'guardada');
  evento.dejar();
  assert.equal(llamadas[0].url, '/api/pronostico/mediciones');
  assert.equal(llamadas[0].opciones.method, 'POST');
  assert.equal(JSON.parse(llamadas[0].opciones.body).temperatura, 38.4);
  assert.equal(evento.recibidos[0].paciente_id, 1);
  assert.equal(evento.recibidos[0].medicion.id, 9);
});

test('un 422 se muestra como rechazo y no queda pendiente', async t => {
  simularFetch(t, 422, { error: 'La presión sistólica debe ser mayor que la diastólica.' });
  const evento = escuchar('rechazada');
  assert.equal(await registrarMedicion(lectura, { ahora }), 'rechazada');
  evento.dejar();
  assert.match(evento.recibidos[0].mensaje, /sistólica/);
  assert.equal(hayPendientes(), 0);
});

test('si la API no responde la medición queda pendiente y se puede reintentar', async t => {
  t.mock.method(globalThis, 'fetch', async () => { throw new TypeError('fetch failed'); });
  const pendiente = escuchar('pendiente');
  assert.equal(await registrarMedicion(lectura, { ahora }), 'pendiente');
  pendiente.dejar();
  assert.equal(hayPendientes(), 1);
  assert.equal(pendiente.recibidos[0].pendientes, 1);
  t.mock.restoreAll();
  simularFetch(t, 201, { id: 10 });
  const guardada = escuchar('guardada');
  assert.equal(await reintentarPendientes(), 0);
  guardada.dejar();
  assert.equal(guardada.recibidos.length, 1);
  assert.equal(hayPendientes(), 0);
});

test('la latencia distingue el cálculo real de la caché', () => {
  assert.equal(textoLatencia({ segundos_calculo: 0.842, desde_cache: false }), 'calculado en 0.84 s');
  assert.equal(textoLatencia({ segundos_calculo: 0.0123, desde_cache: true }), 'respuesta desde caché en 12 ms');
  assert.equal(textoLatencia({}), '');
});

test('pide solo los pacientes del médico', async t => {
  const llamadas = simularFetch(t, 200, [{ id: 1, nombre: 'Andrea López' }]);
  await obtenerPacientes(undefined, 'rivera');
  assert.equal(llamadas[0].url, '/api/pronostico/pacientes?medico=rivera');
});
