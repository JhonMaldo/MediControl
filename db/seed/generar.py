"""Genera los datos históricos ficticios de MediControl + VitalWatch como SQL.

Uso (desde la raíz del repositorio):
    python db/seed/generar.py > db/seed/datos.sql
    python db/seed/generar.py --pacientes 300 --semilla 46 > db/seed/datos.sql

Solo usa la biblioteca estándar de Python. Con la misma semilla produce siempre
el mismo archivo. Todos los datos son ficticios.

Qué genera:
  - usuarios: Dra. Elena Rivera, Dr. Luis Ortega, recepción y la cuenta de Andrea.
  - pacientes 1-17 de la tabla de equivalencias (db/README.md) y del 18 en adelante
    pacientes generados, repartidos casi a la mitad entre rivera y ortega.
  - expediente (antecedentes, alergias, medicamentos, laboratorios y consultas
    previas): el de Fabrizio para p01-p12 y uno generado para los demás.
  - signos_vitales: un año (2025-11-20 a 2026-11-19) con los patrones del
    pronóstico: estable, presión que sube con efecto de fin de semana, presión que
    baja con tratamiento, infección, saturación baja y poco historial. Ruido AR(1),
    días sin registro, valores faltantes, errores de captura (365, 0, 9.8) y
    algunas filas con es_atipica = TRUE.
  - citas: un año de citas resueltas y las programadas del 20 de noviembre al 4 de
    diciembre de 2026, con la lógica de la demo de inasistencia.
"""
import argparse
import math
import random
import sys
from datetime import date, datetime, timedelta

ULTIMO_DIA = date(2026, 11, 19)
DIAS = 365
AGENDA = date(2026, 11, 20)

USUARIOS = [  # id, clave, nombre, correo, perfil_id
    (1, 'rivera', 'Dra. Elena Rivera', 'rivera@medicontrol.local', 3),
    (2, 'ortega', 'Dr. Luis Ortega', 'ortega@medicontrol.local', 3),
    (3, 'recepcion', 'Recepción y Enfermería', 'recepcion@medicontrol.local', 2),
    (4, 'andrea.lopez', 'Andrea López', 'andrea.lopez@medicontrol.local', 1),
]
RIVERA, ORTEGA = 1, 2

# id, clave, nombre, sexo, médico, escenario de signos vitales
PACIENTES_FIJOS = [
    (1, 'p01', 'Andrea López', 'F', RIVERA, 'estable'),
    (2, 'p13', 'Laura Gómez', 'F', RIVERA, 'presion_sube'),
    (3, 'p14', 'Mateo Cruz', 'M', RIVERA, 'presion_baja'),
    (4, 'p15', 'Sofía Pérez', 'F', RIVERA, 'infeccion'),
    (5, 'p16', 'Diego Ruiz', 'M', RIVERA, 'saturacion_baja'),
    (6, 'p17', 'Elena Díaz', 'F', RIVERA, 'poco_historial'),
    (7, 'p02', 'Carlos Hernández', 'M', RIVERA, 'estable'),
    (8, 'p03', 'María Fernández', 'F', RIVERA, 'estable'),
    (9, 'p04', 'José Ramírez', 'M', RIVERA, 'estable'),
    (10, 'p05', 'Lucía Torres', 'F', RIVERA, 'estable'),
    (11, 'p06', 'Miguel Sánchez', 'M', RIVERA, 'estable'),
    (12, 'p07', 'Rosa Martínez', 'F', RIVERA, 'presion_sube'),
    (13, 'p08', 'Fernando Díaz', 'M', RIVERA, 'estable'),
    (14, 'p09', 'Sofía Gómez', 'F', RIVERA, 'estable'),
    (15, 'p10', 'Raúl Castillo', 'M', RIVERA, 'saturacion_baja'),
    (16, 'p11', 'Elena Vargas', 'F', ORTEGA, 'estable'),
    (17, 'p12', 'Tomás Ruiz', 'M', ORTEGA, 'estable'),
]

