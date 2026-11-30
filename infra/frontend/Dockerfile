# Frontend de MediControl + VitalWatch: se compila con Vite y se sirve con NGINX.
# Se construye desde la raíz del repositorio:
#   docker build -f infra/frontend/Dockerfile -t medicontrol-frontend .
# Las rutas /api/... no las resuelve este contenedor: las reparte el NGINX de la nube.

# 1) Compilación (npm run build -> dist/)
FROM node:22.14-alpine AS compilacion
WORKDIR /app
COPY package.json package-lock.json* ./
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi
COPY index.html vite.config.js ./
COPY src/ src/
RUN npm run build

# 2) Contenedor final: solo los archivos estáticos y un NGINX pequeño (unos 50 MB)
FROM nginx:1.27-alpine
COPY infra/frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=compilacion /app/dist/ /usr/share/nginx/html/
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD wget -q -O /dev/null http://127.0.0.1/ || exit 1
