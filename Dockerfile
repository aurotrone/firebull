# Full Linux box for the agent (desktop packages included). Run:
#   docker build -t firebull . && docker run --env-file .env -v $PWD/workspace:/app/workspace firebull
# Sandbox is on by default and the container runs as a non-root user "firebull".
# The host shell fallback is off. To use it, set HOST_SHELL=1 yourself.
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg espeak-ng tesseract-ocr tesseract-ocr-hin xvfb git util-linux \
    && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home --uid 10001 firebull
WORKDIR /app
COPY requirements.txt .
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
RUN pip install --no-cache-dir -r requirements.txt \
    && python -m playwright install --with-deps chromium \
    && chmod -R a+rX /ms-playwright
COPY --chown=firebull:firebull . .
RUN mkdir -p /app/workspace /app/.sandbox && chown -R firebull:firebull /app
USER firebull
ENV SANDBOX=1 HOST_SHELL=0
CMD ["python", "scripts/tgbot.py"]
