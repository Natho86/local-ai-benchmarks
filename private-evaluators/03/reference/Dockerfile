FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && mkdir /data && chown 10001:10001 /data
COPY servicewatch ./servicewatch
USER 10001:10001
CMD ["flask", "--app", "servicewatch", "run", "--host", "0.0.0.0"]
