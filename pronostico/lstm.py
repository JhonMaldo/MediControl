"""Modelo LSTM global en PyTorch (CPU) para pronosticar signos vitales.

Idea en pocas palabras
----------------------
- Hay una red por signo, entrenada con las series de TODOS los pacientes (modelo
  global). Una red por paciente tendría ~180 días para aprender miles de pesos:
  memorizaría el ruido y además habría que entrenarla en cada petición.
- Cada ejemplo es una ventana: los últimos 28 días de un paciente (entrada) y los
  30 días siguientes (salida). Los valores se normalizan con el nivel y la
  variación de esa misma ventana, así un paciente con pulso habitual de 90 y otro
  de 65 se ven parecidos para la red.
- Entrada por día: valor normalizado (0 si no hubo medición), marca de "hubo
  medición" (1/0) y el día de la semana (seno y coseno), para el efecto de fin de
  semana. No se inventan valores: los huecos se le indican a la red con la marca.
- Partición cronológica: con una fecha de corte, solo se usan días <= corte.
  Los últimos 14 días antes del corte se reservan para calibrar la banda: las
  ventanas cuyo objetivo cae ahí no se usan para entrenar.
- Banda del 90 %: cuantiles 5 % y 95 % de los errores (residuos) de la red en ese
  tramo de calibración, por paso del horizonte. Es una calibración por residuos de
  validación, sin suponer que el error es normal.

Interfaz usada por modelos.ModeloLSTM:
    red = entrenar(series, signo, corte)     # series: {paciente_id: serie diaria}
    guardar(red, ruta) / cargar(ruta)
    valor, inferior, superior = red.pronosticar(serie, h)
"""
import math
import time
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

import config

VENTANA = 28            # días de entrada
SALIDA = 30             # días que pronostica la red (horizonte máximo de la API)
CALIBRACION = 14        # días antes del corte reservados para calibrar la banda
OCULTA = 32             # tamaño del estado de la LSTM
EPOCAS = 6
LOTE = 256
TASA = 3e-3
SEMILLA = 46
MINIMO_OBSERVADO = 0.5  # una ventana necesita al menos la mitad de sus días con dato

# Escala mínima para normalizar (evita dividir entre ~0 en ventanas muy planas)
ESCALA_MINIMA = {
    "frecuencia_cardiaca": 2.0, "presion_sistolica": 3.0, "presion_diastolica": 2.0,
    "temperatura": 0.1, "saturacion_oxigeno": 0.5,
}


def _torch():
    import torch
    torch.set_num_threads(max(1, min(4, torch.get_num_threads())))
    return torch


