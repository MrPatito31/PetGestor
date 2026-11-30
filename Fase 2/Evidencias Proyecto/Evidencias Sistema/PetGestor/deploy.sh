#!/bin/bash
# deploy.sh — Script de despliegue para PetGestor en producción
# Uso: ./deploy.sh
# Ejecutar como usuario con acceso a Docker en el servidor

set -euo pipefail

echo "🚀 Iniciando deploy de PetGestor..."

# ── 1. Verificar que existe el .env ────────────────────────────────────────
if [ ! -f ".env" ]; then
  echo "❌ ERROR: No se encontró el archivo .env"
  echo "   Crea un .env con las variables de producción antes de continuar."
  exit 1
fi

# ── 2. Verificar que SECRET_KEY no es el valor de desarrollo ───────────────
if grep -q "cambia_esta_clave_secreta" .env 2>/dev/null; then
  echo "❌ ERROR: Debes cambiar SECRET_KEY en el .env antes de desplegar."
  exit 1
fi

# ── 3. Build de imágenes Docker ────────────────────────────────────────────
echo "🔨 Construyendo imágenes..."
docker compose -f docker-compose.prod.yml build --no-cache

# ── 4. Levantar la base de datos primero ───────────────────────────────────
echo "🗃️  Iniciando base de datos..."
docker compose -f docker-compose.prod.yml up -d db
echo "   Esperando que MySQL esté listo..."
sleep 15

# ── 5. Correr migraciones ──────────────────────────────────────────────────
echo "🔄 Aplicando migraciones de base de datos..."
docker compose -f docker-compose.prod.yml run --rm app flask db upgrade

# ── 6. Levantar toda la aplicación ────────────────────────────────────────
echo "🌐 Levantando la aplicación..."
docker compose -f docker-compose.prod.yml up -d

# ── 7. Verificar que todo está corriendo ──────────────────────────────────
echo "✅ Verificando estado de los contenedores..."
docker compose -f docker-compose.prod.yml ps

echo ""
echo "🎉 Deploy completado!"
echo "   Logs: docker compose -f docker-compose.prod.yml logs -f app"
