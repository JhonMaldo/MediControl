#!/bin/bash
# Comprobaciones de la red de MediControl + VitalWatch (adaptadas de la guía de Pulso).
#
# Uso:
#   bash infra/comprobaciones.sh --local         # entrega: todo en una máquina con docker compose
# Diseño distribuido (en Linux, con bash y curl):
#   bash infra/comprobaciones.sh                 # usa infra/inventario.env
#   INVENTARIO=/ruta/inventario.env bash infra/comprobaciones.sh
#
# Dónde correrlo:
#   - En el SERVIDOR DE LA NUBE: hace todas (Headscale, NGINX, UFW, VPN e Internet).
#   - En un NODO del equipo: las de la VPN y las públicas; las del servidor se omiten.
# Cada comprobación imprime OK, FALLA u OMITIDA. Al inicio muestra usuario@hostname y
# la IP de tailscale0, para que la captura sirva como evidencia.
set -u

aqui="$(cd "$(dirname "$0")" && pwd)"

# ---------------------------------------------------------------------------
# Modo local (entrega): todo en una máquina con docker compose
#   bash infra/comprobaciones.sh --local
# Imprime usuario@hostname y el estado de los contenedores (en lugar de la IP de la VPN).
# ---------------------------------------------------------------------------
if [ "${1:-}" = "--local" ]; then
  cd "$aqui/.." || exit 2
  HTTP_PORT="$(grep -E '^HTTP_PORT=' .env 2>/dev/null | cut -d= -f2)"; HTTP_PORT="${HTTP_PORT:-80}"
  base="http://localhost:${HTTP_PORT}"
  ok=0; fallas=0
  bien() { ok=$((ok + 1)); printf '%-4s %-60s \033[32mOK\033[0m %s\n' "$1" "$2" "${3:-}"; }
  mal() { fallas=$((fallas + 1)); printf '%-4s %-60s \033[31mFALLA\033[0m %s\n' "$1" "$2" "${3:-}"; }

  echo "=================================================================="
  echo " MediControl · comprobaciones en local (docker compose)"
  echo " Equipo:  $(whoami)@$(hostname)"
  echo " Fecha:   $(date '+%Y-%m-%d %H:%M:%S %Z')"
  echo " Docker:  $(docker version --format '{{.Server.Version}}' 2>/dev/null || echo 'no responde')"
  echo " App:     ${base}"
  OLLAMA_DESTINO="$(docker compose exec -T nginx printenv OLLAMA_DESTINO 2>/dev/null | tr -d '')"
  echo " Ollama:  ${OLLAMA_DESTINO:-?} (destino de /ollama/ en NGINX)"
  echo "=================================================================="
  echo " Contenedores:"
  docker compose ps --format '   {{.Service}}\t{{.Status}}\t{{.Ports}}' 2>/dev/null | column -t -s $'\t' 2>/dev/null \
    || docker compose ps --format '   {{.Service}}  {{.Status}}  {{.Ports}}'
  echo "------------------------------------------------------------------"

  # L1. Cada servicio arriba (y healthy si tiene healthcheck)
  for s in mariadb respaldo pronostico inasistencia n8n ollama frontend nginx; do
    estado="$(docker compose ps "$s" --format '{{.Status}}' 2>/dev/null)"
    if [[ "$estado" == Up* ]] && [[ "$estado" != *unhealthy* ]] && [[ "$estado" != *starting* ]]; then bien L1 "Servicio $s" "$estado"
    else mal L1 "Servicio $s" "${estado:-no existe}"; fi
  done

  # L2. Solo NGINX y el editor de n8n publican puerto, y solo en 127.0.0.1
  publicados="$(docker compose ps --format '{{.Service}} {{.Ports}}' 2>/dev/null | grep -- '->')"
  ajenos="$(echo "$publicados" | grep -vE '^(nginx|n8n) ' | grep -v '^$')"
  abiertos="$(echo "$publicados" | grep -E '0\.0\.0\.0:|\[::\]:')"
  [ -z "$ajenos" ] && bien L2 "Solo nginx y n8n publican puerto" || mal L2 "Solo nginx y n8n publican puerto" "$ajenos"
  [ -z "$abiertos" ] && bien L2 "Puertos publicados solo en 127.0.0.1" || mal L2 "Puertos publicados solo en 127.0.0.1" "$abiertos"
  [ -z "$(docker compose port mariadb 3306 2>/dev/null | grep -v '^:0$\|invalid')" ] && bien L2 "MariaDB sin puerto fuera de Docker" || mal L2 "MariaDB sin puerto fuera de Docker"
  [ -z "$(docker compose port ollama 11434 2>/dev/null | grep -v '^:0$\|invalid')" ] && bien L2 "Ollama sin puerto fuera de Docker" || mal L2 "Ollama sin puerto fuera de Docker"

  # L3. Configuración de NGINX
  docker compose exec -T nginx nginx -t >/dev/null 2>&1 && bien L3 "nginx -t dentro del contenedor" || mal L3 "nginx -t dentro del contenedor"

  # L4. Cada ruta por NGINX
  codigo="$(curl -s -m 10 -o /dev/null -w '%{http_code}' "$base/")"
  [ "$codigo" = 200 ] && bien L4 "GET / (frontend)" "HTTP $codigo" || mal L4 "GET / (frontend)" "HTTP $codigo"
  r="$(curl -s -m 15 "$base/api/pronostico/salud")"
  [[ "$r" == *'"origen_datos":"mariadb"'* ]] && bien L4 "Pronóstico: origen_datos = mariadb" || mal L4 "Pronóstico: origen_datos = mariadb" "${r:-sin respuesta}"
  codigo="$(curl -s -m 20 -o /dev/null -w '%{http_code}' "$base/api/inasistencia?fecha=2026-11-20")"
  [ "$codigo" = 200 ] && bien L4 "Inasistencia: agenda del 20/11" "HTTP $codigo" || mal L4 "Inasistencia: agenda del 20/11" "HTTP $codigo"
  r="$(curl -s -m 20 -X POST "$base/api/vitalwatch/analyze" -H 'Content-Type: application/json' -d '{"pulse":105,"history":[74,79,72,76]}')"
  [[ "$r" == *'"status":"atypical"'* ]] && bien L4 "n8n: 105 lpm es atípica" || mal L4 "n8n: 105 lpm es atípica" "$(echo "$r" | head -c 90) (¿flujo publicado?)"
  codigo="$(curl -s -m 120 -o /dev/null -w '%{http_code}' -X POST "$base/ollama/api/embed" -H 'Content-Type: application/json' -d '{"model":"nomic-embed-text","input":["prueba"]}')"
  [ "$codigo" = 200 ] && bien L4 "Ollama: POST /ollama/api/embed pasa" "HTTP $codigo" || mal L4 "Ollama: POST /ollama/api/embed pasa" "HTTP $codigo"
  bloqueadas=""
  for ruta in tags pull delete version; do
    c="$(curl -s -m 10 -o /dev/null -w '%{http_code}' -X POST "$base/ollama/api/$ruta")"; [ "$c" = 404 ] || bloqueadas="$bloqueadas $ruta=$c"
  done
  [ -z "$bloqueadas" ] && bien L4 "Ollama: tags, pull, delete y version bloqueadas (404)" || mal L4 "Ollama: rutas que deberían dar 404" "$bloqueadas"
  codigo="$(curl -s -m 10 -o /dev/null -w '%{http_code}' "$base/api/no-existe")"
  [ "$codigo" = 404 ] && bien L4 "Rutas de API desconocidas: 404" || mal L4 "Rutas de API desconocidas: 404" "HTTP $codigo"

  # L5. Modelos descargados en el Ollama que usa NGINX (contenedor o Ollama de Windows)
  if [[ "${OLLAMA_DESTINO:-}" == host.docker.internal* ]]; then
    donde="Ollama de Windows"; modelos="$(curl -s -m 10 http://127.0.0.1:11434/api/tags)"
    ayuda="ollama pull"
  else
    donde="el contenedor"; modelos="$(docker compose exec -T ollama ollama list 2>/dev/null)"
    ayuda="docker compose exec ollama ollama pull"
  fi
  for m in nomic-embed-text llama3.2; do
    echo "$modelos" | grep -q "$m" && bien L5 "Modelo $m en $donde" || mal L5 "Modelo $m en $donde" "$ayuda $m"
  done

  echo "------------------------------------------------------------------"
  echo " Resultado: ${ok} OK · ${fallas} FALLA"
  [ "$fallas" -eq 0 ]
  exit $?