# Expediente de los pacientes de la búsqueda inteligente (src/pacientes-demo.js y
# src/historial-demo.js). Formato: clave -> (antecedentes, alergias, medicamentos,
# laboratorios [(fecha, estudio, resultado)], consultas [(fecha, motivo, resumen)])
EXPEDIENTE_FIJO = {
    'p01': (
        ['Hipertensión arterial diagnosticada en 2021, en control con tratamiento.', 'Madre con diabetes tipo 2.', 'Apendicectomía en 2015 sin complicaciones.'],
        ['Penicilina: urticaria generalizada en 2018.'],
        ['Losartán 50 mg, una tableta cada 24 horas por la mañana.', 'Paracetamol 500 mg solo en caso de dolor de cabeza.'],
        [('2026-10-02', 'Química sanguínea', 'Glucosa en ayuno 104 mg/dL (ligeramente elevada). Colesterol total 212 mg/dL.'),
         ('2026-10-02', 'Biometría hemática', 'Hemoglobina 13.4 g/dL. Leucocitos 6,800/µL. Sin alteraciones.')],
        [('2026-08-14', 'Control de hipertensión', 'Presión 132/84 mmHg. Se mantiene losartán 50 mg y se indica reducir el consumo de sal.'),
         ('2026-10-09', 'Revisión de laboratorios', 'Glucosa en ayuno en el límite. Se recomienda dieta y actividad física, y repetir la glucosa en tres meses.')],
    ),
    'p02': (['Diabetes tipo 2 diagnosticada en 2019.'], ['Sin alergias conocidas.'], ['Metformina 850 mg cada 12 horas.'],
            [('2026-09-20', 'Hemoglobina glucosilada', 'HbA1c 7.8 % (por encima de la meta).')],
            [('2026-09-25', 'Control de diabetes', 'Se refuerza la dieta y se cita en tres meses para valorar ajuste de tratamiento.')]),
    'p03': (['Asma desde la infancia.'], ['Ácaros del polvo y polen (rinitis).'],
            ['Salbutamol inhalado en caso de falta de aire.', 'Budesonida inhalada dos veces al día.'], [],
            [('2026-07-03', 'Crisis asmática leve', 'Mejoró con salbutamol. Se indica usar budesonida diario.')]),
    'p04': (['Cardiopatía isquémica con colocación de stent coronario en 2023.'], ['Sin alergias conocidas.'],
            ['Ácido acetilsalicílico 100 mg cada 24 horas.', 'Atorvastatina 40 mg por la noche.', 'Metoprolol 50 mg cada 12 horas.'],
            [('2026-08-11', 'Perfil de lípidos', 'Colesterol LDL 88 mg/dL.')], []),
    'p05': (['Hipotiroidismo diagnosticado en 2020.'], ['Sulfonamidas (sulfas): erupción en la piel.'], ['Levotiroxina 75 mcg en ayunas.'],
            [('2026-10-15', 'Perfil tiroideo', 'TSH 2.1 mUI/L, dentro de rango.')], []),
    'p06': (['Sin enfermedades crónicas. Fractura de radio derecho en 2024.'], ['Ibuprofeno: broncoespasmo.'],
            ['No toma medicamentos de forma habitual.'], [], []),
    'p07': (['Hipertensión arterial.', 'Osteoporosis diagnosticada en 2022.'], ['Penicilina: reacción anafiláctica en 2010.'],
            ['Amlodipino 5 mg cada 24 horas.', 'Alendronato 70 mg una vez por semana.', 'Calcio con vitamina D diario.'], [], []),
    'p08': (['Hígado graso y sobrepeso.'], ['Sin alergias conocidas.'], ['No toma medicamentos de forma habitual.'],
            [('2026-09-02', 'Pruebas de función hepática', 'ALT 62 U/L (elevada).')], []),
    'p09': (['Migraña desde los 18 años.'], ['Látex: dermatitis de contacto.'], ['Sumatriptán 50 mg al inicio de una migraña.'], [], []),
    'p10': (['Enfermedad pulmonar obstructiva crónica (EPOC). Exfumador desde 2019.'], ['Sin alergias conocidas.'],
            ['Tiotropio inhalado cada 24 horas.'], [],
            [('2026-10-21', 'Tos y falta de aire', 'Exacerbación leve. Se indica vacunarse contra la influenza.')]),
    'p11': (['Diabetes gestacional en 2021.'], ['Ácido acetilsalicílico: urticaria.'], [], [], []),
    'p12': (['Gota.'], ['Penicilina: urticaria.'], ['Alopurinol 100 mg diario.'], [], []),
}

