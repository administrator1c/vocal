FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 TORCH_HOME=/opt/torch STEM_MODE=ai MAX_SECONDS=180
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libsndfile1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt && pip install 'numpy<2' && pip install torch==2.2.2 torchaudio==2.2.2 --index-url https://download.pytorch.org/whl/cpu && pip install demucs==4.0.1 gdown==5.2.0 'numpy<2'
RUN mkdir -p /opt/drum-model /opt/torch
COPY . .
EXPOSE 10000
CMD ["sh","-c","gunicorn --workers 1 --threads 4 --timeout 120 --bind 0.0.0.0:${PORT:-10000} app:app"]
