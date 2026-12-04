FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && addgroup --system --gid 10001 bot \
    && adduser --system --uid 10001 --ingroup bot --home /app bot

COPY --chown=bot:bot . .
USER 10001:10001

CMD ["sh", "-c", "alembic upgrade head && python -m app"]