NOMBRES_F = ['Ana', 'Beatriz', 'Carmen', 'Daniela', 'Fernanda', 'Gabriela', 'Isabel', 'Julia', 'Karla', 'Leticia',
             'Mariana', 'Natalia', 'Patricia', 'Renata', 'Silvia', 'Teresa', 'Valeria', 'Ximena', 'Yolanda', 'Paola']
NOMBRES_M = ['Alberto', 'Bruno', 'César', 'David', 'Eduardo', 'Francisco', 'Gustavo', 'Héctor', 'Iván', 'Jorge',
             'Luis', 'Manuel', 'Nicolás', 'Óscar', 'Pablo', 'Ricardo', 'Sergio', 'Ulises', 'Víctor', 'Andrés']
APELLIDOS = ['García', 'Martínez', 'Rodríguez', 'López', 'Hernández', 'González', 'Pérez', 'Sánchez', 'Ramírez', 'Flores',
             'Morales', 'Jiménez', 'Reyes', 'Cruz', 'Ortiz', 'Mendoza', 'Aguilar', 'Castro', 'Vázquez', 'Romero',
             'Herrera', 'Medina', 'Guerrero', 'Rojas', 'Navarro', 'Silva', 'Ríos', 'Domínguez', 'Salazar', 'Cortés']
ANTECEDENTES = ['Hipertensión arterial.', 'Diabetes tipo 2.', 'Asma.', 'Hipotiroidismo.', 'Migraña.', 'Obesidad grado I.',
                'Dislipidemia.', 'Gastritis crónica.', 'Sin enfermedades crónicas.', 'Ansiedad en tratamiento.']
ALERGIAS = ['Sin alergias conocidas.'] * 6 + ['Penicilina: urticaria.', 'Sulfonamidas: erupción en la piel.',
                                              'Ibuprofeno: broncoespasmo.', 'Látex: dermatitis de contacto.']
MEDICAMENTOS = {'Hipertensión arterial.': 'Losartán 50 mg cada 24 horas.', 'Diabetes tipo 2.': 'Metformina 850 mg cada 12 horas.',
                'Asma.': 'Salbutamol inhalado en caso de falta de aire.', 'Hipotiroidismo.': 'Levotiroxina 50 mcg en ayunas.',
                'Migraña.': 'Sumatriptán 50 mg al inicio de una migraña.', 'Dislipidemia.': 'Atorvastatina 20 mg por la noche.',
                'Gastritis crónica.': 'Omeprazol 20 mg en ayunas.', 'Ansiedad en tratamiento.': 'Sertralina 50 mg cada 24 horas.'}

# Nivel normal y desviación del ruido diario de cada signo (igual que pronostico/demo.py)
NORMAL = {'frecuencia_cardiaca': (72, 4.0), 'presion_sistolica': (118, 5.0), 'presion_diastolica': (76, 3.5),
          'temperatura': (36.6, 0.15), 'saturacion_oxigeno': (97.5, 0.8)}
SIGNOS = list(NORMAL)


def sql(valor):
    if valor is None:
        return 'NULL'
    if isinstance(valor, bool):
        return 'TRUE' if valor else 'FALSE'
    if isinstance(valor, (int, float)):
        return repr(valor)
    if isinstance(valor, (date, datetime)):
        return "'" + valor.isoformat(sep=' ') + "'" if isinstance(valor, datetime) else "'" + valor.isoformat() + "'"
    return "'" + str(valor).replace('\\', '\\\\').replace("'", "''") + "'"


def insertar(salida, tabla, columnas, filas, lote=1000):
    for i in range(0, len(filas), lote):
        valores = ',\n'.join('(' + ', '.join(sql(v) for v in fila) + ')' for fila in filas[i:i + lote])
        salida.write(f"INSERT INTO {tabla} ({', '.join(columnas)}) VALUES\n{valores};\n")


def ruido_ar1(rng, n, desviacion, phi=0.6):
    """Ruido con memoria: un día alto suele seguir de otro día alto."""
    ruido = [rng.gauss(0, desviacion)]
    for _ in range(1, n):
        ruido.append(phi * ruido[-1] + rng.gauss(0, desviacion * math.sqrt(1 - phi ** 2)))
    return ruido


