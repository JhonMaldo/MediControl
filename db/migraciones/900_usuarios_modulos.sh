#!/bin/bash
# 900. Un usuario de MariaDB por módulo, con permisos mínimos.
# Lo ejecuta la imagen oficial de MariaDB al crear la base por primera vez
# (docker-entrypoint-initdb.d). Las contraseñas vienen de db/.env, nunca de Git.
#
#   pronostico    Gerald    lee pacientes (y su médico) y signos; guarda mediciones nuevas
#   inasistencia  Melanie   lee pacientes y citas; solo cambia `confirmacion`
#   expediente    Fabrizio y Daniel (RAG y resumen): solo lectura del expediente
#   automatizacion Jonathan (n8n): lee signos, marca es_atipica y registra alertas
#   respaldo      mariadb-dump: solo lectura y lo necesario para respaldar
#
# '%' permite conectar desde cualquier IP, pero el puerto 3306 solo se publica en
# la IP de la VPN del nodo de datos (db/compose.yaml), así que desde Internet no se llega.
set -euo pipefail

for variable in DB_PASS_PRONOSTICO DB_PASS_INASISTENCIA DB_PASS_EXPEDIENTE DB_PASS_AUTOMATIZACION DB_PASS_RESPALDO; do
  if [ -z "${!variable:-}" ]; then
    echo "Falta la variable $variable (revisa db/.env)" >&2
    exit 1
  fi
done

# Se usa el cliente `mariadb` y no docker_process_sql: en Windows el archivo se monta
# como ejecutable, la imagen lo ejecuta en vez de cargarlo y esa función no existe.
mariadb --protocol=socket --user=root --password="${MARIADB_ROOT_PASSWORD}" --database=mysql <<-SQL
	CREATE USER 'pronostico'@'%' IDENTIFIED BY '${DB_PASS_PRONOSTICO}';
	GRANT SELECT ON ${MARIADB_DATABASE}.pacientes TO 'pronostico'@'%';
	GRANT SELECT, INSERT ON ${MARIADB_DATABASE}.signos_vitales TO 'pronostico'@'%';
	GRANT SELECT ON ${MARIADB_DATABASE}.v_signos_diarios TO 'pronostico'@'%';
	GRANT SELECT ON ${MARIADB_DATABASE}.v_pacientes_medico TO 'pronostico'@'%';

	CREATE USER 'inasistencia'@'%' IDENTIFIED BY '${DB_PASS_INASISTENCIA}';
	GRANT SELECT ON ${MARIADB_DATABASE}.pacientes TO 'inasistencia'@'%';
	GRANT SELECT ON ${MARIADB_DATABASE}.citas TO 'inasistencia'@'%';
	GRANT UPDATE (confirmacion) ON ${MARIADB_DATABASE}.citas TO 'inasistencia'@'%';
	-- TEMPORAL: inasistencia/app.py ejecuta "ALTER TABLE citas ADD COLUMN IF NOT EXISTS
	-- confirmacion" en cada arranque. Sin este permiso falla con ERROR 1142 (aunque la columna
	-- ya exista) y la API no arranca. Se retira cuando Melanie quite ese ALTER de su código.
	GRANT ALTER ON ${MARIADB_DATABASE}.citas TO 'inasistencia'@'%';
	GRANT SELECT ON ${MARIADB_DATABASE}.v_asistencia_paciente TO 'inasistencia'@'%';

	CREATE USER 'expediente'@'%' IDENTIFIED BY '${DB_PASS_EXPEDIENTE}';
	GRANT SELECT ON ${MARIADB_DATABASE}.pacientes TO 'expediente'@'%';
	GRANT SELECT ON ${MARIADB_DATABASE}.v_pacientes_medico TO 'expediente'@'%';
	GRANT SELECT ON ${MARIADB_DATABASE}.antecedentes TO 'expediente'@'%';
	GRANT SELECT ON ${MARIADB_DATABASE}.alergias TO 'expediente'@'%';
	GRANT SELECT ON ${MARIADB_DATABASE}.medicamentos TO 'expediente'@'%';
	GRANT SELECT ON ${MARIADB_DATABASE}.laboratorios TO 'expediente'@'%';
	GRANT SELECT ON ${MARIADB_DATABASE}.consultas_previas TO 'expediente'@'%';
	GRANT SELECT ON ${MARIADB_DATABASE}.valoraciones TO 'expediente'@'%';
	GRANT SELECT ON ${MARIADB_DATABASE}.notas_soap TO 'expediente'@'%';
	GRANT SELECT ON ${MARIADB_DATABASE}.signos_vitales TO 'expediente'@'%';

	CREATE USER 'automatizacion'@'%' IDENTIFIED BY '${DB_PASS_AUTOMATIZACION}';
	GRANT SELECT ON ${MARIADB_DATABASE}.pacientes TO 'automatizacion'@'%';
	GRANT SELECT ON ${MARIADB_DATABASE}.signos_vitales TO 'automatizacion'@'%';
	GRANT UPDATE (es_atipica) ON ${MARIADB_DATABASE}.signos_vitales TO 'automatizacion'@'%';
	GRANT SELECT, INSERT ON ${MARIADB_DATABASE}.alertas TO 'automatizacion'@'%';
	GRANT UPDATE (enviada_en, canal) ON ${MARIADB_DATABASE}.alertas TO 'automatizacion'@'%';

	CREATE USER 'respaldo'@'%' IDENTIFIED BY '${DB_PASS_RESPALDO}';
	GRANT SELECT, SHOW VIEW, TRIGGER, LOCK TABLES, EVENT ON ${MARIADB_DATABASE}.* TO 'respaldo'@'%';
	GRANT RELOAD, PROCESS ON *.* TO 'respaldo'@'%';
SQL

echo "Usuarios por módulo creados."