fi
inventario="${INVENTARIO:-$aqui/inventario.env}"
if [ ! -f "$inventario" ]; then
  echo "No existe $inventario (copia infra/inventario.env.example y llénalo)." >&2
  exit 2
fi
# shellcheck disable=SC1090
set -a; . "$inventario"; set +a

ok=0; fallas=0; omitidas=0
verde() { printf '\033[32m%s\033[0m' "$1"; }
rojo() { printf '\033[31m%s\033[0m' "$1"; }
paso() {   # paso "número" "descripción" resultado(0=ok,1=falla,2=omitida) [detalle]
  case "$3" in
    0) ok=$((ok + 1)); printf '%-4s %-62s %s %s\n' "$1" "$2" "$(verde OK)" "${4:-}" ;;
    1) fallas=$((fallas + 1)); printf '%-4s %-62s %s %s\n' "$1" "$2" "$(rojo FALLA)" "${4:-}" ;;
    *) omitidas=$((omitidas + 1)); printf '%-4s %-62s %s %s\n' "$1" "$2" "OMITIDA" "${4:-}" ;;
  esac
}
definido() { [ -n "${1:-}" ] && [ "$1" != "pendiente" ]; }
tiene() { command -v "$1" >/dev/null 2>&1; }
# ¿Responde algo en IP:puerto? (conexión TCP, 5 s máximo)
abierto() { timeout 5 bash -c "exec 3<>/dev/tcp/$1/$2" 2>/dev/null; }

