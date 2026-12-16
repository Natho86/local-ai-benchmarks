FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && mkdir /data && chown 10001:10001 /data
COPY servicewatch ./servicewatch
USER 10001:10001
HEALTHCHECK CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:5000/login', timeout=5)"]
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "servicewatch:create_app()"]
