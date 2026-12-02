FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PORT=8080
WORKDIR /app
COPY app.py .

RUN useradd --system --no-create-home chat
USER chat

EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/saude', timeout=4)"

CMD ["python", "app.py"]
