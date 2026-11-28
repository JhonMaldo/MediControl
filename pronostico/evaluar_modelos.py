"""Compara los modelos base, ARIMA, Prophet y LSTM (PyTorch) y elige el mejor por signo.

Validación con origen móvil y partición cronológica
---------------------------------------------------
Se toman 4 fechas de corte comunes para todos los pacientes: los últimos 4 bloques
de 7 días antes del último día con datos. En cada corte:
  - cada modelo se entrena SOLO con datos hasta esa fecha (ARIMA, Prophet y el base,
    con los últimos 180 días del paciente; la LSTM global se vuelve a entrenar con
    las series de todos los pacientes hasta esa fecha),
  - pronostica los 7 días siguientes,
  - y se compara contra lo que realmente se registró esos días.
Como las fechas de corte son las mismas para todos, ningún dato posterior al corte
entra al entrenamiento de ese corte, ni siquiera el de otro paciente.

Por tiempo, ARIMA y Prophet se evalúan en una muestra fija de pacientes (los 6 de
la demostración y otros al azar con semilla 46). La LSTM se entrena con todos.

Regla de elección por signo: el modelo de menor MAE, siempre que su cobertura sea
de al menos 75 % y no tenga más rechazos que el modelo base. Si ninguno cumple,
se usa el base.

Uso, desde pronostico/ (con las variables DB_* de la base única):
    python evaluar_modelos.py                 # 40 pacientes, los 4 modelos
    python evaluar_modelos.py --pacientes 20 --modelos base arima lstm
Salida: resultados/evaluacion.csv y resultados/modelo_elegido.json
"""
import argparse
import json
import random
import sys
import time
from datetime import datetime

import numpy as np
import pandas as pd

import coherencia as coh
import config
from datos import cargar_mediciones, origen_datos
from modelos import crear_modelo
from preparacion import recortar, series_por_signo

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def elegir_muestra(ids, cantidad, semilla=46):
    """Los pacientes 1-6 (los de la demostración) y otros al azar, siempre los mismos."""
    fijos = [i for i in range(1, 7) if i in ids]
    resto = sorted(set(ids) - set(fijos))
    extra = random.Random(semilla).sample(resto, max(0, min(len(resto), cantidad - len(fijos))))
    return sorted(fijos + extra)


def fechas_de_corte(mediciones, cortes=config.EVAL_CORTES, bloque=config.EVAL_BLOQUE):
    fin = mediciones["medido_en"].max().normalize()
    return {c: fin - pd.Timedelta(days=bloque * c) for c in range(cortes, 0, -1)}


def entrenar_redes(series, cortes, mostrar):
    """Una LSTM global por corte y signo, con los datos de todos los pacientes hasta el corte."""
    import lstm
    redes, segundos = {}, {}
    for c, corte in cortes.items():
        for signo in config.LISTA_SIGNOS:
            if mostrar:
                print(f"  entrenando LSTM {signo} hasta {corte.date()}...", flush=True)
            red = lstm.entrenar(series[signo], signo, corte)
            redes[(c, signo)] = red
            segundos[(c, signo)] = red.info["segundos_entrenamiento"]
    return redes, segundos


