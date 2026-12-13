FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app
WORKDIR /app

COPY store/requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
RUN groupadd --system physbuild \
    && useradd --system --gid physbuild physbuild \
    && install -d -o physbuild -g physbuild /data

COPY common common
COPY store store
WORKDIR /app/store
USER physbuild
CMD ["python", "main.py"]
