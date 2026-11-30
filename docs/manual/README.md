# Manual técnico-práctico · MediControl + VitalWatch

Equipo Nodo 0 · Inteligencia Artificial · Datos ficticios.

| Documento | Contenido |
|---|---|
| [arquitectura.md](arquitectura.md) | Arquitectura local de la entrega (un solo `docker compose`, NGINX como puerta de entrada) y, como diseño para producción, el diagrama de las tres zonas (Internet, nube y nodos del equipo) con cada servicio, su IP de la VPN y su puerto; tabla de servicios; recorrido de una petición para dos casos (guardar una medición y ver su pronóstico, y pedir un resumen a Ollama) |
| [evidencias.md](evidencias.md) | Las 26 capturas en orden: máquina, comando o pantalla, qué debe verse (`usuario@hostname`, IP de `tailscale0`) y qué anotar |
| [modulo-pronostico.md](modulo-pronostico.md) | Sección del módulo de pronóstico de signos vitales (Gerald): entrada → IA → salida, datos, modelos, evaluación, coherencia y latencia |
| `diagrama-local.png`, `diagrama-arquitectura.png`, `diagrama-pronostico.png` | Los diagramas ya renderizados (local, producción y pronóstico), para pegarlos en un documento de Word o PDF |

Documentos relacionados:

- Despliegue paso a paso: `infra/README.md`, `infra/nube/README.md` y `infra/dokploy/README.md`.
- Base de datos única: `db/README.md` (tabla de equivalencias de pacientes, índices con `EXPLAIN`, usuarios y permisos).
- Lo que le falta a cada integrante: `docs/pendientes-por-integrante.md`.
- Guía de referencia (Pulso): `docs/referencia/arquitectura-pulso.md`.

Los diagramas están en Mermaid: GitHub los dibuja solo al abrir el archivo. Se comprobaron con la librería oficial de Mermaid (11.4.1) antes de guardarlos.

Cada integrante agrega aquí la sección de su módulo (por ejemplo `modulo-inasistencia.md`) desde su propia cuenta.
