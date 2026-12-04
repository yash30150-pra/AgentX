FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1
WORKDIR /srv/agentx

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 agentx

COPY --chown=agentx:agentx app ./app
COPY --chown=agentx:agentx scripts ./scripts
COPY --chown=agentx:agentx alembic ./alembic
COPY --chown=agentx:agentx alembic.ini ./alembic.ini
USER agentx
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
