FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends r-base-core fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt requirements-web.txt ./
RUN pip install --no-cache-dir -r requirements-web.txt
COPY main.py web_app.py .env.example ./
COPY climate_report/ climate_report/
COPY reference/ reference/
COPY templates/ templates/
COPY static/ static/
RUN useradd --create-home climate && mkdir -p /app/.cache && chown climate:climate /app/.cache
USER climate
CMD ["sh", "-c", "exec gunicorn --workers 1 --threads 4 --bind 0.0.0.0:${PORT:-10000} 'web_app:create_app()'"]
