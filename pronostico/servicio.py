"""Servicio de pronóstico: une carga, preparación, modelo, verificación y caché.

Es lo único que usa la API:
    pacientes(medico=None)
    registrar_medicion(datos_recibidos)            # entrada: valida y guarda en MariaDB
    pronosticar_signo(paciente_id, signo, horizonte, modelo=None)
    pronosticar_paciente(paciente_id, horizonte)   # 5 signos + regla R6
"""
import copy
import json
import math
import time
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

import coherencia as coh
import config
import datos
from modelos import ErrorModelo, crear_modelo
from preparacion import preparar, recortar


class PacienteNoEncontrado(Exception):
    pass


class ParametroInvalido(Exception):
    pass


class MedicionInvalida(Exception):
    """La medición recibida no pasó la validación (la API responde 422)."""

    def __init__(self, detalles):
        super().__init__(detalles[0])
        self.detalles = detalles


def modelos_elegidos():
    """Modelo por signo según resultados/modelo_elegido.json. Sin archivo: ARIMA."""
    try:
        with open(config.RUTA_MODELO_ELEGIDO, encoding="utf-8") as archivo:
            elegidos = json.load(archivo).get("modelos", {})
    except (OSError, ValueError):
        elegidos = {}
    return {signo: elegidos.get(signo, config.MODELO_POR_DEFECTO) for signo in config.LISTA_SIGNOS}


def validar(signo=None, horizonte=config.HORIZONTE_DEFECTO, modelo=None):
    if signo is not None and signo not in config.SIGNOS:
        raise ParametroInvalido(f"Signo no válido: '{signo}'. Usa uno de: {', '.join(config.LISTA_SIGNOS)}.")
    if not isinstance(horizonte, int) or not 1 <= horizonte <= config.HORIZONTE_MAXIMO:
        raise ParametroInvalido(f"El horizonte debe ser un número entero de 1 a {config.HORIZONTE_MAXIMO} días.")
    if modelo is not None and modelo not in config.MODELOS:
        raise ParametroInvalido(f"Modelo no válido: '{modelo}'. Usa uno de: {', '.join(config.MODELOS)}.")


def pacientes(medico=None):
    return datos.listar_pacientes(medico)


def _mediciones(paciente_id):
    """Mediciones y nombre del paciente. Un paciente sin mediciones también es válido."""
    mediciones = datos.cargar_mediciones(paciente_id)
    if not mediciones.empty:
        return mediciones, mediciones["paciente"].iloc[-1]
    nombre = datos.nombre_paciente(paciente_id)
    if nombre is None:
        raise PacienteNoEncontrado(f"No existe el paciente {paciente_id}.")
    return mediciones, nombre


# ---------------------------------------------------------------------------
# Entrada: nueva medición
# ---------------------------------------------------------------------------
ORIGENES = ("paciente", "enfermeria")
SIGNOS_ENTEROS = ("frecuencia_cardiaca", "presion_sistolica", "presion_diastolica")   # SMALLINT en MariaDB


def _es_numero(valor):
    return isinstance(valor, (int, float)) and not isinstance(valor, bool) and math.isfinite(valor)


