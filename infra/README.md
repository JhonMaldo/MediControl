# Infraestructura: VPN, NGINX, Dokploy y nodos

Cómo se despliega MediControl + VitalWatch **por la red**, sin nada corriendo solo en `localhost`: un servidor en la nube con la única IP pública, una VPN (Headscale) que une las computadoras del equipo y cada servicio en el nodo que mejor le queda. Base: la arquitectura probada en Pulso (`docs/referencia/arquitectura-pulso.md`), adaptada.

> Estos archivos **no ejecutan nada en servidores remotos**: son las instrucciones y configuraciones listas para usar. Cada sección dice en qué máquina corre cada comando.

| Carpeta o archivo | Qué es | Dónde se usa |
|---|---|---|
| `inventario.env.example` | Datos de la red (IP pública, dominio, IP de la VPN de cada nodo). El real, `inventario.env`, no se sube a Git | Tu computadora |
| `nube/` | NGINX, Certbot, Headscale, UFW y fail2ban | Servidor en la nube |
| `nodos/<nodo>/compose.yaml` | Un compose por nodo, listo para importarse en Dokploy | Cada nodo del equipo |
| `frontend/` | Dockerfile del frontend: `npm run build` servido por NGINX (74 MB) | Nodo Dokploy |
| `dokploy/README.md` | Instalar Dokploy y conectar los nodos por la VPN | Nodo Dokploy y su panel |
| `comprobaciones.sh` | Recorre las comprobaciones e imprime `usuario@hostname` y la IP de `tailscale0` | Servidor en la nube (y cualquier nodo) |

## Distribución propuesta

Todos los datos del inventario están **pendientes**. Esta es la distribución de partida; se ajusta cuando el equipo confirme RAM, GPU y sistema de cada computadora. Las IP son de ejemplo.

| Máquina | IP de la VPN | Servicios | Puertos (solo en su IP de la VPN) | Requisito |
|---|---|---|---|---|
| Servidor en la nube | 100.64.0.1 | NGINX + Certbot, Headscale, UFW, fail2ban | 80, 443 y 8080 públicos | 1 GB de RAM |
| Nodo Dokploy | 100.64.0.2 | Panel de Dokploy, frontend, API de pronóstico (Gerald) | 8080 (frontend), 8092 (pronóstico), 3000 (panel) | 2 GB de RAM y 30 GB de disco (Dokploy), Linux |
| Nodo de datos | 100.64.0.3 | MariaDB única y su respaldo diario | 3306 | ~1 GB de RAM |
| Nodo de IA | 100.64.0.4 | Ollama en contenedor + backends del RAG y del resumen | 8093 (RAG), 8094 (resumen). Ollama **sin puerto** | La computadora con más RAM o con GPU (`llama3.2` usa ~2.3 GB) |
| Nodo de automatización | 100.64.0.5 | n8n y API de inasistencia (TensorFlow) | 5678 (n8n), 8091 (inasistencia) | ~3 GB de RAM |

Sobre la computadora de Gerald (7.3 GB de RAM, Windows): con varios contenedores encendidos quedaban ~700 MB libres y Docker Desktop se reinició solo una vez. Sirve para un nodo ligero (datos, o Dokploy dentro de una VM con Ubuntu), no para el de IA.

## Diferencias con la guía de Pulso

| Pulso | MediControl | Por qué |
|---|---|---|
| SQLite en la VM | MariaDB única en su propio nodo, compartida por la VPN | Varios módulos y nodos leen y escriben los mismos datos |
| Ollama instalado en Windows, en `127.0.0.1` | Ollama en **contenedor**, en la red interna de Docker del nodo de IA y **sin publicar el 11434** | La rúbrica pide contenedores de Ollama; sin puerto publicado nadie fuera de esa red lo alcanza |
| Una sola VM con systemd | Varias máquinas, cada una con su compose | Distribución real de servicios entre el equipo |
| Sin panel | Dokploy gestiona los despliegues | La rúbrica lo pide; los nodos se conectan como servidores remotos por SSH a través de la VPN |
| NGINX → una sola app | NGINX → un `upstream` por servicio, cada uno en la IP de la VPN de su nodo | Cada ruta va al nodo que la atiende |
| Headscale 0.29.4 | Headscale 0.29.8 | Versión estable vigente (revisada el 28 de noviembre de 2026) |

**Regla de la guía que se mantiene:** Docker se salta UFW. Cada puerto se publica en la IP de la VPN del nodo (`100.64.0.X:puerto`) o no se publica, **nunca en `0.0.0.0`**. Los puertos 3306, 8091, 8092, 11434 y 5678 no deben responder desde Internet; `comprobaciones.sh` lo revisa.

