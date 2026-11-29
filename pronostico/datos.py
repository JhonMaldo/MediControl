"""Acceso a datos del pronóstico: MariaDB única del proyecto.

Es el único módulo que sabe de dónde vienen los datos.
    - Flujo normal: lee y escribe en MariaDB (variables DB_HOST, DB_PORT, DB_NAME,
      DB_USER y DB_PASSWORD; usuario `pronostico` con permisos mínimos).
    - Solo para las pruebas: con PRONOSTICO_MODO_DEMO=1 y sin DB_HOST usa los datos
      ficticios de demo.py en memoria (tests/conftest.py lo activa).
    - Sin ninguna de las dos, la API responde 503: nunca muestra datos de demostración
      por accidente.

Este módulo NO detecta lecturas atípicas: eso lo hace el flujo de n8n (Jonathan).
Solo separa las filas que ya llegan marcadas con es_atipica = TRUE.
"""
import os
import threading
from datetime import datetime

import pandas as pd

import config
from demo import PACIENTES, demo_rows

COLUMNAS_TABLA = ["paciente_id", "paciente", "medido_en", *config.LISTA_SIGNOS, "origen", "es_atipica"]


class BaseNoDisponible(Exception):
    """MariaDB no responde o la conexión no está configurada."""


def origen_datos():
    if os.environ.get("DB_HOST"):
        return "mariadb"
    if os.environ.get("PRONOSTICO_MODO_DEMO") == "1":
        return "demo"
    return "sin_configurar"


def _revisar_configuracion():
    if origen_datos() == "sin_configurar":
        raise BaseNoDisponible("Falta DB_HOST: el pronóstico solo trabaja con la MariaDB del proyecto.")


# ---------------------------------------------------------------------------
# MariaDB
# ---------------------------------------------------------------------------
def _conectar():
    import pymysql
    try:
        return pymysql.connect(
            host=os.environ["DB_HOST"], port=int(os.environ.get("DB_PORT", "3306")),
            user=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"],
            database=os.environ.get("DB_NAME", "medicontrol"), cursorclass=pymysql.cursors.DictCursor,
            connect_timeout=5, read_timeout=10, write_timeout=10, charset="utf8mb4",
            # autocommit: cada consulta ve los datos más recientes. Sin esto, una conexión
            # reutilizada se queda con una "foto" vieja y no vería las mediciones nuevas.
            autocommit=True,
        )
    except (pymysql.MySQLError, KeyError) as error:
        raise BaseNoDisponible(str(error)) from error


# Una conexión por hilo de trabajo, reutilizada entre peticiones. Abrir una conexión
# cuesta ~130 ms (casi todo en preparar el cifrado TLS) y la consulta de la caché solo
# 2 ms: sin reutilizar, ninguna respuesta desde la caché bajaría de 100 ms.
_local = threading.local()


def _conexion():
    import pymysql
    conexion = getattr(_local, "conexion", None)
    if conexion is not None:
        try:
            conexion.ping(reconnect=False)   # ¿sigue viva? (MariaDB reiniciada, red caída)
            return conexion
        except pymysql.MySQLError:
            _descartar()
    _local.conexion = _conectar()
    return _local.conexion


def _descartar():
    conexion = getattr(_local, "conexion", None)
    _local.conexion = None
    if conexion is not None:
        try:
            conexion.close()
        except Exception:
            pass


def _ejecutar(sql, parametros=(), escritura=False):
    import pymysql
    try:
        with _conexion().cursor() as cursor:
            cursor.execute(sql, parametros)
            return cursor.lastrowid if escritura else cursor.fetchall()
    except pymysql.MySQLError as error:
        _descartar()
        raise BaseNoDisponible(str(error)) from error


def _consultar(sql, parametros=()):
    return _ejecutar(sql, parametros)


# ---------------------------------------------------------------------------
# Datos de demostración en memoria (solo pruebas)
# ---------------------------------------------------------------------------
_demo = None


def _tabla_demo():
    global _demo
    if _demo is None:
        tabla = pd.DataFrame(demo_rows())
        tabla.insert(0, "id", range(1, len(tabla) + 1))
        _demo = tabla
    return _demo


def reiniciar_demo():
    """Vuelve los datos en memoria a su estado inicial (lo usan las pruebas)."""
    global _demo
    _demo = None


# ---------------------------------------------------------------------------
# Funciones públicas
# ---------------------------------------------------------------------------
def _normalizar(tabla):
    """Mismas columnas y tipos sin importar el origen."""
    tabla = pd.DataFrame(tabla, columns=config.COLUMNAS)
    tabla["id"] = tabla["id"].astype("int64")
    tabla["paciente_id"] = tabla["paciente_id"].astype("int64")
    tabla["medido_en"] = pd.to_datetime(tabla["medido_en"])
    for signo in config.LISTA_SIGNOS:
        # DECIMAL llega como Decimal y los vacíos como None: todo pasa a float
        tabla[signo] = pd.to_numeric(tabla[signo].astype(object), errors="coerce").astype(float)
    tabla["es_atipica"] = tabla["es_atipica"].fillna(False).astype(bool)
    return tabla.sort_values(["paciente_id", "medido_en", "id"]).reset_index(drop=True)


