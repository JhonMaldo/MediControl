#!/bin/bash
# Arma la configuración real de NGINX con los valores de infra/inventario.env.
# Se ejecuta en TU computadora (donde está el inventario), no en el servidor:
#
#   bash infra/nube/generar_nginx.sh > medicontrol.conf
#   scp medicontrol.conf root@IP_PUBLICA:/etc/nginx/sites-available/medicontrol
#
# Se niega a continuar si algún dato sigue "pendiente" o vacío.
set -euo pipefail

aqui="$(cd "$(dirname "$0")" && pwd)"
inventario="${INVENTARIO:-$aqui/../inventario.env}"
if [ ! -f "$inventario" ]; then
  echo "No existe $inventario. Copia infra/inventario.env.example y llénalo." >&2
  exit 1
fi
# shellcheck disable=SC1090
set -a; . "$inventario"; set +a

faltan=()
for variable in DOMINIO NODO_DOKPLOY_VPN_IP NODO_IA_VPN_IP NODO_AUTOMATIZACION_VPN_IP; do
  valor="${!variable:-}"
  if [ -z "$valor" ] || [ "$valor" = "pendiente" ]; then
    faltan+=("$variable")
  fi
done
if [ ${#faltan[@]} -gt 0 ]; then
  echo "Faltan datos en $inventario: ${faltan[*]}" >&2
  exit 1
fi

sed -e "s/__DOMINIO__/${DOMINIO}/g" \
    -e "s/__IP_NODO_DOKPLOY__/${NODO_DOKPLOY_VPN_IP}/g" \
    -e "s/__IP_NODO_IA__/${NODO_IA_VPN_IP}/g" \
    -e "s/__IP_NODO_AUTOMATIZACION__/${NODO_AUTOMATIZACION_VPN_IP}/g" \
    "$aqui/nginx/medicontrol.conf"