## En qué máquina corre cada cosa

| Paso | Máquina | Documento |
|---|---|---|
| 1. Llenar `infra/inventario.env` | Tu computadora | `inventario.env.example` |
| 2. Paquetes, SSH, fail2ban, UFW, Headscale | Servidor en la nube | `nube/README.md` |
| 3. `tailscale up` y registro | Cada nodo y el servidor | `nube/README.md`, sección 3 |
| 4. Instalar Dokploy y conectar los nodos | Nodo Dokploy y su panel | `dokploy/README.md` |
| 5. Desplegar datos, app, automatización e IA | Panel de Dokploy | `dokploy/README.md`, sección 4 |
| 6. Cargar datos históricos y modelos de Ollama | Nodo de datos y nodo de IA | `dokploy/README.md`, sección 5 |
| 7. Generar y subir la configuración de NGINX, pedir el certificado | Tu computadora y el servidor | `nube/README.md`, sección 4 |
| 8. `bash comprobaciones.sh` | Servidor en la nube | Este archivo |

## Lo que ya se probó (sin servidores reales)

- `nginx -t` con NGINX 1.27: *syntax is ok* y *test is successful*.
- Ruteo con un nodo simulado: cada ruta llega a su puerto (`/api/vitalwatch/analyze` se reescribe a `/webhook/vitalwatch-analyze`), `/ollama` y las rutas desconocidas responden 404, el 80 redirige con 301, la ruta de IA deja pasar 3 peticiones seguidas y a la cuarta responde 429 y las rutas clínicas no quedan en `access.log`.
- Los 4 compose pasan `docker compose config`, y todos sus puertos quedan en la IP de la VPN. Sin variables se detienen con un mensaje claro.
- La imagen del nodo de datos crea las 13 tablas, las 3 vistas, los triggers y los 5 usuarios sin montar nada del repositorio.
- La imagen del frontend sirve la app, regresa `index.html` en rutas de la app y guarda en caché los archivos de `/assets`.
- `n8n 2.0.0` responde `{"status":"ok"}` en `/healthz` con las variables del compose.
- `comprobaciones.sh` en Ubuntu: con el inventario pendiente omite todo; con una red simulada detecta servicios bien y mal.

**Falta probar con servidores reales:** Headscale, el registro de los nodos, Certbot, Dokploy con servidores remotos por la VPN y las comprobaciones desde Internet.

## Problemas reales de la guía y cómo se evitan aquí

| Problema en Pulso | Causa | Cómo se evita en MediControl |
|---|---|---|
| `502 Bad Gateway` | La máquina destino estaba apagada | Un `upstream` por servicio: si un nodo se apaga, solo falla su ruta y el resto sigue. `comprobaciones.sh` (paso 3) dice qué nodo no contesta. Las APIs y el frontend tienen `restart: unless-stopped` y healthcheck |
| `504 Gateway Time-out` | La IA tardaba más que el límite, o la VM se trababa | `proxy_read_timeout 190s` solo en `/api/rag/` y `/api/resumen/`; 30 s en lo demás. `proxy_connect_timeout 10s` para no esperar a un nodo apagado. Ollama en el nodo con más RAM, con contexto de 2048 tokens |
| UFW apagado sin querer | El temporizador de rescate no se canceló | `nube/README.md` pide cancelarlo, y `comprobaciones.sh` (paso 9b) falla si sigue pendiente |
| VM trabada (kernel panic, *soft lockup*) | VirtualBox sobre Hyper-V con poca RAM, y estados guardados viejos | Los servicios van en contenedores con healthcheck en lugar de una VM grande. Si Dokploy necesita una VM en Windows: 1 núcleo (con más, VirtualBox sobre Hyper-V se trababa), apagado normal y nunca "guardar estado", y los 2 GB de RAM que pide Dokploy |
| Docker se salta UFW | `-p 11434:11434` abre el puerto en todas las interfaces | Todos los puertos en `${VPN_IP}:puerto`; Ollama sin `ports`; `comprobaciones.sh` revisa que 3306, 8091, 8092, 11434 y 5678 no respondan en la IP pública y que Ollama tampoco responda por la VPN |
| Servidor atacado | Llave SSH compartida y nunca cambiada | Llave nueva solo para este servidor, sin contraseñas, `fail2ban` |
| Headscale con la llave corrupta | Disco lleno | `df -h /` antes de instalar y respaldar `/var/lib/headscale` |
