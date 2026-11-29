#!/bin/bash
# Respaldo periódico de la base con mariadb-dump. Lo ejecuta el servicio `respaldo`
# de db/compose.yaml. Para un respaldo manual inmediato:
#   docker compose -f db/compose.yaml exec respaldo bash /respaldo.sh --una-vez
set -euo pipefail

respaldar() {
  local archivo="/respaldos/${MARIADB_DATABASE}-$(date +%Y%m%d-%H%M%S).sql.gz"
  # --single-transaction: copia consistente sin bloquear las tablas InnoDB
  # Se revisa el resultado a mano: dentro de `respaldar || ...` bash ignora set -e,
  # y sin esta revisión un volcado fallido dejaría un .sql.gz vacío que parece válido.
  if ! mariadb-dump --host=mariadb --user=respaldo --password="${DB_PASS_RESPALDO}" \
      --single-transaction --routines --triggers --events "${MARIADB_DATABASE}" | gzip > "${archivo}.tmp"; then
    rm -f "${archivo}.tmp"
    echo "$(date '+%F %T') el respaldo falló; no se guardó ningún archivo" >&2
    return 1
  fi
  mv "${archivo}.tmp" "${archivo}"
  echo "$(date '+%F %T') respaldo guardado: ${archivo}"
  # Conserva solo los 7 más recientes
  ls -1t /respaldos/*.sql.gz 2>/dev/null | tail -n +8 | xargs -r rm --
}

if [ "${1:-}" = "--una-vez" ]; then
  respaldar
  exit 0
fi

while true; do
  respaldar || echo "$(date '+%F %T') el respaldo falló; se reintenta en el siguiente ciclo" >&2
  sleep "$(( ${RESPALDO_CADA_HORAS:-24} * 3600 ))"
done
