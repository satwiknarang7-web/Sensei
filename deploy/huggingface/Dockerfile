# Sensei backend image for a Hugging Face Docker Space (free CPU tier).
# The GitHub workflow copies this file to the Space root next to ./backend.
FROM python:3.11-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg curl \
 && rm -rf /var/lib/apt/lists/*

# Hugging Face runs containers as user 1000.
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    BACKEND_HOST=0.0.0.0 \
    BACKEND_PORT=7860 \
    HF_ENDPOINT=https://huggingface.co \
    TRANSCRIBER_TYPE=fast-whisper \
    WHISPER_MODEL_SIZE=tiny

WORKDIR /home/user/app

COPY --chown=user backend/requirements.txt requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir -r requirements.txt

COPY --chown=user backend/ .

EXPOSE 7860
HEALTHCHECK --interval=60s --timeout=10s --start-period=120s CMD curl -fs http://127.0.0.1:7860/api/sys_check || exit 1
CMD ["python", "main.py"]
