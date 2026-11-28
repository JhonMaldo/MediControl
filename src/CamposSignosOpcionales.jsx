import React from 'react';

// Temperatura y saturación de oxígeno, opcionales, para la captura de VitalWatch y
// la valoración de enfermería. Se guardan en MariaDB (signos_vitales) junto con la
// frecuencia y la presión. Los rangos son los "posibles" del pronóstico (config.py).
export default function CamposSignosOpcionales() {
  return <div className="form-grid">
    <label>Temperatura (°C, opcional)<input name="temperature" type="number" min="33" max="43" step="0.1" inputMode="decimal"/></label>
    <label>Saturación de oxígeno (%, opcional)<input name="saturation" type="number" min="70" max="100" step="1" inputMode="numeric"/></label>
  </div>;
}