def validar_medicion(recibido):
    """Revisa la medición y la deja lista para guardar. Lanza MedicionInvalida con
    todos los problemas encontrados, cada uno con un mensaje en español."""
    if not isinstance(recibido, dict):
        raise MedicionInvalida(["El cuerpo debe ser un objeto JSON con los datos de la medición."])
    errores = []
    medicion = {}

    paciente_id = recibido.get("paciente_id")
    if not (isinstance(paciente_id, int) and not isinstance(paciente_id, bool) and paciente_id > 0):
        errores.append("paciente_id debe ser un número entero positivo.")
    else:
        medicion["paciente_id"] = paciente_id

    texto = recibido.get("medido_en")
    try:
        medido_en = datetime.fromisoformat(texto).replace(tzinfo=None, microsecond=0) if isinstance(texto, str) else None
    except ValueError:
        medido_en = None
    if medido_en is None:
        errores.append("medido_en debe ser una fecha y hora válida, por ejemplo 2026-11-20T09:30.")
    elif medido_en > datos.ahora() + timedelta(minutes=5):
        errores.append("La fecha de la medición no puede estar en el futuro.")
    elif medido_en.year < 2000:
        errores.append("La fecha de la medición es demasiado antigua.")
    else:
        medicion["medido_en"] = medido_en

    origen = recibido.get("origen")
    if origen not in ORIGENES:
        errores.append("origen debe ser 'paciente' o 'enfermeria'.")
    else:
        medicion["origen"] = origen

    for signo, info in config.SIGNOS.items():
        valor = recibido.get(signo)
        medicion[signo] = None
        if valor is None:
            continue
        minimo, maximo = info["posible"]
        if not _es_numero(valor):
            errores.append(f"{info['nombre']} debe ser un número.")
        elif signo in SIGNOS_ENTEROS and valor != int(valor):
            errores.append(f"{info['nombre']} debe ser un número entero.")
        elif not minimo <= valor <= maximo:
            errores.append(f"{info['nombre']} debe estar entre {minimo} y {maximo} {info['unidad']}.")
        else:
            medicion[signo] = int(valor) if signo in SIGNOS_ENTEROS else round(float(valor), 1)

    if all(recibido.get(signo) is None for signo in config.SIGNOS):
        errores.append("Captura al menos un signo vital.")
    sistolica, diastolica = recibido.get("presion_sistolica"), recibido.get("presion_diastolica")
    if (sistolica is None) != (diastolica is None):
        errores.append("Captura la presión sistólica y la diastólica juntas.")
    elif _es_numero(sistolica) and _es_numero(diastolica) and sistolica <= diastolica:
        errores.append("La presión sistólica debe ser mayor que la diastólica.")

    if not errores and datos.nombre_paciente(medicion["paciente_id"]) is None:
        errores.append(f"No existe el paciente {medicion['paciente_id']}.")
    if errores:
        raise MedicionInvalida(errores)
    return medicion


def registrar_medicion(recibido):
    """Valida y guarda una medición en signos_vitales. Regresa la medición guardada."""
    medicion = validar_medicion(recibido)
    nuevo_id = datos.guardar_medicion(medicion)
    return {"id": nuevo_id, **medicion, "medido_en": medicion["medido_en"].isoformat(timespec="minutes"),
            "paciente": datos.nombre_paciente(medicion["paciente_id"]), "es_atipica": False}


def _numero(valor):
    return None if valor is None or pd.isna(valor) else round(float(valor), 2)


def _ajustar(nombre, serie, horizonte):
    modelo = crear_modelo(nombre, signo=serie.name).ajustar(serie)
    return modelo, modelo.pronosticar(horizonte)


def calcular(serie, calidad, signo, horizonte, modelo):
    """Pronóstico ya verificado. Regresa (tabla o None, modelo_usado, descripcion, advertencias)."""
    r0 = coh.regla_r0(calidad)
    if r0:
        return None, None, None, [r0]

    advertencias = []
    try:
        ajustado, tabla = _ajustar(modelo, serie, horizonte)
        rechazo = coh.verificar_rechazo(signo, serie, tabla) if modelo != "base" else None
        if rechazo:
            advertencias.append(rechazo)
            tabla = None
    except (ErrorModelo, ValueError, np.linalg.LinAlgError) as error:
        advertencias.append(coh.advertencia("AJUSTE", coh.RECHAZO, f"El modelo {modelo} no se pudo ajustar ({error})."))
        tabla = None

    usado = modelo
    if tabla is None:   # respaldo: modelo base
        ajustado, tabla = _ajustar("base", serie, horizonte)
        usado = "base"
        advertencias.append(coh.advertencia(advertencias[-1]["regla"], coh.AVISO,
                                            f"Se muestra el modelo base en lugar de {modelo}."))
    tabla, avisos = coh.aplicar_correcciones_y_avisos(signo, serie, tabla)
    return tabla, usado, ajustado.descripcion, advertencias + avisos


_cache = {}
_CACHE_MAXIMO = 300


def _huella(mediciones):
    """La misma huella que datos.huella(), calculada sobre mediciones ya cargadas."""
    if mediciones.empty:
        return 0, None, 0
    return len(mediciones), pd.Timestamp(mediciones["medido_en"].max()), int(mediciones["es_atipica"].sum())


