FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir 'Flask>=3.1,<4' 'gunicorn>=23,<26' && mkdir /data && chown 10001:10001 /data
COPY fileflow ./fileflow
USER 10001:10001
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "fileflow:create_app()"]
