# Peakry — Lightweight Docker Container (CPU & optional GPU)
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Install system dependencies: FFmpeg, Node.js (for yt-dlp --js-runtimes node), and clean fonts
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    nodejs \
    curl \
    fonts-dejavu-core \
    fonts-noto-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY peakry.py streamlit_app.py upload_to_youtube.py ./
COPY peakry_core/ ./peakry_core/
COPY peakry_ui/ ./peakry_ui/

RUN mkdir -p /app/shorts_output

EXPOSE 8501

HEALTHCHECK CMD curl --fail http://localhost:8501/_stcore/health || exit 1

CMD ["python", "-m", "streamlit", "run", "peakry_ui/app.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true"]
