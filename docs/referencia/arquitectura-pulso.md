# Guía de arquitectura: NGINX, VPN y modelo de IA local

Nov 28, 2026 · @gvg

## Resumen

Esta arquitectura publica en Internet, con HTTPS, una aplicación y un modelo de IA que corren en una computadora local, sin abrir ningún puerto en esa computadora. Un servidor pequeño en la nube recibe las visitas con NGINX y las manda por una VPN cifrada a la máquina local, donde vive todo lo pesado.

Se usó y probó en el proyecto Pulso (octubre de 2026). Los valores de esta guía son los de ese proyecto; la sección final dice cuáles cambiar.

| Conviene cuando | No conviene cuando |
| --- | --- |
| El modelo de IA necesita más RAM o GPU de la que da un servidor gratuito | La app debe estar disponible 24/7 sin depender de una PC encendida |
| No se puede abrir puertos en el módem de casa o de la escuela | Hay presupuesto para un servidor con suficiente RAM para todo |
| Se quiere que el modelo y los datos nunca estén expuestos a Internet | Basta con una URL temporal para una demo (ahí alcanza Tailscale Funnel o Cloudflare Tunnel) |

**Piezas:** servidor en la nube (NGINX + Headscale + UFW), VPN WireGuard/Tailscale, máquina virtual local (FastAPI + base de datos SQLite) y Ollama en el sistema anfitrión.

## Arquitectura

Tres zonas: Internet, el servidor en la nube y la PC local. La línea punteada es el control de la VPN; las flechas, el camino de cada visita.

&#91;embedded content: arquitectura · servidor en la nube, VPN y PC local\]

| Pieza | Dónde corre | Quién la alcanza | Para qué |
| --- | --- | --- | --- |
| NGINX + Certbot | Servidor, 80 y 443 | Todo Internet | Única puerta pública: HTTPS, límites y reenvío por la VPN |
| Headscale | Servidor, 8080 | Todo Internet (solo registra máquinas aprobadas) | Coordina la VPN |
| UFW | Servidor y VM | — | Cierra todo lo que no se usa |
| Tailscale (cliente) | Servidor y VM | — | Arma el túnel WireGuard cifrado |
| FastAPI + pantallas | VM, 8000 | Solo la VPN | La aplicación |
| SQLite | VM, archivo | Solo la app | Datos |
| Ollama + modelo | PC anfitriona, 11434 | Solo la propia PC | Redacta respuestas y llama a las tools |

## Recorrido de una petición

Una visita cruza 5 saltos; solo el segundo es público. Valores del proyecto Pulso:

| # | De → a | Dirección y puerto | Protocolo | Qué pasa |
| --- | --- | --- | --- | --- |
| 1 | Celular → DuckDNS | `mentalhealth-app.duckdns.org` | DNS | Traduce el nombre a la IP pública del servidor, `79.143.88.200` |
| 2 | Celular → NGINX | `79.143.88.200:443` | HTTPS | NGINX descifra con el certificado de Let’s Encrypt y aplica límites. El 80 redirige al 443 |
| 3 | NGINX → VM | `100.64.0.1:8000` | HTTP dentro de la VPN | Viaja cifrado por el túnel WireGuard que coordina Headscale (interfaz `tailscale0`) |
| 4 | VM: FastAPI | `0.0.0.0:8000` (solo VPN) | — | Valida, calcula, consulta SQLite y responde |
| 5 | VM → Ollama | `10.0.2.2:11434` | HTTP local | Solo para pedir texto a la IA. `10.0.2.2` es la PC anfitriona vista desde una VM en modo NAT |

La respuesta regresa por el mismo camino. NGINX espera hasta 190 s porque la IA puede tardar; el resto de peticiones responde en milisegundos.

**Regla de oro:** la única IP pública es la del servidor. La VM solo acepta tráfico de la VPN y Ollama solo de `localhost`.

## Servidor en la nube

El servidor solo necesita NGINX, Headscale y el firewall, así que basta con 1 GB de RAM. En Pulso fue un VPS con Ubuntu 26.04 y 4.9 GB de disco; un servidor gratuito (Azure for Students, Oracle Always Free o Google e2-micro) alcanza.

