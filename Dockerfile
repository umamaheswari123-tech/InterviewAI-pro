FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 CODE_EXEC=off
RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements-api.txt requirements-lock.txt ./
RUN pip install --no-cache-dir -r requirements-api.txt -c requirements-lock.txt
COPY requirements-voice.txt .
RUN pip install --no-cache-dir -r requirements-voice.txt || echo "optional voice packages skipped"
COPY . .
EXPOSE 8000
CMD ["sh", "-c", "uvicorn api.main:app --app-dir backend --host 0.0.0.0 --port ${PORT:-8000}"]