def evaluar(mediciones=None, modelos=config.MODELOS, pacientes=40, cortes=config.EVAL_CORTES,
            bloque=config.EVAL_BLOQUE, mostrar_avance=True):
    """Regresa (detalle por ejercicio, resumen por signo y modelo, información de la corrida)."""
    mediciones = cargar_mediciones() if mediciones is None else mediciones
    series = series_por_signo(mediciones)
    fechas = fechas_de_corte(mediciones, cortes, bloque)
    muestra = elegir_muestra(sorted(mediciones["paciente_id"].unique()), pacientes)
    redes, segundos_red = entrenar_redes(series, fechas, mostrar_avance) if "lstm" in modelos else ({}, {})

    filas, pronosticos = [], {}
    for paciente_id in muestra:
        for signo in config.LISTA_SIGNOS:
            serie = series[signo].get(paciente_id)
            if serie is None:
                continue
            for c, corte in fechas.items():
                entrenamiento = serie.loc[:corte]
                prueba = serie.loc[corte + pd.Timedelta(days=1):corte + pd.Timedelta(days=bloque)]
                if entrenamiento.notna().sum() < config.MIN_DIAS_CON_DATO or prueba.notna().sum() == 0:
                    continue
                entrenamiento = recortar(entrenamiento.loc[:entrenamiento.last_valid_index()])
                for nombre in modelos:
                    inicio = time.perf_counter()
                    fallo = False
                    try:
                        modelo = crear_modelo(nombre, signo=signo, red=redes.get((c, signo)))
                        pron = modelo.ajustar(entrenamiento).pronosticar(bloque)
                    except Exception:
                        fallo = True
                        pron = crear_modelo("base").ajustar(entrenamiento).pronosticar(bloque)
                    segundos = time.perf_counter() - inicio
                    rechazo = fallo or coh.verificar_rechazo(signo, entrenamiento, pron) is not None
                    pron = coh.regla_r3(signo, pron)
                    pronosticos[(paciente_id, c, nombre, signo)] = pron

                    # Comparar solo en los días de prueba que sí tienen registro
                    real = prueba.reindex(pron["fecha"]).to_numpy()
                    ok = ~np.isnan(real)
                    err = real[ok] - pron["valor"].to_numpy()[ok]
                    dentro = ((real[ok] >= pron["inferior"].to_numpy()[ok]) & (real[ok] <= pron["superior"].to_numpy()[ok]))
                    filas.append({"paciente_id": paciente_id, "signo": signo, "corte": corte.date(), "num_corte": c,
                                  "modelo": nombre, "n": int(ok.sum()), "suma_abs": float(np.abs(err).sum()),
                                  "suma_cuad": float(np.square(err).sum()), "dentro": int(dentro.sum()),
                                  "rechazado": bool(rechazo), "fallo": fallo, "segundos": segundos})
        if mostrar_avance:
            print(f"  evaluado paciente {paciente_id}", flush=True)

    detalle = pd.DataFrame(filas)
    # R6: si la sistólica proyectada no supera a la diastólica, se rechazan ambas
    for (pac, c, nombre, signo), pron in pronosticos.items():
        if signo != "presion_sistolica":
            continue
        dia = pronosticos.get((pac, c, nombre, "presion_diastolica"))
        if dia is not None and coh.regla_r6(pron, dia):
            marca = ((detalle["paciente_id"] == pac) & (detalle["modelo"] == nombre) & (detalle["num_corte"] == c)
                     & detalle["signo"].isin(["presion_sistolica", "presion_diastolica"]))
            detalle.loc[marca, "rechazado"] = True

    info = {"pacientes_evaluados": len(muestra), "muestra": [int(p) for p in muestra],
            "cortes": [f.date().isoformat() for f in fechas.values()],
            "entrenamiento_lstm_segundos": round(sum(segundos_red.values()), 1)}
    return detalle, resumir(detalle, segundos_red), info


def resumir(detalle, segundos_red=None):
    g = detalle.groupby(["signo", "modelo"])
    resumen = pd.DataFrame({
        "ejercicios": g.size(),
        "valores_comparados": g["n"].sum(),
        "MAE": g["suma_abs"].sum() / g["n"].sum(),
        "RMSE": np.sqrt(g["suma_cuad"].sum() / g["n"].sum()),
        "cobertura_pct": 100 * g["dentro"].sum() / g["n"].sum(),
        "rechazos_pct": 100 * g["rechazado"].mean(),
        "segundos_promedio": g["segundos"].mean(),
    }).reset_index()
    mae_base = resumen[resumen["modelo"] == "base"].set_index("signo")["MAE"]
    resumen["mejora_vs_base_pct"] = 100 * (resumen["signo"].map(mae_base) - resumen["MAE"]) / resumen["signo"].map(mae_base)
    # Entrenamiento de la LSTM global (una vez por corte y signo; no entra en segundos_promedio)
    resumen["entrenamiento_s"] = [
        round(sum(s for (c, sig), s in (segundos_red or {}).items() if sig == fila.signo) / max(1, config.EVAL_CORTES), 1)
        if fila.modelo == "lstm" else 0.0 for fila in resumen.itertuples()]
    orden_signo = {s: i for i, s in enumerate(config.LISTA_SIGNOS)}
    orden_modelo = {m: i for i, m in enumerate(config.MODELOS)}
    resumen = resumen.sort_values(["signo", "modelo"], key=lambda col: col.map(orden_signo if col.name == "signo" else orden_modelo))
    return resumen.round({"MAE": 3, "RMSE": 3, "cobertura_pct": 1, "rechazos_pct": 1, "segundos_promedio": 3,
                          "mejora_vs_base_pct": 1}).reset_index(drop=True)