**1. Paquetes**

```bash
apt update && apt upgrade -y
apt install -y nginx certbot python3-certbot-nginx ufw fail2ban
df -h /    # mantener al menos 20 % libre: con el disco lleno, Headscale corrompió su llave
```

**2. Seguridad desde el primer día.** El servidor de Pulso tuvo que apagarse porque lo atacaron; la llave SSH de `root` se había compartido en un chat y nunca se cambió.

- Usa una llave SSH nueva (`ssh-keygen -t ed25519`) y nunca la compartas ni la subas a Git.
- En `/etc/ssh/sshd_config`: `PasswordAuthentication no` y `PermitRootLogin prohibit-password`.
- Activa `fail2ban` para bloquear IPs que fallan el inicio de sesión.
- Cuando la VPN funcione, considera permitir SSH solo desde ella.

**3. Firewall (UFW).** Encenderlo mal corta el SSH y la VPN. Arma primero un «seguro» que lo apague solo en 10 minutos:

```bash
systemd-run --unit=ufw-rescate --on-active=10m /usr/sbin/ufw disable   # seguro
ufw allow 22/tcp            # SSH
ufw allow 80/tcp            # HTTP: redirección y renovación de Certbot
ufw allow 443/tcp           # HTTPS
ufw allow 8080/tcp          # Headscale: sin esto se cae la VPN
ufw allow in on tailscale0  # tráfico dentro de la VPN
ufw allow 41641/udp         # Tailscale en directo
ufw default deny incoming
ufw default allow outgoing
ufw --force enable
```

En otra terminal comprueba que entras por SSH, que responde `http://IP:8080/health` y que la VM contesta a `tailscale ping`. Luego cancela el seguro antes de los 10 minutos:

```bash
systemctl stop ufw-rescate.timer
systemctl list-timers --all | grep ufw   # no debe mostrar nada
```

Si tu VPN viaja además por un túnel WireGuard propio (`wg0`), agrega `ufw allow 51820/udp` y `ufw allow in on wg0`. En Pulso hizo falta. Si el proveedor tiene firewall en su panel, abre ahí los mismos puertos.

## VPN con Headscale y Tailscale

Headscale es la versión libre del servidor de Tailscale: corre en tu servidor, reparte llaves e IPs `100.64.0.x` y los clientes Tailscale arman túneles WireGuard entre sí. En Pulso, el servidor quedó como `100.64.0.2` y la VM como `100.64.0.1`.

**1. Instalar Headscale en el servidor** (versión usada: 0.29.4, paquete `.deb` oficial de GitHub)

```bash
wget https://github.com/juanfont/headscale/releases/download/v0.29.4/headscale_0.29.4_linux_amd64.deb
apt install -y ./headscale_0.29.4_linux_amd64.deb
```

En `/etc/headscale/config.yaml` solo cambian dos líneas:

```yaml
server_url: http://IP_PUBLICA:8080
listen_addr: 0.0.0.0:8080
```

```bash
headscale configtest
systemctl enable --now headscale
curl http://127.0.0.1:8080/health          # {"status":"pass"}
headscale users create equipo              # nombres siempre en minúscula
```

**2. Registrar cada máquina** (el servidor también se registra a sí mismo)

```bash
# En el cliente (VM o servidor)
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up --login-server=http://IP_PUBLICA:8080
# Muestra un código; en el servidor se aprueba:
headscale auth register --user equipo --auth-id CODIGO
```

El comando de aprobación cambia entre versiones de Headscale; si no existe, revisa `headscale --help` (en versiones anteriores era `headscale nodes register --user USUARIO --key nodekey:...`).

**3. Comprobar**

```bash
headscale nodes list          # en el servidor: todas las máquinas "online"
tailscale ip -4               # en cada máquina: su IP 100.64.0.x
tailscale ping 100.64.0.1     # pong por la VPN
```

**Cuidados**

- No regeneres `/var/lib/headscale/noise_private.key`: todas las máquinas pierden la confianza en el servidor.
- Respalda `/etc/headscale` y `/var/lib/headscale` (base de datos y llave).
- Con `server_url` en HTTP funcionan los clientes Linux; Windows, Mac y celulares suelen exigir HTTPS.

