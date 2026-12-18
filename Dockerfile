FROM python:3.12-slim

# Que los mensajes del programa salgan al momento en los registros.
ENV PYTHONUNBUFFERED=1

WORKDIR /app
# Usuario sin privilegios: si algo se vulnerara, tendría menos poder.
RUN useradd --create-home usuario && chown usuario /app

# Primero solo las librerías: Docker reutiliza esta capa si no cambian.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Solo los archivos que hacen falta para ejecutar.
COPY --chown=usuario api.py asistente.py herramientas.py limites.py index.html ./

USER usuario

# Cloud Run indica el puerto en la variable PORT; por defecto, 8080.
CMD ["sh", "-c", "uvicorn api:crear_app_desde_entorno --factory --host 0.0.0.0 --port ${PORT:-8080}"]