# --- Identidad (evidencia) ---
ip_vpn="$(tailscale ip -4 2>/dev/null | head -1)"
[ -z "$ip_vpn" ] && ip_vpn="$(ip -4 -o addr show tailscale0 2>/dev/null | awk '{print $4}' | cut -d/ -f1)"
echo "=================================================================="
echo " MediControl · comprobaciones de red"
echo " Equipo:      $(whoami)@$(hostname)"
echo " IP tailscale0: ${ip_vpn:-sin VPN}"
echo " Fecha:       $(date '+%Y-%m-%d %H:%M:%S %Z')"
echo "=================================================================="

# 1. Headscale vivo (desde cualquier máquina)
if definido "${NUBE_IP_PUBLICA:-}"; then
  r="$(curl -s -m 5 "http://${NUBE_IP_PUBLICA}:8080/health")"
  [[ "$r" == *pass* ]] && paso 1 "Headscale responde en ${NUBE_IP_PUBLICA}:8080/health" 0 || paso 1 "Headscale responde en ${NUBE_IP_PUBLICA}:8080/health" 1 "$r"
else paso 1 "Headscale responde (/health)" 2 "NUBE_IP_PUBLICA pendiente"; fi

# 2. Nodos registrados y en línea (solo en el servidor)
if tiene headscale; then
  lista="$(headscale nodes list 2>/dev/null)"
  desconectados="$(echo "$lista" | grep -ci offline)"
  [ -n "$lista" ] && [ "$desconectados" -eq 0 ] && paso 2 "headscale nodes list: todos online" 0 \
    || paso 2 "headscale nodes list: todos online" 1 "$desconectados offline"
else paso 2 "headscale nodes list: todos online" 2 "no es el servidor"; fi

# 3. Cada nodo contesta por la VPN
for nodo in NUBE DOKPLOY DATOS IA AUTOMATIZACION; do
  if [ "$nodo" = NUBE ]; then ip="${NUBE_VPN_IP:-}"; else v="NODO_${nodo}_VPN_IP"; ip="${!v:-}"; fi
  if ! definido "$ip"; then paso 3 "Nodo $nodo alcanzable por la VPN" 2 "IP pendiente"; continue; fi
  if tiene tailscale && tailscale ping -c 1 --timeout 5s "$ip" >/dev/null 2>&1; then paso 3 "Nodo $nodo ($ip) contesta tailscale ping" 0
  elif ping -c 1 -W 5 "$ip" >/dev/null 2>&1; then paso 3 "Nodo $nodo ($ip) contesta ping" 0
  else paso 3 "Nodo $nodo ($ip) alcanzable por la VPN" 1; fi
done

# 4. Cada servicio responde por la VPN
if definido "${NODO_DOKPLOY_VPN_IP:-}"; then
  codigo="$(curl -s -m 5 -o /dev/null -w '%{http_code}' "http://${NODO_DOKPLOY_VPN_IP}:8080/")"
  [ "$codigo" = 200 ] && paso 4a "Frontend en ${NODO_DOKPLOY_VPN_IP}:8080" 0 || paso 4a "Frontend en ${NODO_DOKPLOY_VPN_IP}:8080" 1 "HTTP $codigo"
  r="$(curl -s -m 10 "http://${NODO_DOKPLOY_VPN_IP}:8092/api/pronostico/salud")"
  [[ "$r" == *'"origen_datos":"mariadb"'* ]] && paso 4b "Pronóstico: origen_datos = mariadb" 0 \
    || paso 4b "Pronóstico: origen_datos = mariadb" 1 "${r:-sin respuesta}"