def _crear_red(torch):
    class RedLSTM(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.lstm = torch.nn.LSTM(input_size=4, hidden_size=OCULTA, batch_first=True)
            self.salida = torch.nn.Linear(OCULTA, SALIDA)

        def forward(self, x):
            _, (estado, _) = self.lstm(x)
            return self.salida(estado[-1])

    return RedLSTM()


def _dia_semana(fechas):
    dia = np.asarray(pd.DatetimeIndex(fechas).dayofweek, dtype=np.float32)
    return np.sin(2 * math.pi * dia / 7), np.cos(2 * math.pi * dia / 7)


def _normalizacion(valores, signo):
    observados = valores[~np.isnan(valores)]
    centro = float(observados.mean())
    escala = max(float(observados.std()) if len(observados) > 1 else 0.0, ESCALA_MINIMA[signo])
    return centro, escala


def _entrada(valores, fechas, centro, escala):
    """(VENTANA, 4): valor normalizado, marca de dato y día de la semana."""
    marca = (~np.isnan(valores)).astype(np.float32)
    normal = np.where(marca == 1, (valores - centro) / escala, 0.0).astype(np.float32)
    seno, coseno = _dia_semana(fechas)
    return np.stack([normal, marca, seno, coseno], axis=1)


def _ventanas(serie, signo, origen_minimo, origen_maximo, objetivo_maximo):
    """Ejemplos de una serie diaria. `origen` es el último día de la entrada.

    Solo entran los objetivos con fecha <= objetivo_maximo: nada posterior al corte.
    """
    serie = serie.asfreq("D")
    valores = serie.to_numpy(dtype=float)
    fechas = serie.index
    xs, ys, ms, escalas = [], [], [], []
    for fin in range(VENTANA - 1, len(valores) - 1):
        origen = fechas[fin]
        if origen < origen_minimo or origen > origen_maximo:
            continue
        entrada = valores[fin - VENTANA + 1:fin + 1]
        if np.mean(~np.isnan(entrada)) < MINIMO_OBSERVADO:
            continue
        objetivo = np.full(SALIDA, np.nan)
        disponibles = valores[fin + 1:fin + 1 + SALIDA]
        objetivo[:len(disponibles)] = disponibles
        fechas_objetivo = pd.date_range(origen + pd.Timedelta(days=1), periods=SALIDA, freq="D")
        objetivo[fechas_objetivo > objetivo_maximo] = np.nan     # partición cronológica
        if np.isnan(objetivo).all():
            continue
        centro, escala = _normalizacion(entrada, signo)
        xs.append(_entrada(entrada, fechas[fin - VENTANA + 1:fin + 1], centro, escala))
        mascara = ~np.isnan(objetivo)
        ys.append(np.where(mascara, (objetivo - centro) / escala, 0.0))
        ms.append(mascara)
        escalas.append(escala)
    return xs, ys, ms, escalas


@dataclass
class RedEntrenada:
    """Red lista para pronosticar, con su banda calibrada."""
    signo: str
    red: object
    cuantil_inferior: np.ndarray        # por paso del horizonte, en unidades normalizadas
    cuantil_superior: np.ndarray
    corte: str
    info: dict = field(default_factory=dict)

    def pronosticar(self, serie, h):
        """(valor, inferior, superior) para h días después del último día de la serie."""
        if h > SALIDA:
            raise ValueError(f"La LSTM pronostica hasta {SALIDA} días.")
        torch = _torch()
        serie = serie.asfreq("D")
        fin = serie.index[-1]
        fechas = pd.date_range(fin - pd.Timedelta(days=VENTANA - 1), fin, freq="D")
        valores = serie.reindex(fechas).to_numpy(dtype=float)   # días previos al inicio: sin dato
        if np.isnan(valores).all():
            raise ValueError("No hay mediciones en los últimos 28 días.")
        centro, escala = _normalizacion(valores, self.signo)
        x = torch.tensor(_entrada(valores, fechas, centro, escala)[None, :, :])
        self.red.eval()
        with torch.no_grad():
            normal = self.red(x).numpy()[0][:h]
        valor = centro + escala * normal
        inferior = centro + escala * (normal + self.cuantil_inferior[:h])
        superior = centro + escala * (normal + self.cuantil_superior[:h])
        return valor, np.minimum(inferior, valor), np.maximum(superior, valor)


def entrenar(series, signo, corte, nivel=config.NIVEL_CONFIANZA, epocas=EPOCAS, mostrar=False):
    """Entrena la red global de un signo con los datos hasta `corte` (inclusive).

    series: {paciente_id: serie diaria del signo}. Las fechas posteriores al corte se
    descartan antes de armar cualquier ejemplo.
    """
    torch = _torch()
    torch.manual_seed(SEMILLA)
    np.random.seed(SEMILLA)
    corte = pd.Timestamp(corte)
    inicio_calibracion = corte - pd.Timedelta(days=CALIBRACION)
    inicio = time.perf_counter()

    entrenamiento, calibracion = ([], [], [], []), ([], [], [], [])
    for serie in series.values():
        serie = serie.loc[:corte]
        if serie.notna().sum() < config.MIN_DIAS_CON_DATO:
            continue
        # Entrenamiento: objetivos que terminan antes del tramo de calibración
        for lista, parte in zip(entrenamiento, _ventanas(serie, signo, pd.Timestamp.min, corte, inicio_calibracion)):
            lista.extend(parte)
        # Calibración: ventanas que empiezan a pronosticar dentro del tramo reservado
        for lista, parte in zip(calibracion, _ventanas(serie, signo, inicio_calibracion, corte, corte)):
            lista.extend(parte)
    if len(entrenamiento[0]) < 100 or len(calibracion[0]) < 20:
        raise ValueError(f"Muy pocos ejemplos para entrenar la LSTM de {signo} ({len(entrenamiento[0])}).")

    x = torch.tensor(np.stack(entrenamiento[0]), dtype=torch.float32)
    y = torch.tensor(np.stack(entrenamiento[1]), dtype=torch.float32)
    m = torch.tensor(np.stack(entrenamiento[2]), dtype=torch.float32)
    red = _crear_red(torch)
    optimizador = torch.optim.Adam(red.parameters(), lr=TASA)
    generador = torch.Generator().manual_seed(SEMILLA)
    perdidas = []
    for epoca in range(epocas):
        red.train()
        orden = torch.randperm(len(x), generator=generador)
        total = 0.0
        for i in range(0, len(x), LOTE):
            lote = orden[i:i + LOTE]
            prediccion = red(x[lote])
            # Error solo en los días que sí tienen medición (máscara)
            perdida = (torch.nn.functional.huber_loss(prediccion, y[lote], reduction="none") * m[lote]).sum() \
                / m[lote].sum().clamp(min=1)
            optimizador.zero_grad()
            perdida.backward()
            optimizador.step()
            total += perdida.item() * len(lote)
        perdidas.append(total / len(x))
        if mostrar:
            print(f"    {signo} época {epoca + 1}/{epocas}: pérdida {perdidas[-1]:.4f}", flush=True)

    # Banda: cuantiles de los residuos en el tramo de calibración, por paso
    red.eval()
    with torch.no_grad():
        prediccion = red(torch.tensor(np.stack(calibracion[0]), dtype=torch.float32)).numpy()
    objetivo = np.stack(calibracion[1])
    mascara = np.stack(calibracion[2])
    residuos = np.where(mascara, objetivo - prediccion, np.nan)
    alfa = (1 - nivel) / 2
    inferior = np.full(SALIDA, np.nan)
    superior = np.full(SALIDA, np.nan)
    for paso in range(SALIDA):
        r = residuos[:, paso][~np.isnan(residuos[:, paso])]
        if len(r) >= 20:
            inferior[paso], superior[paso] = np.quantile(r, alfa), np.quantile(r, 1 - alfa)
    # Los pasos lejanos casi no tienen objetivos en 14 días de calibración: se
    # extienden con el último cuantil disponible, creciendo como raíz del horizonte.
    ultimo = int(np.flatnonzero(~np.isnan(inferior))[-1])
    for paso in range(ultimo + 1, SALIDA):
        factor = math.sqrt((paso + 1) / (ultimo + 1))
        inferior[paso], superior[paso] = inferior[ultimo] * factor, superior[ultimo] * factor
    inferior = np.minimum.accumulate(np.minimum(inferior, 0))
    superior = np.maximum.accumulate(np.maximum(superior, 0))

    info = {"ejemplos_entrenamiento": len(x), "ejemplos_calibracion": len(calibracion[0]),
            "perdidas": [round(p, 4) for p in perdidas], "segundos_entrenamiento": round(time.perf_counter() - inicio, 1),
            "pacientes": len(series), "corte": corte.date().isoformat(), "nivel": nivel}
    return RedEntrenada(signo, red, inferior, superior, corte.date().isoformat(), info)


def guardar(entrenada, ruta):
    torch = _torch()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"signo": entrenada.signo, "pesos": entrenada.red.state_dict(),
                "cuantil_inferior": entrenada.cuantil_inferior.tolist(),
                "cuantil_superior": entrenada.cuantil_superior.tolist(),
                "corte": entrenada.corte, "info": entrenada.info,
                "arquitectura": {"ventana": VENTANA, "salida": SALIDA, "oculta": OCULTA},
                "torch": str(torch.__version__)}, ruta)


def cargar(ruta):
    torch = _torch()
    datos = torch.load(ruta, map_location="cpu", weights_only=True)
    if datos["arquitectura"] != {"ventana": VENTANA, "salida": SALIDA, "oculta": OCULTA}:
        raise ValueError(f"{ruta.name} se entrenó con otra arquitectura; vuelve a correr entrenar_lstm.py.")
    red = _crear_red(torch)
    red.load_state_dict(datos["pesos"])
    red.eval()
    return RedEntrenada(datos["signo"], red, np.array(datos["cuantil_inferior"]),
                        np.array(datos["cuantil_superior"]), datos["corte"], datos["info"])