def niveles(escenario, fechas, rng, base):
    """Nivel diario de cada signo según el escenario (mismos patrones que pronostico/demo.py)."""
    n = len(fechas)
    nivel = {s: [base[s]] * n for s in SIGNOS}
    desviacion = {s: d for s, (_, d) in NORMAL.items()}
    fin_semana = [1.0 if f.weekday() >= 5 else 0.0 for f in fechas]
    if escenario == 'presion_sube':
        nivel['presion_sistolica'] = [base['presion_sistolica'] + 8 + 24 * t / (n - 1) + 6 * fin_semana[t] for t in range(n)]
        nivel['presion_diastolica'] = [base['presion_diastolica'] + 4 + 12 * t / (n - 1) + 4 * fin_semana[t] for t in range(n)]
    elif escenario == 'presion_baja':
        inicio = n - 60   # el tratamiento empieza dos meses antes del final
        efecto = [1 - math.exp(-max(0, t - inicio) / 15) for t in range(n)]
        nivel['presion_sistolica'] = [base['presion_sistolica'] + 38 - 30 * e for e in efecto]
        nivel['presion_diastolica'] = [base['presion_diastolica'] + 22 - 17 * e for e in efecto]
    elif escenario == 'infeccion':
        avance = [(max(0, t - (n - 12) + 1) / 12) ** 0.8 for t in range(n)]
        nivel['temperatura'] = [base['temperatura'] + 2.0 * a for a in avance]
        nivel['frecuencia_cardiaca'] = [base['frecuencia_cardiaca'] + 30 * a for a in avance]
        nivel['saturacion_oxigeno'] = [base['saturacion_oxigeno'] - 4.5 * a for a in avance]
    elif escenario == 'saturacion_baja':
        nivel['saturacion_oxigeno'] = [92.0] * n
        desviacion['saturacion_oxigeno'] = 1.6
        nivel['frecuencia_cardiaca'] = [base['frecuencia_cardiaca'] + 12] * n
    return {s: [nivel[s][t] + r for t, r in enumerate(ruido_ar1(rng, n, desviacion[s]))] for s in SIGNOS}


def redondear(signo, valor):
    if signo == 'temperatura':
        return round(valor, 1)
    if signo == 'saturacion_oxigeno':
        return float(min(100, round(valor)))
    return int(round(valor))


def pacientes_generados(rng, total):
    escenarios = ['estable'] * 14 + ['presion_sube'] * 2 + ['presion_baja', 'infeccion', 'saturacion_baja', 'poco_historial']
    usados = {nombre for _, _, nombre, _, _, _ in PACIENTES_FIJOS}
    filas = []
    for pid in range(18, total + 1):
        sexo = rng.choice('FM')
        while True:
            nombre = f"{rng.choice(NOMBRES_F if sexo == 'F' else NOMBRES_M)} {rng.choice(APELLIDOS)} {rng.choice(APELLIDOS)}"
            if nombre not in usados:
                usados.add(nombre)
                break
        medico = RIVERA if pid % 2 == 0 else ORTEGA    # casi mitad y mitad
        filas.append((pid, f'p{pid:02d}', nombre, sexo, medico, rng.choice(escenarios)))
    return filas


