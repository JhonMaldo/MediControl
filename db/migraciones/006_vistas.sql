-- 006. Vistas analíticas.

-- Promedio diario de cada signo por paciente, sin las lecturas atípicas ni los
-- valores físicamente imposibles (mismos rangos que pronostico/config.py).
-- Es la misma serie diaria que arma el pronóstico, consultable con SQL.
CREATE VIEW v_signos_diarios AS
SELECT
  s.paciente_id,
  DATE(s.medido_en) AS fecha,
  COUNT(*) AS mediciones,
  ROUND(AVG(CASE WHEN s.frecuencia_cardiaca BETWEEN 30 AND 220 THEN s.frecuencia_cardiaca END), 1) AS frecuencia_cardiaca,
  ROUND(AVG(CASE WHEN s.presion_sistolica BETWEEN 60 AND 260 THEN s.presion_sistolica END), 1) AS presion_sistolica,
  ROUND(AVG(CASE WHEN s.presion_diastolica BETWEEN 30 AND 160 THEN s.presion_diastolica END), 1) AS presion_diastolica,
  ROUND(AVG(CASE WHEN s.temperatura BETWEEN 33 AND 43 THEN s.temperatura END), 2) AS temperatura,
  ROUND(AVG(CASE WHEN s.saturacion_oxigeno BETWEEN 70 AND 100 THEN s.saturacion_oxigeno END), 1) AS saturacion_oxigeno
FROM signos_vitales s
WHERE s.es_atipica = FALSE
GROUP BY s.paciente_id, DATE(s.medido_en);

-- Asistencia por paciente: citas resueltas, asistencias, inasistencias,
-- cancelaciones y tasa de inasistencia (sobre las citas que se atendieron o no).
CREATE VIEW v_asistencia_paciente AS
SELECT
  p.id AS paciente_id,
  p.clave,
  p.nombre,
  COUNT(c.id) AS citas_resueltas,
  SUM(c.estado = 'asistio') AS asistencias,
  SUM(c.estado = 'inasistencia') AS inasistencias,
  SUM(c.estado = 'cancelada') AS cancelaciones,
  ROUND(SUM(c.estado = 'inasistencia') / NULLIF(SUM(c.estado IN ('asistio', 'inasistencia')), 0), 3) AS tasa_inasistencia
FROM pacientes p
LEFT JOIN citas c ON c.paciente_id = p.id AND c.estado <> 'programada'
GROUP BY p.id, p.clave, p.nombre;

-- Pacientes con su médico (lo que el RAG y el resumen necesitan para filtrar permisos).
CREATE VIEW v_pacientes_medico AS
SELECT p.id, p.clave, p.nombre, u.clave AS medico_clave, u.nombre AS medico
FROM pacientes p
JOIN usuarios u ON u.id = p.medico_id;
