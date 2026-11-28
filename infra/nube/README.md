# Servidor en la nube

La **única máquina con IP pública** del proyecto. Solo lleva NGINX + Certbot (la puerta HTTPS), Headscale (coordina la VPN), UFW y fail2ban. Basta con 1 GB de RAM (Azure for Students, Oracle Always Free o Google e2-micro). Todo lo pesado corre en los nodos del equipo.

Basado en `docs/referencia/arquitectura-pulso.md`, con los cambios marcados con ⚠.

> **En qué máquina corre cada comando:** todo lo de esta página corre **en el servidor** (por SSH, como root), salvo donde dice *(tu computadora)* o *(cada nodo)*.

## 1. Paquetes y seguridad desde el primer día

```bash
apt update && apt upgrade -y
apt install -y nginx certbot python3-certbot-nginx ufw fail2ban curl
df -h /    # mantener al menos 20 % libre: con el disco lleno, Headscale corrompió su llave en Pulso
```

*(tu computadora)* Crea una llave SSH **nueva**, solo para este servidor, y nunca la compartas ni la subas a Git:

```bash
ssh-keygen -t ed25519 -f ~/.ssh/medicontrol_nube -C "medicontrol-nube"
ssh-copy-id -i ~/.ssh/medicontrol_nube.pub root@IP_PUBLICA
```

En el servidor, en `/etc/ssh/sshd_config`: `PasswordAuthentication no` y `PermitRootLogin prohibit-password`. Luego `systemctl restart ssh` (prueba en otra terminal que sigues entrando **antes** de cerrar la actual) y `systemctl enable --now fail2ban`.

## 2. Firewall (UFW) con seguro de rescate

Encenderlo mal corta el SSH y la VPN. Primero el seguro que lo apaga solo en 10 minutos:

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

En otra terminal comprueba que entras por SSH y que responde `curl http://IP_PUBLICA:8080/health`. Después cancela el seguro **antes de los 10 minutos**:

```bash
systemctl stop ufw-rescate.timer
systemctl list-timers --all | grep ufw   # no debe mostrar nada
```

Si el proveedor tiene firewall en su panel (Azure, Oracle), abre ahí los mismos puertos: 22, 80, 443 y 8080 TCP y 41641 UDP.

## 3. Headscale (VPN)

⚠ La guía de Pulso usó la 0.29.4. La versión estable vigente al 28 de noviembre de 2026 es la **0.29.8** (revisado en las *releases* oficiales de GitHub). El nombre del paquete sigue el patrón oficial `headscale_<VERSIÓN>_linux_<ARQ>.deb`; confírmalo en la página de la versión antes de descargar.

```bash
wget https://github.com/juanfont/headscale/releases/download/v0.29.8/headscale_0.29.8_linux_amd64.deb
apt install -y ./headscale_0.29.8_linux_amd64.deb
```

En `/etc/headscale/config.yaml` cambian dos líneas:

```yaml
server_url: http://IP_PUBLICA:8080
listen_addr: 0.0.0.0:8080
```

```bash
headscale configtest
systemctl enable --now headscale
curl http://127.0.0.1:8080/health          # {"status":"pass"}
headscale users create nodo0               # siempre en minúscula
```

**Registrar cada máquina** (el servidor también se registra a sí mismo, para que NGINX hable por la VPN):

```bash
# (cada nodo y el propio servidor)
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up --login-server=http://IP_PUBLICA:8080
# Muestra un código; en el servidor se aprueba:
headscale auth register --user nodo0 --auth-id CODIGO
```

Para no copiar códigos uno por uno se puede usar una llave de registro (vale 1 hora y un solo uso por defecto): en el servidor `headscale preauthkeys create --user ID_DEL_USUARIO` (el id sale de `headscale users list`) y en el nodo `tailscale up --login-server=http://IP_PUBLICA:8080 --authkey LLAVE`.

Anota la IP de cada máquina (`tailscale ip -4`) en `infra/inventario.env` *(tu computadora)*. Comprueba con `headscale nodes list` (todas *online*) y `tailscale ping 100.64.0.X`.

Cuidados: no regeneres `/var/lib/headscale/noise_private.key` (todas las máquinas pierden la confianza) y respalda `/etc/headscale` y `/var/lib/headscale`. Con `server_url` en HTTP funcionan los clientes Linux; Windows, Mac y celulares suelen pedir HTTPS.

## 4. NGINX

*(tu computadora)* Genera la configuración real con las IP de la VPN del inventario y súbela:

```bash
bash infra/nube/generar_nginx.sh > medicontrol.conf     # se niega si algo sigue "pendiente"
scp -i ~/.ssh/medicontrol_nube medicontrol.conf root@IP_PUBLICA:/etc/nginx/sites-available/medicontrol
scp -i ~/.ssh/medicontrol_nube infra/nube/nginx/limites.conf root@IP_PUBLICA:/etc/nginx/conf.d/medicontrol-limites.conf
```

En el servidor:

```bash
ln -s /etc/nginx/sites-available/medicontrol /etc/nginx/sites-enabled/medicontrol
rm -f /etc/nginx/sites-enabled/default
```

**Certificado.** En duckdns.org crea el subdominio y apúntalo a la IP pública (el token de DuckDNS no se comparte ni se sube a Git). La primera vez el certificado aún no existe y `nginx -t` fallaría: deja activo solo el bloque del puerto 80 (comenta temporalmente el `server` del 443), recarga y pide el certificado:

```bash
nginx -t && systemctl reload nginx
certbot --nginx -d TU_SUBDOMINIO.duckdns.org
certbot renew --dry-run          # la renovación automática funciona
```

Después vuelve a poner el archivo completo:

```bash
nginx -t && systemctl reload nginx   # nunca recargues sin "test is successful"
```

Qué hace cada `location` está comentado en `nginx/medicontrol.conf`. Se probó con `nginx -t` (NGINX 1.27) y con un nodo simulado: cada ruta llega a su puerto, `/ollama` y las rutas desconocidas dan 404, el 80 redirige con 301, la ruta de IA deja pasar 3 peticiones seguidas y a la cuarta responde 429 y las rutas clínicas no aparecen en `access.log`.

## 5. Comprobar

```bash
bash comprobaciones.sh    # copia infra/comprobaciones.sh e infra/inventario.env al servidor
```