## NGINX: proxy inverso con HTTPS

NGINX es la única puerta pública: recibe HTTPS, limita peticiones y reenvía todo por la VPN a la máquina local. Este es el archivo completo que usó Pulso (`/etc/nginx/sites-available/pulso`), con comentarios.

```nginx
# Zonas de límite de peticiones (este archivo se incluye dentro de http {}).
# Una IP puede hacer 6 peticiones por minuto a lo caro (IA) y 60 al resto.
limit_req_zone $binary_remote_addr zone=pulso_ia:10m rate=6r/m;
limit_req_zone $binary_remote_addr zone=pulso_api:10m rate=60r/m;

# A dónde se reenvía: la app en la VM, por su IP de la VPN.
upstream pulso_app {
    server 100.64.0.1:8000;
}

# Puerto 80: solo sirve para la validación de Certbot y para mandar a HTTPS.
server {
    listen 80;
    listen [::]:80;
    server_name mentalhealth-app.duckdns.org;
    location /.well-known/acme-challenge/ { root /var/www/html; }
    location / { return 301 https://$host$request_uri; }
}

server {
    listen 443 ssl;
    listen [::]:443 ssl;
    http2 on;
    server_name mentalhealth-app.duckdns.org;

    # Certificado de Let's Encrypt (lo crea y renueva Certbot).
    ssl_certificate     /etc/letsencrypt/live/mentalhealth-app.duckdns.org/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/mentalhealth-app.duckdns.org/privkey.pem;
    include /etc/letsencrypt/options-ssl-nginx.conf;
    ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;

    add_header X-Content-Type-Options nosniff always;
    add_header Referrer-Policy no-referrer always;
    client_max_body_size 16k;       # las peticiones de la app son pequeñas
    limit_req_status 429;           # respuesta cuando alguien pasa el límite

    # Encabezados para que la app sepa el dominio y la IP real del visitante.
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_connect_timeout 10s;      # si la VM no contesta en 10 s: 504
    proxy_read_timeout 190s;        # la IA puede tardar; un poco más que su límite (180 s)

    location = /api/explicar {      # la ruta que llama al modelo de IA
        limit_req zone=pulso_ia burst=3 nodelay;
        proxy_pass http://pulso_app;
    }

    location = /api/apoyo {         # ruta con texto sensible: no se registra
        access_log off;
        limit_req zone=pulso_ia burst=5 nodelay;
        proxy_pass http://pulso_app;
    }

    location /api/ {
        limit_req zone=pulso_api burst=20 nodelay;
        proxy_pass http://pulso_app;
    }

    location / {                    # las pantallas (HTML, JS, CSS)
        proxy_pass http://pulso_app;
    }
}
```

**Directivas que más importan**

| Directiva | Para qué | Qué pasa si falta o está mal |
| --- | --- | --- |
| `upstream` + `proxy_pass` | Manda la visita a la IP de la VPN de la máquina local | 502 si esa máquina está apagada o la VPN caída |
| `proxy_read_timeout 190s` | Espera respuestas lentas de la IA | 504 si la IA tarda más de 60 s (el valor por defecto) |
| `proxy_connect_timeout 10s` | No esperar de más a una máquina que no contesta | Sin él, el usuario espera 60 s antes del error |
| `limit_req` | Evita abusos y que bots saturen la IA | Cualquiera puede mandar miles de peticiones al modelo |
| `proxy_set_header X-Forwarded-*` | La app ve la IP y el esquema reales | La app cree que todas las visitas vienen del servidor |
| `access_log off` | No guardar visitas a rutas sensibles | El registro guarda la IP de quien usó esa ruta |

**Activar el sitio**

```bash
ln -s /etc/nginx/sites-available/pulso /etc/nginx/sites-enabled/pulso
rm /etc/nginx/sites-enabled/default        # quitar el sitio de ejemplo
nginx -t && systemctl reload nginx         # nunca recargues sin que nginx -t diga "successful"
```

**Dominio gratis y certificado**

