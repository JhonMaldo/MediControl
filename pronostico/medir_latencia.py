"""Mide la latencia del pronóstico con los datos masivos de MariaDB.

Metas (por signo y por petición, incluida la lectura de MariaDB):
    - sin caché (calcula el modelo):  menos de 2 s
    - con caché (misma consulta otra vez): menos de 100 ms

Uso, desde pronostico/ y con las variables DB_* de la base única:
    DB_HOST=127.0.0.1 DB_PORT=3307 DB_USER=pronostico DB_PASSWORD=... python medir_latencia.py
    python medir_latencia.py --pacientes 20 --horizonte 7

Guarda el resultado en resultados/latencia.json.
"""
import argparse
import json
import random
import statistics
import sys
import time
from datetime import datetime

import config
import datos
import servicio

META_SIN_CACHE = 2.0
META_CON_CACHE = 0.100


def percentil(valores, p):
    ordenados = sorted(valores)
    return ordenados[min(len(ordenados) - 1, int(round(p / 100 * (len(ordenados) - 1))))]


def main():
    parser = argparse.ArgumentParser(description="Mide la latencia del pronóstico")
    parser.add_argument("--pacientes", type=int, default=20, help="cuántos pacientes al azar (semilla fija)")
    parser.add_argument("--horizonte", type=int, default=config.HORIZONTE_DEFECTO)
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if datos.origen_datos() != "mariadb":
        sys.exit("Define DB_HOST y las demás variables DB_*: la medición se hace contra MariaDB.")
    todos = [p["id"] for p in datos.listar_pacientes()]
    muestra = sorted(random.Random(46).sample(todos, min(args.pacientes, len(todos))))
    print(f"Midiendo {len(muestra)} pacientes x {len(config.LISTA_SIGNOS)} signos, horizonte {args.horizonte} días...")

    tiempos = {s: {"sin_cache": [], "con_cache": []} for s in config.LISTA_SIGNOS}
    servicio.limpiar_cache()
    for paciente_id in muestra:
        for signo in config.LISTA_SIGNOS:
            for tipo in ("sin_cache", "con_cache"):
                inicio = time.perf_counter()
                respuesta = servicio.pronosticar_signo(paciente_id, signo, args.horizonte)
                tiempos[signo][tipo].append(time.perf_counter() - inicio)
                assert respuesta["desde_cache"] is (tipo == "con_cache")

    resumen = {}
    print(f"\n{'signo':<22}{'sin caché: mediana / p95 / máx (s)':<38}{'con caché: mediana / p95 / máx (ms)'}")
    for signo, t in tiempos.items():
        sin, con = t["sin_cache"], t["con_cache"]
        resumen[signo] = {
            "sin_cache_s": {"mediana": round(statistics.median(sin), 3), "p95": round(percentil(sin, 95), 3), "max": round(max(sin), 3)},
            "con_cache_ms": {"mediana": round(1000 * statistics.median(con), 1), "p95": round(1000 * percentil(con, 95), 1),
                             "max": round(1000 * max(con), 1)},
        }
        r = resumen[signo]
        print(f"{signo:<22}{r['sin_cache_s']['mediana']:>8} / {r['sin_cache_s']['p95']:>6} / {r['sin_cache_s']['max']:>6}"
              f"{'':<14}{r['con_cache_ms']['mediana']:>6} / {r['con_cache_ms']['p95']:>6} / {r['con_cache_ms']['max']:>6}")

    p95_sin = max(r["sin_cache_s"]["p95"] for r in resumen.values())
    p95_con = max(r["con_cache_ms"]["p95"] for r in resumen.values()) / 1000
    cumple = {"sin_cache": p95_sin < META_SIN_CACHE, "con_cache": p95_con < META_CON_CACHE}
    print(f"\nMeta sin caché (< {META_SIN_CACHE} s, p95): {'CUMPLE' if cumple['sin_cache'] else 'NO CUMPLE'} ({p95_sin:.3f} s)")
    print(f"Meta con caché (< {int(META_CON_CACHE * 1000)} ms, p95): {'CUMPLE' if cumple['con_cache'] else 'NO CUMPLE'} ({p95_con * 1000:.1f} ms)")

    salida = {"fecha": datetime.now().isoformat(timespec="seconds"), "origen_datos": datos.origen_datos(),
              "pacientes_medidos": len(muestra), "horizonte": args.horizonte,
              "metas": {"sin_cache_s": META_SIN_CACHE, "con_cache_ms": META_CON_CACHE * 1000},
              "cumple": cumple, "por_signo": resumen}
    config.CARPETA_RESULTADOS.mkdir(exist_ok=True)
    with open(config.CARPETA_RESULTADOS / "latencia.json", "w", encoding="utf-8") as archivo:
        json.dump(salida, archivo, ensure_ascii=False, indent=2)
    print(f"\nGuardado: {config.CARPETA_RESULTADOS / 'latencia.json'}")


if __name__ == "__main__":
    main()
