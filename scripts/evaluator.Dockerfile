FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends bash coreutils git rsync shellcheck util-linux \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir 'Flask>=3.1,<4' 'SQLAlchemy>=2,<3'
WORKDIR /bench/work
