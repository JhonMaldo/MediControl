-- 004. Expediente clínico: valoración y nota SOAP de cada cita, y los antecedentes
-- que usan el RAG (Fabrizio) y el resumen (Daniel). Antes vivían en
-- src/pacientes-demo.js e src/historial-demo.js.
-- Todas las tablas cuelgan de pacientes; la llave foránea crea el índice por paciente_id.

CREATE TABLE valoraciones (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  paciente_id BIGINT UNSIGNED NOT NULL,
  cita_id BIGINT UNSIGNED NULL,
  signo_vital_id BIGINT UNSIGNED NULL,   -- la medición que se guardó en signos_vitales
  peso_kg DECIMAL(5,1) NULL,
  estatura_cm DECIMAL(5,1) NULL,
  sintomas TEXT NOT NULL,
  registrado_por BIGINT UNSIGNED NULL,
  registrado_en DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_valoraciones_paciente FOREIGN KEY (paciente_id) REFERENCES pacientes (id),
  CONSTRAINT fk_valoraciones_cita FOREIGN KEY (cita_id) REFERENCES citas (id),
  CONSTRAINT fk_valoraciones_signo FOREIGN KEY (signo_vital_id) REFERENCES signos_vitales (id),
  CONSTRAINT fk_valoraciones_usuario FOREIGN KEY (registrado_por) REFERENCES usuarios (id)
);

CREATE TABLE notas_soap (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  paciente_id BIGINT UNSIGNED NOT NULL,
  cita_id BIGINT UNSIGNED NULL,
  medico_id BIGINT UNSIGNED NOT NULL,
  subjetivo TEXT NOT NULL,
  objetivo TEXT NOT NULL,
  analisis TEXT NOT NULL,
  plan TEXT NOT NULL,
  creado_en DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_soap_paciente FOREIGN KEY (paciente_id) REFERENCES pacientes (id),
  CONSTRAINT fk_soap_cita FOREIGN KEY (cita_id) REFERENCES citas (id),
  CONSTRAINT fk_soap_medico FOREIGN KEY (medico_id) REFERENCES usuarios (id)
);

CREATE TABLE antecedentes (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  paciente_id BIGINT UNSIGNED NOT NULL,
  descripcion VARCHAR(500) NOT NULL,
  CONSTRAINT fk_antecedentes_paciente FOREIGN KEY (paciente_id) REFERENCES pacientes (id)
);

CREATE TABLE alergias (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  paciente_id BIGINT UNSIGNED NOT NULL,
  descripcion VARCHAR(500) NOT NULL,
  CONSTRAINT fk_alergias_paciente FOREIGN KEY (paciente_id) REFERENCES pacientes (id)
);

CREATE TABLE medicamentos (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  paciente_id BIGINT UNSIGNED NOT NULL,
  descripcion VARCHAR(500) NOT NULL,
  activo BOOLEAN NOT NULL DEFAULT TRUE,
  CONSTRAINT fk_medicamentos_paciente FOREIGN KEY (paciente_id) REFERENCES pacientes (id)
);

CREATE TABLE laboratorios (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  paciente_id BIGINT UNSIGNED NOT NULL,
  fecha DATE NOT NULL,
  estudio VARCHAR(160) NOT NULL,
  resultado VARCHAR(500) NOT NULL,
  CONSTRAINT fk_laboratorios_paciente FOREIGN KEY (paciente_id) REFERENCES pacientes (id),
  -- El resumen los muestra del más reciente al más antiguo
  INDEX paciente_fecha (paciente_id, fecha)
);

CREATE TABLE consultas_previas (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  paciente_id BIGINT UNSIGNED NOT NULL,
  medico_id BIGINT UNSIGNED NULL,
  fecha DATE NOT NULL,
  motivo VARCHAR(200) NOT NULL,
  resumen VARCHAR(1000) NOT NULL,
  CONSTRAINT fk_consultas_paciente FOREIGN KEY (paciente_id) REFERENCES pacientes (id),
  CONSTRAINT fk_consultas_medico FOREIGN KEY (medico_id) REFERENCES usuarios (id),
  INDEX paciente_fecha (paciente_id, fecha)
);
