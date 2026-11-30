"""Entrena las redes LSTM de producción (una por signo) y guarda sus pesos.

Lee todas las mediciones de la MariaDB única (variables DB_*), arma la serie diaria
de cada paciente y entrena con los datos hasta el último día registrado. Los
últimos 14 días se reservan para calibrar la banda del 90 % (ver lstm.py).

Uso, desde pronostico/:
    DB_HOST=127.0.0.1 DB_PORT=3307 DB_USER=pronostico DB_PASSWORD=... python entrenar_lstm.py

Salida: modelos_entrenados/lstm_<signo>.pt (unos 30 KB cada uno) y
modelos_entrenados/entrenamiento.json con el resumen. La API los carga al arrancar.
"""
import json
import sys
import time
from datetime import datetime

import config
import datos
import lstm
from preparacion import series_por_signo


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if datos.origen_datos() != "mariadb":
        sys.exit("Define DB_HOST y las demás variables DB_*: las redes se entrenan con la MariaDB del proyecto.")
    inicio = time.perf_counter()
    mediciones = datos.cargar_mediciones()
    corte = mediciones["medido_en"].max().normalize()
    print(f"Mediciones: {len(mediciones)} de {mediciones['paciente_id'].nunique()} pacientes. "
          f"Corte: {corte.date()} (calibración: los {lstm.CALIBRACION} días anteriores).")
    series = series_por_signo(mediciones)

    resumen = {"fecha": datetime.now().isoformat(timespec="seconds"), "origen_datos": "mariadb",
               "corte": corte.date().isoformat(), "redes": {}}
    for signo in config.LISTA_SIGNOS:
        print(f"\nEntrenando {signo} ({len(series[signo])} pacientes)...", flush=True)
        red = lstm.entrenar(series[signo], signo, corte, mostrar=True)
        ruta = config.CARPETA_MODELOS / f"lstm_{signo}.pt"
        lstm.guardar(red, ruta)
        resumen["redes"][signo] = {**red.info, "archivo": ruta.name, "kb": round(ruta.stat().st_size / 1024, 1),
                                   "banda_paso1": [round(float(red.cuantil_inferior[0]), 3), round(float(red.cuantil_superior[0]), 3)]}
        print(f"  {red.info['ejemplos_entrenamiento']} ejemplos de entrenamiento, "
              f"{red.info['ejemplos_calibracion']} de calibración, {red.info['segundos_entrenamiento']} s -> {ruta.name}")

    with open(config.CARPETA_MODELOS / "entrenamiento.json", "w", encoding="utf-8") as archivo:
        json.dump(resumen, archivo, ensure_ascii=False, indent=2)
    print(f"\nTerminado en {time.perf_counter() - inicio:.0f} s. Resumen: {config.CARPETA_MODELOS / 'entrenamiento.json'}")


if __name__ == "__main__":
    main()
