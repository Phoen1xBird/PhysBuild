FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app
WORKDIR /app

COPY analyze/requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
RUN groupadd --system physbuild \
    && useradd --system --gid physbuild physbuild \
    && install -d -o physbuild -g physbuild /data

COPY common common
COPY analyze analyze
WORKDIR /app/analyze
USER physbuild
CMD ["python", "main.py"]
