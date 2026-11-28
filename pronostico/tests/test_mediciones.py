"""Entrada del módulo (POST /api/pronostico/mediciones) y recorrido completo
Entrada -> Proceso IA -> Salida."""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

import app as api
import datos

AHORA = datetime(2026, 11, 20, 10, 0)


@pytest.fixture()
def cliente(monkeypatch):
    monkeypatch.setattr(datos, "ahora", lambda: AHORA)
    with TestClient(api.app) as cliente:
        yield cliente


def medicion(**cambios):
    base = {"paciente_id": 4, "medido_en": "2026-11-20T09:30", "origen": "paciente",
            "frecuencia_cardiaca": 110, "presion_sistolica": 118, "presion_diastolica": 76,
            "temperatura": 39.4, "saturacion_oxigeno": 93}
    base.update(cambios)
    return {k: v for k, v in base.items() if v is not ...}


def test_guarda_una_medicion_valida(cliente):
    respuesta = cliente.post("/api/pronostico/mediciones", json=medicion())
    assert respuesta.status_code == 201
    guardada = respuesta.json()
    assert guardada["paciente"] == "Sofía Pérez"
    assert guardada["medido_en"] == "2026-11-20T09:30"
    assert guardada["temperatura"] == 39.4 and guardada["origen"] == "paciente"
    assert isinstance(guardada["id"], int)
    ultima = datos.cargar_mediciones(4).iloc[-1]
    assert ultima["id"] == guardada["id"] and ultima["temperatura"] == 39.4


def test_temperatura_y_saturacion_son_opcionales(cliente):
    respuesta = cliente.post("/api/pronostico/mediciones",
                             json=medicion(temperatura=..., saturacion_oxigeno=..., origen="enfermeria"))
    assert respuesta.status_code == 201
    assert respuesta.json()["temperatura"] is None
    assert respuesta.json()["origen"] == "enfermeria"


@pytest.mark.parametrize("cambios, mensaje", [
    ({"presion_sistolica": 70, "presion_diastolica": 80}, "sistólica debe ser mayor"),
    ({"presion_diastolica": ...}, "sistólica y la diastólica juntas"),
    ({"temperatura": 365}, "Temperatura debe estar entre 33 y 43"),
    ({"frecuencia_cardiaca": 0}, "Frecuencia cardíaca debe estar entre 30 y 220"),
    ({"saturacion_oxigeno": 9.8}, "Saturación de oxígeno debe estar entre 70 y 100"),
    ({"frecuencia_cardiaca": 72.5}, "debe ser un número entero"),
    ({"frecuencia_cardiaca": "rápida"}, "debe ser un número"),
    ({"medido_en": "2026-11-25T09:00"}, "no puede estar en el futuro"),
    ({"medido_en": "20/11/2026"}, "fecha y hora válida"),
    ({"origen": "medico"}, "origen debe ser"),
    ({"paciente_id": 99}, "No existe el paciente 99"),
    ({"paciente_id": "4"}, "paciente_id debe ser"),
    ({"frecuencia_cardiaca": ..., "presion_sistolica": ..., "presion_diastolica": ...,
      "temperatura": ..., "saturacion_oxigeno": ...}, "al menos un signo"),
])
def test_rechaza_datos_no_validos_con_422_en_espanol(cliente, cambios, mensaje):
    antes = len(datos.cargar_mediciones(4))
    respuesta = cliente.post("/api/pronostico/mediciones", json=medicion(**cambios))
    assert respuesta.status_code == 422
    assert any(mensaje in detalle for detalle in respuesta.json()["detalles"]), respuesta.json()
    assert len(datos.cargar_mediciones(4)) == antes   # no se guardó nada


def test_cuerpo_que_no_es_json(cliente):
    respuesta = cliente.post("/api/pronostico/mediciones", content=b"no es json",
                             headers={"Content-Type": "application/json"})
    assert respuesta.status_code == 422


def test_la_cache_responde_rapido_y_lo_dice(cliente):
    ruta = "/api/pronostico/pacientes/4/signos/temperatura?horizonte=7"
    primera = cliente.get(ruta).json()
    segunda = cliente.get(ruta).json()
    assert primera["desde_cache"] is False
    assert segunda["desde_cache"] is True
    assert segunda["pronostico"] == primera["pronostico"]
    assert segunda["segundos_calculo"] < primera["segundos_calculo"]


def test_una_medicion_nueva_recalcula_el_pronostico(cliente):
    """Recorrido completo: GET -> POST de una medición -> GET. La medición aparece en
    el historial y el pronóstico se recalcula (no sale de la caché)."""
    ruta = "/api/pronostico/pacientes/4/signos/temperatura?horizonte=7"
    antes = cliente.get(ruta).json()
    assert cliente.get(ruta).json()["desde_cache"] is True
    assert antes["historial"][-1]["fecha"] == "2026-11-19"

    guardada = cliente.post("/api/pronostico/mediciones", json=medicion(temperatura=39.6))
    assert guardada.status_code == 201

    despues = cliente.get(ruta).json()
    assert despues["desde_cache"] is False
    assert despues["historial"][-1] == {"fecha": "2026-11-20", "valor": 39.6}
    assert despues["pronostico"][0]["fecha"] == "2026-11-21"
    assert despues["pronostico"] != antes["pronostico"]
    assert despues["pronostico"][0]["valor"] > antes["pronostico"][0]["valor"]   # sigue la fiebre
    assert despues["calidad_datos"]["dias_totales"] == antes["calidad_datos"]["dias_totales"] + 1


def test_sin_base_configurada_responde_503(monkeypatch):
    monkeypatch.delenv("PRONOSTICO_MODO_DEMO")
    with TestClient(api.app) as cliente:
        assert cliente.get("/api/pronostico/salud").json()["origen_datos"] == "sin_configurar"
        assert cliente.get("/api/pronostico/pacientes/1/signos/temperatura").status_code == 503
        assert cliente.post("/api/pronostico/mediciones", json=medicion()).status_code == 503


def test_lista_de_pacientes_por_medico(cliente):
    assert len(cliente.get("/api/pronostico/pacientes?medico=rivera").json()) == 6
    assert cliente.get("/api/pronostico/pacientes?medico=ortega").json() == []


def test_la_huella_ligera_coincide_con_la_de_las_mediciones_cargadas():
    """La consulta ligera de la caché y el cálculo sobre el historial dan la misma llave,
    así la ruta de un signo reutiliza lo que calculó la ruta de todo el paciente."""
    import servicio
    for paciente_id in (1, 4, 6):
        assert datos.huella(paciente_id) == servicio._huella(datos.cargar_mediciones(paciente_id))
    assert datos.huella(99) == (0, None, 0)
    servicio.pronosticar_paciente(4, 3)
    assert servicio.pronosticar_signo(4, "temperatura", 3)["desde_cache"] is True
