FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app
WORKDIR /app

COPY gateway/requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
RUN groupadd --system physbuild && useradd --system --gid physbuild physbuild

COPY common common
COPY gateway gateway
WORKDIR /app/gateway
USER physbuild
CMD ["python", "main.py"]
