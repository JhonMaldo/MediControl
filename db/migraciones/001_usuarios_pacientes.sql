-- 001. Perfiles, usuarios y pacientes.
-- Base única de MediControl + VitalWatch (equipo Nodo 0). Datos ficticios.
--
-- pacientes.id (BIGINT) es la llave que ya usan inasistencia y pronóstico (1-6).
-- pacientes.clave (p01, p02, ...) es la llave de texto que usan el RAG y el
-- resumen; así pueden leer de MariaDB sin cambiar su lógica.
-- La tabla de equivalencias completa está en db/README.md.

CREATE TABLE perfiles (
  id TINYINT UNSIGNED PRIMARY KEY,
  clave VARCHAR(20) NOT NULL UNIQUE,      -- paciente, recepcion, medico
  nombre VARCHAR(60) NOT NULL
);

INSERT INTO perfiles (id, clave, nombre) VALUES
  (1, 'paciente', 'Paciente'),
  (2, 'recepcion', 'Recepción / Enfermería'),
  (3, 'medico', 'Médico');

CREATE TABLE usuarios (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  clave VARCHAR(40) NOT NULL UNIQUE,      -- rivera, ortega, ... (medicoId del RAG)
  nombre VARCHAR(120) NOT NULL,
  correo VARCHAR(160) NOT NULL UNIQUE,
  perfil_id TINYINT UNSIGNED NOT NULL,
  activo BOOLEAN NOT NULL DEFAULT TRUE,
  creado_en DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_usuarios_perfil FOREIGN KEY (perfil_id) REFERENCES perfiles (id)
);

CREATE TABLE pacientes (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  clave VARCHAR(10) NOT NULL UNIQUE,
  nombre VARCHAR(120) NOT NULL,
  fecha_nacimiento DATE NULL,
  sexo ENUM('F', 'M') NULL,
  medico_id BIGINT UNSIGNED NOT NULL,     -- médico que puede consultar el expediente
  usuario_id BIGINT UNSIGNED NULL UNIQUE, -- cuenta del paciente, si tiene
  creado_en DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_pacientes_medico FOREIGN KEY (medico_id) REFERENCES usuarios (id),
  CONSTRAINT fk_pacientes_usuario FOREIGN KEY (usuario_id) REFERENCES usuarios (id),
  -- El RAG lista los pacientes de un médico por nombre
  INDEX medico_nombre (medico_id, nombre)
);