1. En duckdns.org crea un subdominio y apúntalo a la IP pública del servidor. Guarda el token: no lo compartas ni lo subas a Git.
2. Con el sitio en el puerto 80 activo: `certbot --nginx -d TU_SUBDOMINIO.duckdns.org`.
3. Comprueba la renovación automática: `certbot renew --dry-run`.

La primera vez puedes dejar solo el bloque del puerto 80 con el `location /` hacia la app; Certbot agrega la parte de HTTPS. Después reemplaza el archivo por el completo de arriba.

## Máquina local: VM, red y servicio

La app corre en una VM de VirtualBox (Ubuntu 26.04) dentro de la PC del equipo. La VM es la que se une a la VPN; la PC anfitriona no necesita IP pública ni puertos abiertos.

**1. Configuración de la VM en VirtualBox**

| Ajuste | Valor en Pulso | Por qué |
| --- | --- | --- |
| Núcleos | 1 | Con 2 o 5 núcleos, VirtualBox sobre Hyper-V se trababa (`soft lockup`, kernel panic) |
| RAM | 1.5 GB | La app usa unos 400 MB; el modelo de IA corre fuera de la VM |
| Red (adaptador 1) | **NAT** | Da la dirección `10.0.2.2` para llegar a la PC anfitriona; en modo puente desaparece |
| Reenvío de puertos | `127.0.0.1:2222 → 22` | SSH desde la PC anfitriona a la VM, sin exponerla a la red |
| Apagado | Apagado normal, nunca «guardar estado» | Al reanudarse tras días guardada, la VM se colgó |

Comandos equivalentes desde Windows (con la VM apagada):

```powershell
$VB = "C:\Program Files\Oracle\VirtualBox\VBoxManage.exe"
& $VB modifyvm ubuntu --cpus 1 --memory 1536 --nic1 nat
& $VB modifyvm ubuntu --natpf1 "ssh,tcp,127.0.0.1,2222,,22"
```

**2. La app como servicio** (`/etc/systemd/system/pulso.service`): arranca sola con la VM y se reinicia si falla.

```ini
[Unit]
Description=Pulso: API FastAPI y pantallas
After=network-online.target tailscaled.service
Wants=network-online.target

[Service]
User=alonso
WorkingDirectory=/home/alonso/Pulso/backend
EnvironmentFile=-/home/alonso/Pulso/backend/.env
# 0.0.0.0 para que NGINX llegue por la VPN; el firewall limita el 8000 a la VPN.
ExecStart=/home/alonso/Pulso/backend/.venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips=100.64.0.2
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now pulso
curl http://localhost:8000/api/salud
```

`--forwarded-allow-ips` hace que la app confíe en los encabezados `X-Forwarded-*` solo cuando vienen de NGINX (`100.64.0.2`).

**3. Firewall de la VM**

```bash
sudo ufw allow 22/tcp                                    # SSH (por el reenvío 2222)
sudo ufw allow in on tailscale0 to any port 8000 proto tcp
sudo ufw deny 8000/tcp                                   # el 8000 solo desde la VPN
sudo ufw deny 11434/tcp
sudo ufw default deny incoming
sudo ufw --force enable
```

**Cuidado con Docker:** publicar un puerto con `docker run -p 11434:11434` lo abre en todas las interfaces y se salta UFW. Si usas Docker, publícalo como `-p 127.0.0.1:11434:11434`.

## Modelo de IA: Ollama y tool calling

Ollama corre en el Windows de la PC anfitriona, no dentro de la VM, y solo escucha en `127.0.0.1:11434`. La VM lo alcanza en `10.0.2.2:11434`, porque VirtualBox en modo NAT traduce esa dirección a la PC anfitriona. Así el modelo nunca queda expuesto, ni a Internet ni a la VPN.

Se movió fuera de la VM por rendimiento: dentro de ella, una explicación tardaba más de 7 minutos; en el anfitrión, de 17 a 67 s.

**1. Instalar y preparar el modelo (Windows)**

```powershell
# Instalar Ollama desde ollama.com (escucha en 127.0.0.1 por defecto: no cambies OLLAMA_HOST)
ollama pull granite4.2:3b
[Environment]::SetEnvironmentVariable('OLLAMA_CONTEXT_LENGTH', '2048', 'User')   # menos RAM
netstat -ano | findstr :11434      # debe decir 127.0.0.1:11434, no 0.0.0.0
```

