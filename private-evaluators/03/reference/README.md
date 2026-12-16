# ServiceWatch

Set SECRET_KEY, ADMIN_PASSWORD_HASH, DATABASE and a space-separated ALLOWED_ORIGINS. Run gunicorn 'servicewatch:create_app()' and python -m servicewatch.worker as separate processes. The worker takes an exclusive lock beside the SQLite data. Set SECURE_COOKIE=1 when serving through a TLS proxy.
