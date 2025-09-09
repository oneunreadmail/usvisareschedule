# Use official Playwright Python base image with system deps
FROM mcr.microsoft.com/playwright/python:v1.46.0-jammy

WORKDIR /app

# Install Python deps
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt

# Install browsers (already in base, but ensure deps are up-to-date)
RUN playwright install --with-deps chromium

# App code
COPY src/ /app/src/
COPY entrypoint.sh /app/entrypoint.sh

# Data and screenshots volumes
VOLUME ["/data", "/screenshots"]

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

ENTRYPOINT ["/app/entrypoint.sh"]
