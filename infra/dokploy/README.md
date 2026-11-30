# Dokploy: gestión de los servicios del equipo

[Dokploy](https://docs.dokploy.com) es un panel web para desplegar contenedores (Docker Compose) desde un repositorio de Git. En MediControl se instala en un nodo del equipo y desde ahí se despliegan los servicios de **todos** los nodos, conectándolos como servidores remotos por la VPN.

Revisado contra la documentación oficial el 28 de noviembre de 2026 (instalación, servidores remotos y Docker Compose). Lo que la documentación no dice se marca como **por verificar**.

> **En qué máquina corre cada comando:** la instalación corre en el **nodo Dokploy**; lo demás se hace en el **panel web** de Dokploy.

## 1. Requisitos (documentación oficial)

- Al menos **2 GB de RAM y 30 GB de disco** en el nodo Dokploy. El panel usa unos 250 MB de RAM.
- Linux: Ubuntu 18.04 a 24.04, Debian 10 a 12, Fedora 40 o CentOS 8/9. En una computadora con Windows hace falta una máquina virtual con Ubuntu (como la VM de Pulso).
- Los puertos **80, 443 y 3000** libres en ese nodo (Traefik usa 80 y 443; el panel, 3000). Si alguno está ocupado, la instalación falla.
- Si Docker no está instalado, el script de Dokploy lo instala.

## 2. Instalar

En el nodo Dokploy, ya unido a la VPN (`tailscale ip -4` muestra su 100.64.0.x):

```bash
curl -sSL https://dokploy.com/install.sh | sudo ADVERTISE_ADDR=100.64.0.2 sh   # su IP de la VPN
```

`ADVERTISE_ADDR` está documentado para anunciar Dokploy en una interfaz concreta (por ejemplo, la de la VPN) en lugar de la IP pública.

Después abre `http://100.64.0.2:3000` **desde una máquina de la VPN** y crea la cuenta de administrador.

⚠ **Cuidado con Docker y el firewall:** Dokploy publica 80, 443 y 3000 con Docker, que se salta UFW. El nodo Dokploy no tiene IP pública (está detrás del módem), así que desde Internet no se llega; aun así, el panel queda visible en la red local de esa casa o escuela. Crea la cuenta de administrador en cuanto termine la instalación y usa una contraseña fuerte.

## 3. Conectar los otros nodos como servidores remotos

Según la documentación oficial:

1. En el panel, **Settings → SSH Keys**: crea una llave SSH y copia la pública.
2. En cada nodo remoto, agrega esa llave pública a `~/.ssh/authorized_keys` del usuario que usará Dokploy (normalmente `root`). El nodo debe tener `bash` como shell por defecto.
3. En el panel, **Servers → Create**: nombre del nodo, su **IP de la VPN** (100.64.0.x), usuario y la llave.
4. Abre el menú del servidor y usa **Enter Terminal** para probar la conexión.
5. **Setup Server → Deployments → Setup Server** (una sola vez por nodo).

**Por verificar:** la documentación solo dice "la IP del servidor". Dokploy se conecta por SSH, así que una IP de la VPN debería funcionar igual que una pública mientras el SSH sea alcanzable por la VPN. Compruébalo con *Enter Terminal* antes de desplegar.

## 4. Crear cada servicio

Un servicio **Docker Compose** por nodo, todos desde el repositorio `https://github.com/JhonMaldo/MediControl.git`, rama `main` (cuando las ramas del equipo estén fusionadas):

| Servicio en Dokploy | Servidor | Ruta del compose | Variables (pestaña Environment) |
|---|---|---|---|
| `medicontrol-datos` | Nodo de datos | `infra/nodos/datos/compose.yaml` | `infra/nodos/datos/.env.example` |
| `medicontrol-app` | Nodo Dokploy (local) | `infra/nodos/dokploy/compose.yaml` | `infra/nodos/dokploy/.env.example` |
| `medicontrol-ia` | Nodo de IA | `infra/nodos/ia/compose.yaml` | `infra/nodos/ia/.env.example` |
| `medicontrol-automatizacion` | Nodo de automatización | `infra/nodos/automatizacion/compose.yaml` | `infra/nodos/automatizacion/.env.example` |

Orden de despliegue: **datos** primero (las demás APIs lo necesitan), después **app**, **automatización** e **IA**.

Notas de la documentación que ya están resueltas en los compose:

- **Variables:** Dokploy escribe lo de la pestaña *Environment* en un `.env` junto al compose, pero **no lo inyecta solo** en los contenedores. Por eso cada compose usa `${VARIABLE}` en `environment:`, y si falta una obligatoria, el despliegue se detiene con un mensaje ("Falta DB_HOST…").
- **Archivos del repositorio:** Dokploy vuelve a clonar el repositorio en cada despliegue y no recomienda montarlos. Por eso las migraciones y el script de respaldo van **dentro de la imagen** del nodo de datos (`infra/nodos/datos/Dockerfile`), no montados.
- **Datos persistentes:** volúmenes con nombre de Docker (`datos-mariadb`, `respaldos`, `ollama`, `n8n-data`), nunca rutas absolutas del nodo.

## 5. Después del primer despliegue

```bash
# En el nodo de datos: cargar los datos históricos ficticios (una sola vez)
python3 db/seed/generar.py > datos.sql
docker exec -i $(docker ps -qf name=mariadb) sh -c 'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" medicontrol' < datos.sql

# En el nodo de IA: descargar los modelos de Ollama (una sola vez)
docker exec $(docker ps -qf name=ollama) ollama pull nomic-embed-text
docker exec $(docker ps -qf name=ollama) ollama pull llama3.2
```

En el nodo de automatización, importa y publica el flujo de n8n desde su editor (`http://100.64.0.5:5678`, solo por la VPN), con **Import from File** y **Publish** como indica la sección de n8n del README principal. Por línea de comandos no funciona: en n8n 2.0, `n8n import:workflow` rechaza el JSON del repositorio porque le falta `versionId`, y aun agregándolo, `publish:workflow` no encuentra la versión (probado el 24 de noviembre de 2026).

Al final, corre `infra/comprobaciones.sh` en el servidor de la nube.
