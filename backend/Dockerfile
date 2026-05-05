FROM python:3.11-slim

# System deps for OpenCV + InsightFace (build-essential needed for Cython compile)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libgl1-mesa-glx \
    libglib2.0-0 \
    libsm6 \
    libxrender1 \
    libxext6 \
    libgomp1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Pre-download InsightFace buffalo_l models using urllib (avoids onnxruntime init at build time)
RUN python -c "\
import os, urllib.request, zipfile; \
model_dir = os.path.expanduser('~/.insightface/models/buffalo_l'); \
os.makedirs(model_dir, exist_ok=True); \
zip_path = os.path.expanduser('~/.insightface/models/buffalo_l.zip'); \
print('Downloading buffalo_l...'); \
urllib.request.urlretrieve('https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip', zip_path); \
print('Extracting...'); \
with zipfile.ZipFile(zip_path, 'r') as z: z.extractall(model_dir); \
os.remove(zip_path); \
print('Models ready:', os.listdir(model_dir))"

COPY . .

# Create required dirs
RUN mkdir -p uploads/media uploads/students faces faiss_store

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
