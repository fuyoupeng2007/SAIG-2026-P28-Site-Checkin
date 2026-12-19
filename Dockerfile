FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir pillow qrcode
COPY workshop/mobile workshop/mobile
COPY web web
USER 10001
CMD ["sh","-c","exec python workshop/mobile/cloud.py"]