def elegir(resumen):
    """Aplica la regla de elección. Regresa (modelo por signo, motivo por signo)."""
    elegidos, motivos = {}, {}
    for signo in config.LISTA_SIGNOS:
        tabla = resumen[resumen["signo"] == signo].set_index("modelo")
        if tabla.empty or "base" not in tabla.index:
            elegidos[signo], motivos[signo] = "base", "Sin datos para evaluar."
            continue
        aptos = tabla[(tabla["cobertura_pct"] >= config.COBERTURA_MINIMA)
                      & (tabla["rechazos_pct"] <= tabla.loc["base", "rechazos_pct"])]
        if aptos.empty:
            elegidos[signo] = "base"
            motivos[signo] = "Ningún modelo cumplió cobertura y rechazos; se usa el base."
            continue
        ganador = aptos["MAE"].idxmin()
        fila = tabla.loc[ganador]
        elegidos[signo] = ganador
        descartados = [f"{m} (cobertura {tabla.loc[m, 'cobertura_pct']:.1f} %, rechazos {tabla.loc[m, 'rechazos_pct']:.1f} %)"
                       for m in tabla.index if m not in aptos.index]
        motivos[signo] = (f"Menor MAE entre los aptos ({fila['MAE']:.3f}, cobertura {fila['cobertura_pct']:.1f} %, "
                          f"mejora vs base {fila['mejora_vs_base_pct']:.1f} %)"
                          + (f"; no aptos: {', '.join(descartados)}" if descartados else ""))
    return elegidos, motivos


def main():
    parser = argparse.ArgumentParser(description="Compara los modelos de pronóstico")
    parser.add_argument("--pacientes", type=int, default=40, help="pacientes evaluados (incluye siempre los 1-6)")
    parser.add_argument("--modelos", nargs="+", default=config.MODELOS, choices=config.MODELOS)
    args = parser.parse_args()
    if origen_datos() == "sin_configurar":
        sys.exit("Define DB_HOST y las demás variables DB_*: la evaluación lee la MariaDB del proyecto.")

    print(f"Evaluando {', '.join(args.modelos)} con origen móvil ({config.EVAL_CORTES} cortes de "
          f"{config.EVAL_BLOQUE} días, datos: {origen_datos()})...")
    inicio = time.perf_counter()
    detalle, resumen, info = evaluar(modelos=args.modelos, pacientes=args.pacientes)
    elegidos, motivos = elegir(resumen)

    config.CARPETA_RESULTADOS.mkdir(exist_ok=True)
    resumen.to_csv(config.RUTA_EVALUACION, index=False, encoding="utf-8")
    salida = {
        "fecha": datetime.now().isoformat(timespec="seconds"),
        "origen_datos": origen_datos(),
        "criterio": (f"Por signo: menor MAE con cobertura >= {config.COBERTURA_MINIMA:g} % y no más rechazos que el "
                     f"modelo base; si ninguno cumple, base. Origen móvil con partición cronológica: "
                     f"{config.EVAL_CORTES} cortes comunes de {config.EVAL_BLOQUE} días, banda "
                     f"{int(100 * config.NIVEL_CONFIANZA)} %, entrenamiento con los últimos "
                     f"{config.VENTANA_ENTRENAMIENTO_DIAS} días."),
        **info,
        "segundos_totales": round(time.perf_counter() - inicio),
        "modelos": elegidos,
        "motivos": motivos,
    }
    with open(config.RUTA_MODELO_ELEGIDO, "w", encoding="utf-8") as archivo:
        json.dump(salida, archivo, ensure_ascii=False, indent=2)

    print(f"\nTerminado en {time.perf_counter() - inicio:.0f} s (entrenamiento de la LSTM: "
          f"{info['entrenamiento_lstm_segundos']} s). Cortes: {', '.join(info['cortes'])}.\n")
    print("Resultados por signo y modelo (MAE y RMSE en la unidad del signo):\n")
    with pd.option_context("display.width", 220, "display.max_columns", 20):
        print(resumen.to_string(index=False))
    print("\nModelo elegido por signo:")
    for signo in config.LISTA_SIGNOS:
        print(f"  {signo:<20} -> {elegidos[signo]:<8} {motivos[signo]}")
    print(f"\nGuardado: {config.RUTA_EVALUACION}\nGuardado: {config.RUTA_MODELO_ELEGIDO}")


if __name__ == "__main__":
    main()
