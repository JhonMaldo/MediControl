# MariaDB única con las migraciones del proyecto ya adentro.
# Se construye desde la raíz del repositorio (lo hace el compose).
# Va en una imagen y no montada desde el repositorio porque Dokploy vuelve a clonar
# el repositorio en cada despliegue y no recomienda montar archivos de él.
#
# DATOS_DEMO=1 (por defecto): también carga los datos históricos ficticios de
# db/seed/generar.py la primera vez que se crea la base (300 pacientes, un año). Las
# APIs los necesitan para arrancar: inasistencia entrena al iniciar y pide al menos
# 40 citas resueltas. Con datos reales: --build-arg DATOS_DEMO=0.

# 1) Generar el SQL de los datos ficticios (solo biblioteca estándar de Python)
FROM python:3.11-slim AS datos
ARG DATOS_DEMO=1
COPY db/seed/generar.py /generar.py
RUN if [ "$DATOS_DEMO" = "1" ]; then \
      python /generar.py > /950_datos_demo.sql; \
    else \
      echo "-- Sin datos de demostración (DATOS_DEMO=0)" > /950_datos_demo.sql; \
    fi

# 2) MariaDB con migraciones, datos y script de respaldo
FROM mariadb:11.4
COPY db/migraciones/ /docker-entrypoint-initdb.d/
# 950: después de 900_usuarios_modulos.sh, así las migraciones ya crearon las tablas
COPY --from=datos /950_datos_demo.sql /docker-entrypoint-initdb.d/950_datos_demo.sql
COPY db/respaldo.sh /respaldo.sh
# Los .sql se leen; el .sh se ejecuta. Permisos explícitos para no depender del sistema
# donde se clonó el repositorio (en Windows todo aparece como ejecutable).
RUN chmod 644 /docker-entrypoint-initdb.d/*.sql \
 && chmod 755 /docker-entrypoint-initdb.d/*.sh /respaldo.sh