**2. Elegir un modelo que de verdad use tools.** Revisa que declare la capacidad `tools` y pruébalo antes de programar:

```bash
curl -s http://localhost:11434/api/show -d '{"model":"granite4.2:3b"}' | grep -o '"capabilities":[^]]*]'
```

| Modelo | Tamaño | Resultado en Pulso |
| --- | --- | --- |
| `granite4.2:3b` | 2.2 GB | Llamó a la tool en 6 de 6 casos reales |
| `qwen2.5:1.5b` | 1.0 GB | Declara `tools`, pero en 7 intentos nunca la llamó e inventó porcentajes |

**3. Variables de entorno de la app** (`backend/.env` en la VM; nunca se sube a Git)

```bash
OLLAMA_URL=http://10.0.2.2:11434    # el anfitrión visto desde la VM en NAT
OLLAMA_MODELO=granite4.2:3b
OLLAMA_TIMEOUT=180                  # segundos máximos por explicación
OLLAMA_KEEP_ALIVE=30m               # el modelo sigue cargado entre peticiones
```

**4. Cómo funciona el tool calling.** El modelo no recibe los números en el prompt: los pide llamando a una función que ejecuta el backend.

1. El backend manda a `/api/chat` el mensaje del sistema, la pregunta y la lista de tools, sin datos.
2. El modelo responde con un `tool_calls`, por ejemplo `calcular_afinidad({"vacante_id": "V04"})`.
3. El backend ejecuta su propia función con los datos reales y le devuelve el resultado como mensaje `role: tool`.
4. El modelo redacta la respuesta final con esos datos.
5. El backend revisa que cada porcentaje del texto sea un número que entregó la tool. Si no, o si Ollama falla o tarda, muestra una plantilla con los mismos datos.

```python
import httpx, json

TOOLS = [{"type": "function", "function": {
    "name": "calcular_afinidad",
    "description": "Calcula la afinidad entre la persona y una vacante",
    "parameters": {"type": "object", "required": ["vacante_id"],
                   "properties": {"vacante_id": {"type": "string"}}}}}]

def ejecutar_tool(nombre, args, contexto):
    # Aquí van TUS funciones; los datos salen de tu base, nunca del modelo.
    if nombre == "calcular_afinidad":
        return mi_motor(contexto["perfil"], args["vacante_id"])
    return {"error": "tool desconocida"}

def preguntar(pregunta, contexto, url, modelo):
    mensajes = [{"role": "system", "content": "Usa SIEMPRE la herramienta antes de responder. No inventes números."},
                {"role": "user", "content": pregunta}]
    for _ in range(4):                                  # máximo 3 tools + respuesta
        r = httpx.post(f"{url}/api/chat", timeout=180, json={
            "model": modelo, "messages": mensajes, "tools": TOOLS,
            "stream": False, "think": False, "options": {"temperature": 0.3}})
        msg = r.json()["message"]
        if not msg.get("tool_calls"):
            return msg["content"]                        # valida los números antes de mostrarlo
        mensajes.append(msg)
        for llamada in msg["tool_calls"]:
            f = llamada["function"]
            resultado = ejecutar_tool(f["name"], f["arguments"], contexto)
            mensajes.append({"role": "tool", "tool_name": f["name"],
                             "content": json.dumps(resultado, ensure_ascii=False)})
```

**Reglas que evitaron errores en Pulso**

- Los datos sensibles (como el perfil de la persona) los pone el backend; el modelo solo elige qué tool llamar y con qué id.
- Límite de 3 llamadas a tools por pregunta y solo con ids válidos.
- Si el modelo describe su plan en vez de llamar a la tool, se le recuerda una sola vez: «Llama ahora a la herramienta».
- Siempre hay una respuesta de respaldo: la app nunca se rompe porque la IA falle.
- `"think": false` evita que modelos con razonamiento agreguen un bloque `<think>` lento.

## Comprobaciones