def pronosticar_signo(paciente_id, signo, horizonte=config.HORIZONTE_DEFECTO, modelo=None, cargados=None):
    """Pronóstico de un signo. segundos_calculo mide ESTA respuesta (incluida la lectura
    de MariaDB) y desde_cache dice si salió de la caché, para que la latencia no engañe."""
    inicio = time.perf_counter()
    validar(signo, horizonte, modelo)
    modelo = modelo or modelos_elegidos()[signo]

    # Caché: paciente, signo, horizonte, modelo, número de mediciones, última fecha
    # medida y número de atípicas (por si n8n marca una ya existente). Una medición
    # nueva cambia el número de mediciones y obliga a recalcular. La huella sale de
    # una consulta ligera: solo si no hay caché se lee el historial completo.
    huella = datos.huella(paciente_id) if cargados is None else _huella(cargados[0])
    clave = (int(paciente_id), signo, horizonte, modelo, *huella)
    if clave in _cache:
        respuesta = copy.deepcopy(_cache[clave])
        respuesta.update(desde_cache=True, segundos_calculo=round(time.perf_counter() - inicio, 3))
        return respuesta
    mediciones, nombre = _mediciones(paciente_id) if cargados is None else cargados

    serie, calidad = preparar(mediciones, signo)
    # El historial completo se devuelve para la gráfica; los modelos ven los últimos 180 días
    tabla, usado, descripcion, advertencias = calcular(recortar(serie), calidad, signo, horizonte, modelo)
    info = config.SIGNOS[signo]
    respuesta = {
        "paciente_id": int(paciente_id),
        "paciente": nombre,
        "signo": signo,
        "nombre": info["nombre"],
        "unidad": info["unidad"],
        "rango_referencia": list(info["referencia"]),
        "nivel_confianza": config.NIVEL_CONFIANZA,
        "horizonte": horizonte,
        "historial": [{"fecha": f.strftime("%Y-%m-%d"), "valor": _numero(v)} for f, v in serie.items()],
        "pronostico": [] if tabla is None else [
            {"fecha": f.strftime("%Y-%m-%d"), "valor": _numero(v), "inferior": _numero(i), "superior": _numero(s)}
            for f, v, i, s in tabla[["fecha", "valor", "inferior", "superior"]].itertuples(index=False)],
        "modelo_usado": usado,
        "descripcion_modelo": descripcion,
        "advertencias": advertencias,
        "calidad_datos": calidad,
        "nota": config.NOTA,
        "desde_cache": False,
        "segundos_calculo": round(time.perf_counter() - inicio, 3),
    }
    if len(_cache) >= _CACHE_MAXIMO:
        _cache.pop(next(iter(_cache)))
    _cache[clave] = copy.deepcopy(respuesta)
    return respuesta


def _tabla(pronostico):
    tabla = pd.DataFrame(pronostico)
    tabla["fecha"] = pd.to_datetime(tabla["fecha"])
    return tabla


def pronosticar_paciente(paciente_id, horizonte=config.HORIZONTE_DEFECTO):
    """Los 5 signos. R6: si la sistólica no supera a la diastólica, ambas pasan al base."""
    validar(None, horizonte)
    cargados = _mediciones(paciente_id)
    signos = {s: pronosticar_signo(paciente_id, s, horizonte, cargados=cargados) for s in config.LISTA_SIGNOS}

    sistolica, diastolica = signos["presion_sistolica"], signos["presion_diastolica"]
    if sistolica["pronostico"] and diastolica["pronostico"]:
        r6 = coh.regla_r6(_tabla(sistolica["pronostico"]), _tabla(diastolica["pronostico"]))
        if r6:
            for signo in ("presion_sistolica", "presion_diastolica"):
                if signos[signo]["modelo_usado"] != "base":
                    signos[signo] = pronosticar_signo(paciente_id, signo, horizonte, "base", cargados)
                signos[signo]["advertencias"].insert(0, r6)

    return {"paciente_id": int(paciente_id), "paciente": sistolica["paciente"], "horizonte": horizonte,
            "nivel_confianza": config.NIVEL_CONFIANZA, "nota": config.NOTA, "signos": list(signos.values())}


def limpiar_cache():
    _cache.clear()
