-- 002. Citas (módulo de predicción de inasistencia, Melanie).
-- Se conservan exactamente las columnas, índices y CHECK de inasistencia/schema.sql,
-- incluida `confirmacion`. Se agrega la llave foránea hacia pacientes.
--
-- `paciente` (nombre) se conserva por compatibilidad: la API de inasistencia lo lee.
-- Para que nunca se desincronice, lo llenan los triggers de 007_triggers.sql.

CREATE TABLE citas (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  paciente_id BIGINT UNSIGNED NOT NULL,
  paciente VARCHAR(120) NOT NULL DEFAULT '',
  reservada_en DATETIME NOT NULL,
  programada_en DATETIME NOT NULL,
  estado ENUM('programada', 'asistio', 'inasistencia', 'cancelada') NOT NULL,
  confirmacion ENUM('Pendiente', 'Confirmada', 'Sin respuesta') NOT NULL DEFAULT 'Pendiente',
  resuelta_en DATETIME,
  medico_id BIGINT UNSIGNED NULL,
  CONSTRAINT fk_citas_paciente FOREIGN KEY (paciente_id) REFERENCES pacientes (id),
  CONSTRAINT fk_citas_medico FOREIGN KEY (medico_id) REFERENCES usuarios (id),
  -- Agenda del día: WHERE estado = 'programada' AND programada_en BETWEEN ...
  INDEX agenda (estado, programada_en),
  -- Historial del paciente: WHERE paciente_id = ? AND resuelta_en < ?
  INDEX historial (paciente_id, resuelta_en),
  CHECK (reservada_en <= programada_en),
  CHECK ((estado = 'programada' AND resuelta_en IS NULL) OR
         (estado <> 'programada' AND resuelta_en IS NOT NULL AND resuelta_en >= reservada_en))
);
