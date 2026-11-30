"""Modelo LSTM global de PyTorch: interfaz, partición cronológica, banda y guardado."""
import numpy as np
import pandas as pd
import pytest

import config
import lstm
import modelos
from modelos import ErrorModelo, crear_modelo

CORTE = pd.Timestamp("2026-04-20")


def series_sinteticas(pacientes=30, dias=140, signo="frecuencia_cardiaca"):
    """Series con nivel propio por paciente, efecto de fin de semana, ruido y huecos."""
    rng = np.random.default_rng(7)
    fechas = pd.date_range("2026-01-01", periods=dias, freq="D")
    series = {}
    for pid in range(1, pacientes + 1):
        valores = 70 + rng.normal(0, 6) + 4 * (fechas.dayofweek >= 5) + rng.normal(0, 2, dias)
        valores[rng.random(dias) < 0.15] = np.nan
        series[pid] = pd.Series(valores, index=fechas, name=signo)
    return series


@pytest.fixture(scope="module")
def red():
    return lstm.entrenar(series_sinteticas(), "frecuencia_cardiaca", CORTE, epocas=2)


def test_ningun_dato_posterior_al_corte_entra_al_entrenamiento():
    """Entrenar con las series completas o recortadas al corte da exactamente la misma red."""
    completas = series_sinteticas()
    recortadas = {pid: serie.loc[:CORTE] for pid, serie in completas.items()}
    a = lstm.entrenar(completas, "frecuencia_cardiaca", CORTE, epocas=1)
    b = lstm.entrenar(recortadas, "frecuencia_cardiaca", CORTE, epocas=1)
    for pa, pb in zip(a.red.state_dict().values(), b.red.state_dict().values()):
        assert np.array_equal(pa.numpy(), pb.numpy())
    assert np.array_equal(a.cuantil_superior, b.cuantil_superior)


def test_las_ventanas_no_miran_despues_del_objetivo_maximo():
    serie = series_sinteticas(pacientes=1)[1]
    limite = pd.Timestamp("2026-03-01")
    _, _, mascaras, _ = lstm._ventanas(serie, "frecuencia_cardiaca", pd.Timestamp.min, limite, limite)
    origenes = [f for f in serie.index if lstm.VENTANA - 1 <= serie.index.get_loc(f) < len(serie) - 1]
    for mascara, origen in zip(mascaras, origenes):
        fechas = pd.date_range(origen + pd.Timedelta(days=1), periods=lstm.SALIDA, freq="D")
        assert not mascara[fechas > limite].any()


def test_la_lstm_cumple_la_interfaz_comun(red):
    serie = series_sinteticas(pacientes=1)[1].loc[:CORTE]
    tabla = crear_modelo("lstm", signo="frecuencia_cardiaca", red=red).ajustar(serie).pronosticar(7)
    assert list(tabla.columns) == ["fecha", "valor", "inferior", "superior"]
    assert len(tabla) == 7
    assert list(tabla["fecha"]) == list(pd.date_range(serie.dropna().index[-1] + pd.Timedelta(days=1), periods=7))
    assert (tabla["inferior"] <= tabla["valor"]).all() and (tabla["valor"] <= tabla["superior"]).all()
    assert 55 < tabla["valor"].mean() < 90        # en las unidades del paciente, no normalizado
    ancho = (tabla["superior"] - tabla["inferior"]).to_numpy()
    assert (np.diff(ancho) >= -1e-9).all()        # la banda no se angosta con el horizonte


def test_la_lstm_tolera_huecos_y_poco_historial(red):
    serie = series_sinteticas(pacientes=1)[1].loc[:CORTE].copy()
    serie.iloc[-10:-3] = np.nan                   # una semana sin mediciones
    assert len(crear_modelo("lstm", signo="frecuencia_cardiaca", red=red).ajustar(serie).pronosticar(5)) == 5
    corta = serie.dropna().iloc[-15:]             # menos de 28 días: se rellena con "sin dato"
    assert len(crear_modelo("lstm", signo="frecuencia_cardiaca", red=red).ajustar(corta).pronosticar(3)) == 3


def test_guardar_y_cargar_da_el_mismo_pronostico(red, tmp_path):
    ruta = tmp_path / "lstm_frecuencia_cardiaca.pt"
    lstm.guardar(red, ruta)
    cargada = lstm.cargar(ruta)
    serie = series_sinteticas(pacientes=1)[1].loc[:CORTE]
    a, b = red.pronosticar(serie, 7), cargada.pronosticar(serie, 7)
    for x, y in zip(a, b):
        assert np.allclose(x, y)
    assert cargada.corte == red.corte == "2026-04-20"


def test_la_red_de_otro_signo_se_rechaza(red):
    serie = series_sinteticas(pacientes=1, signo="temperatura")[1]
    with pytest.raises(ErrorModelo):
        crear_modelo("lstm", signo="temperatura", red=red).ajustar(serie)


def test_sin_pesos_el_servicio_usa_el_base_y_avisa(monkeypatch, tmp_path):
    import servicio
    monkeypatch.setattr(config, "CARPETA_MODELOS", tmp_path)
    monkeypatch.setattr(modelos, "_redes_produccion", {})
    respuesta = servicio.pronosticar_signo(4, "temperatura", 7, modelo="lstm")
    assert respuesta["modelo_usado"] == "base"
    assert any(a["regla"] == "AJUSTE" and "entrenar_lstm.py" in a["mensaje"] for a in respuesta["advertencias"])


def test_la_api_carga_las_redes_al_arrancar(red, monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import app as api
    lstm.guardar(red, tmp_path / "lstm_frecuencia_cardiaca.pt")
    monkeypatch.setattr(config, "CARPETA_MODELOS", tmp_path)
    monkeypatch.setattr(modelos, "_redes_produccion", {})
    with TestClient(api.app) as cliente:
        assert "frecuencia_cardiaca" in modelos._redes_produccion      # se cargó al arrancar
        assert "temperatura" not in modelos._redes_produccion          # sin archivo: no truena
        datos = cliente.get("/api/pronostico/pacientes/1/signos/frecuencia_cardiaca?modelo=lstm").json()
        assert datos["modelo_usado"] in ("lstm", "base")                # base si una regla la rechaza
        assert "LSTM global" in datos["descripcion_modelo"] or datos["modelo_usado"] == "base"
