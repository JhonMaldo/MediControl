# MariaDB única con las migraciones del proyecto ya adentro.
# Se construye desde la raíz del repositorio (lo hace compose.yaml de este nodo).
# Va en una imagen y no montada desde el repositorio porque Dokploy vuelve a clonar
# el repositorio en cada despliegue y no recomienda montar archivos de él.
FROM mariadb:11.4
COPY db/migraciones/ /docker-entrypoint-initdb.d/
COPY db/respaldo.sh /respaldo.sh
# Los .sql se leen; el .sh se ejecuta. Permisos explícitos para no depender del sistema
# donde se clonó el repositorio (en Windows todo aparece como ejecutable).
RUN chmod 644 /docker-entrypoint-initdb.d/*.sql \
 && chmod 755 /docker-entrypoint-initdb.d/*.sh /respaldo.sh