Corre estos comandos en orden: si uno falla, el problema está en esa pieza o antes. Sirven también como evidencia para un reporte.

| # | Dónde | Comando | Resultado esperado |
| --- | --- | --- | --- |
| 1 | Cualquier PC | `curl http://IP_PUBLICA:8080/health` | `{"status":"pass"}` (Headscale vivo) |
| 2 | Servidor | `headscale nodes list` | La VM aparece *online* |
| 3 | VM | `tailscale status` y `ping -c 3 100.64.0.2` | El servidor sin *offline*; 0 % de pérdida |
| 4 | VM | `curl http://10.0.2.2:11434/api/version` | Versión de Ollama (la VM ve al modelo) |
| 5 | VM | `systemctl status pulso` y `curl localhost:8000/api/salud` | `active (running)` y `{"ok":true}` |
| 6 | Servidor | `curl http://100.64.0.1:8000/api/salud` | `{"ok":true}` (el servidor ve a la app por la VPN) |
| 7 | Servidor | `nginx -t` | `syntax is ok` y `test is successful` |
| 8 | Cualquier PC | `curl https://DOMINIO/api/salud` | `{"ok":true}` desde Internet |
| 9 | Cualquier PC | `curl -I http://DOMINIO/` | `301` hacia `https://` |
| 10 | Cualquier PC | `curl -m 5 http://IP_PUBLICA:8000/` y `:11434/` | Sin respuesta: la app y el modelo no son públicos |
| 11 | Servidor | `curl -m 5 http://100.64.0.1:11434/api/tags` | Sin respuesta: el modelo tampoco se ve por la VPN |
| 12 | Servidor | `ufw status verbose` y `systemctl list-timers --all \| grep ufw` | Firewall activo y sin temporizador de rescate pendiente |
| 13 | Celular con datos móviles | Abrir el dominio y usar la función de IA | La página carga y la IA responde |

Para entrar por SSH al servidor cuando el puerto 22 público está bloqueado en tu red, salta por la VM y la VPN (la llave del servidor no sale de tu PC):

```powershell
ssh -o "ProxyCommand=ssh -i $env:USERPROFILE\.ssh\llave_vm -p 2222 -W %h:%p usuario@127.0.0.1" -i $env:USERPROFILE\.ssh\llave_servidor root@100.64.0.2
```

## Problemas reales y cómo se resolvieron

Todos ocurrieron en Pulso entre octubre y noviembre de 2026. Ordenados por la pieza donde aparecen.

| Pieza | Síntoma | Causa | Solución |
| --- | --- | --- | --- |
| Servidor | El profesor tuvo que apagarlo porque lo estaban atacando | Llave SSH de `root` compartida en un chat y nunca cambiada; SSH abierto a Internet | Llave nueva desde el día 1, sin contraseñas, `fail2ban`, SSH solo desde la VPN |
| Servidor | Headscale en bucle: `key hex string doesn't have expected type prefix` | El disco se llenó y la llave Noise quedó vacía | Liberar espacio y regenerar la llave solo si aún no hay máquinas registradas |
| Servidor | UFW apareció apagado después de activarlo | El temporizador de rescate no se canceló | `systemctl stop ufw-rescate.timer` después de probar |
| Servidor | Al encender UFW, la VPN podía cortarse | El tráfico de la VPN entraba por `wg0` y `41641/udp` | Permitir `tailscale0`, `wg0`, `51820/udp` y `41641/udp` |
| VPN | `user not found` al aprobar una máquina | Headscale distingue mayúsculas (`Fabrizio` vs `fabrizio`) | Crear usuarios siempre en minúscula |
| VPN | `changing settings via 'tailscale up' requires mentioning all non-default flags` | Tailscale recordaba opciones anteriores | Repetir con la opción que sugiere el mensaje (`--accept-routes`) o `--reset` |
| VPN | La VM aparecía *logged out* | No alcanzaba el puerto 8080 del servidor (apagado) | Se reconecta sola cuando el servidor vuelve |
| NGINX | `502 Bad Gateway` | La máquina destino estaba apagada | Encender la máquina o apuntar `upstream` a una que esté en línea |
| NGINX | `504 Gateway Time-out` | La IA tardaba más que el límite, o la VM estaba trabada | `proxy_read_timeout 190s` y mover la IA fuera de la VM |
| VM | Kernel panic y `soft lockup` con 2 o 5 núcleos | VirtualBox corriendo sobre Hyper-V con poca RAM en el anfitrión | VM con 1 núcleo y 1.5 GB |
| VM | Se colgó al reanudarse tras dos semanas | Estado guardado antiguo | Apagar siempre de forma normal |
| VM | El SSH a `127.0.0.1:2222` daba *connection refused* | Alguien cambió la red a modo puente; se perdió el reenvío y `10.0.2.2` | Volver a NAT y recrear el reenvío de puertos |
| IA | Explicaciones de más de 7 minutos | El modelo dentro de la VM pasaba a swap | Ollama en el anfitrión, contexto de 2048 tokens |
| IA | La VM se colgó justo al arrancar | Se cargó el modelo (2.3 GB) mientras la VM aún iniciaba | Esperar 60 s después de encender la VM antes de usar la IA |
| IA | Respuestas correctas descartadas | La validación solo aceptaba un porcentaje | Aceptar todos los números que entrega la tool |
| PC anfitriona | El servidor no responde desde la PC (sospecha, no confirmada) | Cloudflare WARP desvía todo el tráfico y algunos proveedores lo bloquean; esa vez el servidor en realidad estaba apagado | Si el servidor está encendido y no responde, probar con WARP desconectado |
| Docker | Ollama abierto en `0.0.0.0:11434` pese a UFW | Docker publica puertos saltándose UFW | Publicar en `127.0.0.1` o no usar Docker para el modelo |

