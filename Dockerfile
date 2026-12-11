FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
# Tesseract powers the optional "read text inside images" rule (raid posts are often images).
RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-ara tesseract-ocr-eng \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
# Second model of the porn filter: whole-picture classifier (drawings / hentai /
# neutral / porn / sexy). GantMan nsfw_model as ONNX, MIT licence. The build
# fails if the file is not byte-for-byte the one that was tested.
ARG NSFW_MODEL_URL=https://github.com/Fyko/nsfw/releases/download/v0.3.0/model.onnx
ARG NSFW_MODEL_SHA256=0dca163d933af88e03fa0f9d233655857e9cc9f38bfd2bc28ba57c486d70feaf
RUN mkdir -p /app/models && U="$NSFW_MODEL_URL" H="$NSFW_MODEL_SHA256" python -c "import hashlib,os,urllib.request; d=urllib.request.urlopen(os.environ['U'], timeout=180).read(); h=hashlib.sha256(d).hexdigest(); assert h == os.environ['H'], 'model checksum mismatch: ' + h; open('/app/models/nsfw_mobilenet.onnx', 'wb').write(d)"
COPY bot ./bot
EXPOSE 8080
CMD ["python", "-m", "bot"]
