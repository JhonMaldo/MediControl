-- 005. Alertas que genera la automatización de n8n (Jonathan) y las que pueda
-- generar otro módulo (por ejemplo, un pronóstico fuera del rango de referencia).

CREATE TABLE alertas (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  paciente_id BIGINT UNSIGNED NOT NULL,
  signo_vital_id BIGINT UNSIGNED NULL,
  tipo ENUM('lectura_atipica', 'pronostico', 'inasistencia') NOT NULL,
  mensaje VARCHAR(500) NOT NULL,
  canal ENUM('telegram', 'correo', 'ninguno') NOT NULL DEFAULT 'ninguno',
  creada_en DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  enviada_en DATETIME NULL,              -- NULL mientras no se haya enviado
  atendida BOOLEAN NOT NULL DEFAULT FALSE,
  CONSTRAINT fk_alertas_paciente FOREIGN KEY (paciente_id) REFERENCES pacientes (id),
  CONSTRAINT fk_alertas_signo FOREIGN KEY (signo_vital_id) REFERENCES signos_vitales (id),
  -- Alertas de un paciente, de la más reciente a la más antigua
  INDEX paciente_creada (paciente_id, creada_en),
  -- n8n busca las pendientes de enviar: WHERE enviada_en IS NULL ORDER BY creada_en
  INDEX pendientes (enviada_en, creada_en)
);
