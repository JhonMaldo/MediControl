-- 003. Signos vitales (pronóstico de tendencias, Gerald; lecturas atípicas, Jonathan).
-- Mismas columnas que pronostico/schema.sql. Se agrega la llave foránea hacia pacientes.
--
-- Sin CHECK de rangos a propósito: los errores de captura (365, 0, 9.8) se guardan
-- y la limpieza del pronóstico los descarta. es_atipica la marca el flujo de n8n.
-- Sin particiones: MariaDB no permite llaves foráneas en tablas particionadas
-- (ver db/README.md, "Decisiones").

CREATE TABLE signos_vitales (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  paciente_id BIGINT UNSIGNED NOT NULL,
  paciente VARCHAR(120) NOT NULL DEFAULT '',
  medido_en DATETIME NOT NULL,
  frecuencia_cardiaca SMALLINT NULL,
  presion_sistolica SMALLINT NULL,
  presion_diastolica SMALLINT NULL,
  temperatura DECIMAL(4,1) NULL,
  saturacion_oxigeno DECIMAL(4,1) NULL,
  origen ENUM('paciente', 'enfermeria') NOT NULL,
  es_atipica BOOLEAN NOT NULL DEFAULT FALSE,
  CONSTRAINT fk_signos_paciente FOREIGN KEY (paciente_id) REFERENCES pacientes (id),
  -- Pronóstico: WHERE paciente_id = ? ORDER BY medido_en
  INDEX historial (paciente_id, medido_en)
);
