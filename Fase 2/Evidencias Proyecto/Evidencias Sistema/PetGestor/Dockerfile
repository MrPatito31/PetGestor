FROM python:3.11-slim

# Evitar prompts interactivos durante la instalación
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    # Deshabilitar el hash de bytes aleatorio para reproducibilidad
    PYTHONHASHSEED=random \
    # Optimizaciones de pip
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Instalar dependencias del sistema para PyMySQL
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    default-libmysqlclient-dev \
    pkg-config \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copiar e instalar dependencias Python
# (capa separada: sólo se reconstruye si cambia requirements.txt)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copiar el resto del proyecto y crear usuario no-root
COPY . .

RUN useradd --create-home --shell /bin/bash appuser \
    && mkdir -p /app/instance \
    && chown -R appuser:appuser /app

USER appuser

# Puerto de Flask / Gunicorn
EXPOSE 5000

# Gunicorn con:
#   -w 3          → 3 workers (2×CPU+1 para contenedor de 1 núcleo)
#   --threads 2   → 2 hilos por worker (maneja I/O en espera de BD)
#   --timeout 120 → tiempo máximo por request (suficiente para IA de peinado)
#   --preload     → pre-carga la app antes de hacer fork (menos RAM por worker)
#   --access-logfile - → logs al stdout para docker logs
CMD ["gunicorn", \
     "--bind", "0.0.0.0:5000", \
     "--workers", "3", \
     "--threads", "2", \
     "--timeout", "120", \
     "--preload", \
     "--access-logfile", "-", \
     "--error-logfile", "-", \
     "run:app"]