def generar(total_pacientes, semilla, salida):
    rng = random.Random(semilla)
    pacientes = PACIENTES_FIJOS + pacientes_generados(rng, total_pacientes)

    salida.write('-- Datos ficticios generados por db/seed/generar.py '
                 f'(semilla {semilla}, {total_pacientes} pacientes). No editar a mano.\n')
    salida.write('SET NAMES utf8mb4;\nSET autocommit = 0;\nSET unique_checks = 0;\n')

    insertar(salida, 'usuarios', ['id', 'clave', 'nombre', 'correo', 'perfil_id'], USUARIOS)
    filas_pacientes = []
    for pid, clave, nombre, sexo, medico, _ in pacientes:
        nacimiento = date(rng.randint(1945, 2005), rng.randint(1, 12), rng.randint(1, 28))
        filas_pacientes.append((pid, clave, nombre, nacimiento, sexo, medico, 4 if pid == 1 else None))
    insertar(salida, 'pacientes', ['id', 'clave', 'nombre', 'fecha_nacimiento', 'sexo', 'medico_id', 'usuario_id'], filas_pacientes)

    # --- Expediente ---
    antecedentes, alergias, medicamentos, laboratorios, consultas = [], [], [], [], []
    for pid, clave, _, _, medico, _ in pacientes:
        if clave in EXPEDIENTE_FIJO:
            ant, ale, med, lab, con = EXPEDIENTE_FIJO[clave]
        else:
            ant = rng.sample(ANTECEDENTES, rng.randint(1, 2))
            ale = [rng.choice(ALERGIAS)]
            med = [MEDICAMENTOS[a] for a in ant if a in MEDICAMENTOS] or ['No toma medicamentos de forma habitual.']
            lab = [((AGENDA - timedelta(days=rng.randint(20, 300))).isoformat(), 'Química sanguínea',
                    f'Glucosa en ayuno {rng.randint(78, 130)} mg/dL. Colesterol total {rng.randint(150, 240)} mg/dL.')] \
                if rng.random() < 0.6 else []
            con = [((AGENDA - timedelta(days=rng.randint(30, 330))).isoformat(), 'Consulta de control',
                    f'Revisión general. {ant[0]} Se mantienen las indicaciones.')] if rng.random() < 0.5 else []
        antecedentes += [(pid, a) for a in ant]
        alergias += [(pid, a) for a in ale]
        medicamentos += [(pid, m) for m in med]
        laboratorios += [(pid, f, e, r) for f, e, r in lab]
        consultas += [(pid, medico, f, m, r) for f, m, r in con]
    insertar(salida, 'antecedentes', ['paciente_id', 'descripcion'], antecedentes)
    insertar(salida, 'alergias', ['paciente_id', 'descripcion'], alergias)
    insertar(salida, 'medicamentos', ['paciente_id', 'descripcion'], medicamentos)
    insertar(salida, 'laboratorios', ['paciente_id', 'fecha', 'estudio', 'resultado'], laboratorios)
    insertar(salida, 'consultas_previas', ['paciente_id', 'medico_id', 'fecha', 'motivo', 'resumen'], consultas)

    # --- Signos vitales ---
    signos = []
    for pid, _, nombre, _, _, escenario in pacientes:
        dias = 10 if escenario == 'poco_historial' else DIAS
        fechas = [ULTIMO_DIA - timedelta(days=dias - 1 - i) for i in range(dias)]
        base = {s: v for s, (v, _) in NORMAL.items()}
        if pid > 6:   # cada paciente generado tiene su propio nivel normal
            base['frecuencia_cardiaca'] += rng.uniform(-10, 12)
            base['presion_sistolica'] += rng.uniform(-12, 14)
            base['presion_diastolica'] += rng.uniform(-8, 8)
            base['temperatura'] += rng.uniform(-0.2, 0.2)
            base['saturacion_oxigeno'] += rng.uniform(-1.0, 1.0)
        nivel = niveles(escenario, fechas, rng, base)
        constancia = rng.uniform(0.6, 0.95) if pid > 6 else 0.85   # qué tanto mide cada día
        filas_paciente = []
        for i, dia in enumerate(fechas):
            if i < dias - 1 and rng.random() > constancia:
                continue   # día sin registro (el último día siempre tiene medición)
            minutos = sorted(rng.randint(7 * 60, 21 * 60) for _ in range(1 if rng.random() < 0.6 else 2))
            for minuto in minutos:
                valores = {}
                for signo, (_, desviacion) in NORMAL.items():
                    valores[signo] = None if rng.random() < 0.06 else \
                        redondear(signo, nivel[signo][i] + rng.gauss(0, desviacion * 0.4))
                origen = 'enfermeria' if rng.random() < 0.4 else 'paciente'
                filas_paciente.append([pid, nombre, datetime.combine(dia, datetime.min.time()) + timedelta(minutes=minuto),
                                       *[valores[s] for s in SIGNOS], origen, False])
        # Errores de captura: los mismos de la demo y algunos más al azar
        if pid in (1, 2, 3) and len(filas_paciente) > 100:
            columna, valor = {1: (3 + 3, 365.0), 2: (3, 0), 3: (3 + 4, 9.8)}[pid]
            filas_paciente[len(filas_paciente) // 2][columna] = valor
        elif rng.random() < 0.05 and len(filas_paciente) > 20:
            columna, valor = rng.choice([(6, 365.0), (3, 0), (7, 9.8)])
            filas_paciente[rng.randrange(len(filas_paciente) - 10)][columna] = valor
        # Lecturas ya marcadas como atípicas por n8n: dos de Andrea y algunas al azar
        marcadas = [len(filas_paciente) // 3, 2 * len(filas_paciente) // 3] if pid == 1 else \
            [rng.randrange(len(filas_paciente)) for _ in range(rng.randint(0, 2))] if len(filas_paciente) > 30 else []
        for posicion in marcadas:
            filas_paciente[posicion][3] = rng.randint(125, 140)
            filas_paciente[posicion][-1] = True
        signos += filas_paciente
    insertar(salida, 'signos_vitales', ['paciente_id', 'paciente', 'medido_en', *SIGNOS, 'origen', 'es_atipica'], signos)

    # --- Citas (lógica de la demo de inasistencia) ---
    citas = []
    for pid, _, nombre, _, medico, _ in pacientes:
        tendencia = rng.uniform(0, 0.25)   # qué tan faltista es cada paciente
        dia = ULTIMO_DIA - timedelta(days=DIAS - 1 - rng.randint(0, 20))
        while dia <= ULTIMO_DIA:
            hora = rng.choice([8, 10, 13, 16, 18])
            programada = datetime.combine(dia, datetime.min.time()) + timedelta(hours=hora)
            anticipacion = rng.choice([1, 3, 7, 14, 28])
            reservada = programada - timedelta(days=anticipacion)
            probabilidad = .05 + .30 * (anticipacion >= 14) + .14 * (hora == 8) + tendencia
            sorteo = rng.random()
            estado = 'cancelada' if sorteo < .08 else 'inasistencia' if sorteo < .08 + probabilidad else 'asistio'
            resuelta = programada - timedelta(hours=3) if estado == 'cancelada' else programada + timedelta(hours=1)
            citas.append((pid, nombre, reservada, programada, estado, 'Pendiente', resuelta, medico))
            dia += timedelta(days=rng.randint(14, 45))
    # Programadas: las 6 de la agenda de la demo el 20 de noviembre y otras en dos semanas
    for pid, _, nombre, _, medico, _ in pacientes[:6]:
        programada = datetime.combine(AGENDA, datetime.min.time()) + timedelta(hours=8 + pid)
        anticipacion = [3, 14, 28, 7, 1, 21][pid - 1]
        citas.append((pid, nombre, programada - timedelta(days=anticipacion), programada, 'programada', 'Pendiente', None, medico))
    for pid, _, nombre, _, medico, _ in pacientes[6:]:
        if rng.random() < 0.35:
            programada = datetime.combine(AGENDA + timedelta(days=rng.randint(0, 14)), datetime.min.time()) \
                + timedelta(hours=rng.choice([8, 9, 10, 11, 12, 13, 16, 17, 18]))
            anticipacion = rng.choice([1, 3, 7, 14, 28])
            citas.append((pid, nombre, programada - timedelta(days=anticipacion), programada, 'programada', 'Pendiente', None, medico))
    insertar(salida, 'citas', ['paciente_id', 'paciente', 'reservada_en', 'programada_en', 'estado', 'confirmacion',
                               'resuelta_en', 'medico_id'], citas)

    salida.write('SET unique_checks = 1;\nCOMMIT;\n')
    return {'pacientes': len(pacientes), 'signos_vitales': len(signos), 'citas': len(citas),
            'antecedentes': len(antecedentes), 'alergias': len(alergias)}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--pacientes', type=int, default=300, help='total de pacientes (mínimo 17)')
    parser.add_argument('--semilla', type=int, default=46)
    args = parser.parse_args()
    if args.pacientes < 17:
        parser.error('Se necesitan al menos 17 pacientes (los de la tabla de equivalencias).')
    sys.stdout.reconfigure(encoding='utf-8', newline='\n')
    resumen = generar(args.pacientes, args.semilla, sys.stdout)
    print('Generado: ' + ', '.join(f'{k} {v}' for k, v in resumen.items()), file=sys.stderr)


if __name__ == '__main__':
    main()