def cargar_mediciones(paciente_id=None):
    """Mediciones de un paciente (o de todos) con las columnas de config.COLUMNAS."""
    _revisar_configuracion()
    if origen_datos() == "mariadb":
        sql = f"SELECT id, {', '.join(COLUMNAS_TABLA)} FROM signos_vitales"
        parametros = ()
        if paciente_id is not None:
            sql += " WHERE paciente_id = %s"
            parametros = (int(paciente_id),)
        return _normalizar(_consultar(sql + " ORDER BY paciente_id, medido_en, id", parametros))
    tabla = _tabla_demo()
    if paciente_id is not None:
        tabla = tabla[tabla["paciente_id"] == int(paciente_id)]
    return _normalizar(tabla.copy())


def huella(paciente_id):
    """(número de mediciones, última medido_en, número de atípicas) de un paciente.

    Es la llave de la caché. En MariaDB es una consulta ligera que resuelve el índice
    (paciente_id, medido_en) sin traer las ~400 filas del paciente: así una respuesta
    desde la caché no paga la lectura completa del historial.
    """
    _revisar_configuracion()
    if origen_datos() == "mariadb":
        fila = _consultar("SELECT COUNT(*) AS n, MAX(medido_en) AS ultima, COALESCE(SUM(es_atipica), 0) AS atipicas "
                          "FROM signos_vitales WHERE paciente_id = %s", (int(paciente_id),))[0]
        return int(fila["n"]), pd.Timestamp(fila["ultima"]) if fila["ultima"] else None, int(fila["atipicas"])
    tabla = _tabla_demo()
    tabla = tabla[tabla["paciente_id"] == int(paciente_id)]
    if tabla.empty:
        return 0, None, 0
    return len(tabla), pd.Timestamp(tabla["medido_en"].max()), int(tabla["es_atipica"].sum())


def listar_pacientes(medico=None):
    """[{id, nombre}]. Con `medico` (clave, por ejemplo 'rivera'), solo sus pacientes."""
    _revisar_configuracion()
    if origen_datos() == "mariadb":
        if medico:
            filas = _consultar("SELECT id, nombre FROM v_pacientes_medico WHERE medico_clave = %s ORDER BY nombre", (medico,))
        else:
            filas = _consultar("SELECT id, nombre FROM pacientes ORDER BY id")
        return [{"id": int(f["id"]), "nombre": f["nombre"]} for f in filas]
    # En la demo todos los pacientes son de la Dra. Rivera
    if medico and medico != "rivera":
        return []
    return [{"id": pid, "nombre": nombre} for pid, nombre in PACIENTES.items()]


def nombre_paciente(paciente_id):
    """Nombre del paciente, o None si no existe."""
    _revisar_configuracion()
    if origen_datos() == "mariadb":
        filas = _consultar("SELECT nombre FROM pacientes WHERE id = %s", (int(paciente_id),))
        return filas[0]["nombre"] if filas else None
    return PACIENTES.get(int(paciente_id))


def guardar_medicion(medicion):
    """Inserta una medición ya validada y regresa su id.

    `medicion` trae paciente_id, medido_en (datetime), origen y los signos (None si no
    se midieron). El nombre del paciente lo llena el trigger de MariaDB.
    """
    _revisar_configuracion()
    columnas = ["paciente_id", "medido_en", *config.LISTA_SIGNOS, "origen"]
    if origen_datos() == "mariadb":
        return int(_ejecutar(
            f"INSERT INTO signos_vitales ({', '.join(columnas)}) VALUES ({', '.join(['%s'] * len(columnas))})",
            tuple(medicion[c] for c in columnas), escritura=True))
    global _demo
    tabla = _tabla_demo()
    nueva = {c: medicion[c] for c in columnas}
    nueva.update(id=int(tabla["id"].max()) + 1, paciente=PACIENTES[int(medicion["paciente_id"])], es_atipica=False)
    _demo = pd.concat([tabla, pd.DataFrame([nueva])], ignore_index=True)
    return nueva["id"]


def ahora():
    """Hora actual del servidor (se puede reemplazar en las pruebas)."""
    return datetime.now()


def separar_atipicas(mediciones):
    """Quita las filas con es_atipica = TRUE. Regresa (tabla sin ellas, cuántas había)."""
    marcadas = mediciones["es_atipica"].astype(bool)
    return mediciones[~marcadas], int(marcadas.sum())