## Adaptar a otro proyecto

La arquitectura no depende de la app: cambia los valores de esta tabla y lo demás se reutiliza tal cual.

| Qué | Valor en Pulso | Dónde se cambia |
| --- | --- | --- |
| IP pública del servidor | `79.143.88.200` | DuckDNS, `server_url` de Headscale, `tailscale up` |
| Dominio | `mentalhealth-app.duckdns.org` | `server_name` y rutas del certificado en NGINX, Certbot |
| IP de la VPN del servidor | `100.64.0.2` | `--forwarded-allow-ips` del servicio |
| IP de la VPN de la máquina de la app | `100.64.0.1` | `upstream` de NGINX |
| Puerto de la app | `8000` | `upstream`, servicio systemd, UFW de la VM |
| Rutas caras o sensibles | `/api/explicar`, `/api/apoyo` | Bloques `location` con `limit_req` y `access_log off` |
| Tiempo máximo de la IA | 180 s (NGINX 190 s) | `.env` y `proxy_read_timeout` |
| Modelo | `granite4.2:3b` | `OLLAMA_MODELO` en `.env` |
| Usuario y carpeta en la VM | `alonso`, `/home/alonso/Pulso` | Servicio systemd |
| Tools del modelo | `calcular_afinidad`, `obtener_vacante` | Tu código del backend |

**Lista de verificación**

- [ ] Servidor con llave SSH nueva, sin contraseñas y con `fail2ban`
- [ ] UFW del servidor con 22, 80, 443, 8080 y la VPN, temporizador de rescate cancelado
- [ ] Headscale responde `pass` y todas las máquinas aparecen *online*
- [ ] VM en NAT, 1 núcleo, reenvío de SSH en `127.0.0.1:2222`
- [ ] App como servicio systemd, firewall de la VM con el puerto solo para la VPN
- [ ] Ollama en `127.0.0.1`, modelo probado con una llamada a tool
- [ ] `.env` con la URL `10.0.2.2`, el modelo y los tiempos; `.env` y llaves fuera de Git
- [ ] NGINX con `nginx -t` correcto, HTTPS y redirección del 80
- [ ] Las 13 comprobaciones de la tabla anterior pasan
- [ ] Prueba desde un celular con datos móviles

**Si no tienes servidor:** Tailscale Funnel o Cloudflare Tunnel publican la app de la VM con HTTPS sin servidor propio; reemplazan al servidor, NGINX, DuckDNS y Certbot, pero ya no hay NGINX en la nube.
