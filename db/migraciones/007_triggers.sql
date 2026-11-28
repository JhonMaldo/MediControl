-- 007. Triggers que mantienen la columna de compatibilidad `paciente` (nombre)
-- en citas y signos_vitales. Las APIs de inasistencia y pronóstico la leen; así
-- nunca queda distinta del nombre en pacientes, aunque quien inserte no la mande.

DELIMITER //

CREATE TRIGGER citas_nombre_paciente BEFORE INSERT ON citas FOR EACH ROW
BEGIN
  SET NEW.paciente = (SELECT nombre FROM pacientes WHERE id = NEW.paciente_id);
  IF NEW.paciente IS NULL THEN
    SIGNAL SQLSTATE '23000' SET MESSAGE_TEXT = 'El paciente no existe';
  END IF;
END//

CREATE TRIGGER signos_nombre_paciente BEFORE INSERT ON signos_vitales FOR EACH ROW
BEGIN
  SET NEW.paciente = (SELECT nombre FROM pacientes WHERE id = NEW.paciente_id);
  IF NEW.paciente IS NULL THEN
    SIGNAL SQLSTATE '23000' SET MESSAGE_TEXT = 'El paciente no existe';
  END IF;
END//

CREATE TRIGGER pacientes_renombrar AFTER UPDATE ON pacientes FOR EACH ROW
BEGIN
  IF NEW.nombre <> OLD.nombre THEN
    UPDATE citas SET paciente = NEW.nombre WHERE paciente_id = NEW.id;
    UPDATE signos_vitales SET paciente = NEW.nombre WHERE paciente_id = NEW.id;
  END IF;
END//

DELIMITER ;