else paso 4a "Frontend y pronóstico por la VPN" 2 "IP pendiente"; fi
if definido "${NODO_DATOS_VPN_IP:-}"; then
  abierto "$NODO_DATOS_VPN_IP" 3306 && paso 4c "MariaDB en ${NODO_DATOS_VPN_IP}:3306 (por la VPN)" 0 || paso 4c "MariaDB en ${NODO_DATOS_VPN_IP}:3306 (por la VPN)" 1
else paso 4c "MariaDB por la VPN" 2 "IP pendiente"; fi
if definido "${NODO_AUTOMATIZACION_VPN_IP:-}"; then
  r="$(curl -s -m 5 "http://${NODO_AUTOMATIZACION_VPN_IP}:5678/healthz")"
  [[ "$r" == *ok* ]] && paso 4d "n8n /healthz en ${NODO_AUTOMATIZACION_VPN_IP}:5678" 0 || paso 4d "n8n /healthz" 1 "${r:-sin respuesta}"
  codigo="$(curl -s -m 10 -o /dev/null -w '%{http_code}' "http://${NODO_AUTOMATIZACION_VPN_IP}:8091/api/inasistencia?fecha=2026-11-20")"
  [ "$codigo" = 200 ] && paso 4e "Inasistencia en ${NODO_AUTOMATIZACION_VPN_IP}:8091" 0 || paso 4e "Inasistencia en :8091" 1 "HTTP $codigo"
else paso 4d "n8n e inasistencia por la VPN" 2 "IP pendiente"; fi
if definido "${NODO_IA_VPN_IP:-}"; then
  abierto "$NODO_IA_VPN_IP" 11434 && paso 4f "Ollama NO responde por la VPN (:11434)" 1 "está expuesto" \
    || paso 4f "Ollama NO responde por la VPN (${NODO_IA_VPN_IP}:11434)" 0
else paso 4f "Ollama cerrado en la VPN" 2 "IP pendiente"; fi

# 5. NGINX (solo en el servidor)
if tiene nginx; then
  nginx -t >/dev/null 2>&1 && paso 5 "nginx -t: syntax is ok, test is successful" 0 || paso 5 "nginx -t" 1 "$(nginx -t 2>&1 | tail -1)"
else paso 5 "nginx -t" 2 "no es el servidor"; fi

# 6-7. Desde Internet: HTTPS y redirección
if definido "${DOMINIO:-}"; then
  r="$(curl -s -m 15 "https://${DOMINIO}/api/pronostico/salud")"
  [[ "$r" == *'"origen_datos":"mariadb"'* ]] && paso 6 "https://${DOMINIO}/api/pronostico/salud con mariadb" 0 || paso 6 "HTTPS desde Internet" 1 "${r:-sin respuesta}"
  linea="$(curl -s -m 10 -o /dev/null -w '%{http_code} %{redirect_url}' "http://${DOMINIO}/")"
  [[ "$linea" == 301\ https://* ]] && paso 7 "http:// redirige con 301 a https://" 0 || paso 7 "Redirección 301" 1 "$linea"
  r="$(curl -s -m 10 -o /dev/null -w '%{http_code}' "https://${DOMINIO}/ollama/api/tags")"
  [ "$r" = 404 ] && paso 7b "/ollama no se publica (404)" 0 || paso 7b "/ollama no se publica" 1 "HTTP $r"
else paso 6 "HTTPS y redirección desde Internet" 2 "DOMINIO pendiente"; fi

# 8. Puertos internos que NO deben responder desde Internet (IP pública del servidor)
if definido "${NUBE_IP_PUBLICA:-}"; then
  for puerto in 3306 8091 8092 11434 5678; do
    abierto "$NUBE_IP_PUBLICA" "$puerto" && paso 8 "Puerto $puerto cerrado en la IP pública" 1 "RESPONDE" \
      || paso 8 "Puerto $puerto cerrado en la IP pública" 0
  done
else paso 8 "Puertos internos cerrados en la IP pública" 2 "NUBE_IP_PUBLICA pendiente"; fi

# 9. Firewall del servidor activo y sin temporizador de rescate pendiente
if tiene ufw && [ "$(id -u)" = 0 ]; then
  ufw status | grep -q "Status: active" && paso 9 "UFW activo" 0 || paso 9 "UFW activo" 1
  systemctl list-timers --all 2>/dev/null | grep -q ufw-rescate && paso 9b "Sin temporizador ufw-rescate" 1 "cancélalo: systemctl stop ufw-rescate.timer" \
    || paso 9b "Sin temporizador ufw-rescate" 0
else paso 9 "UFW activo y sin rescate pendiente" 2 "requiere root en el servidor"; fi

echo "------------------------------------------------------------------"
echo " Resultado: ${ok} OK · ${fallas} FALLA · ${omitidas} OMITIDA"
[ "$fallas" -eq 0 ]
