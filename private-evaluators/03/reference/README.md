# ServiceWatch

Set SECRET_KEY, ADMIN_PASSWORD_HASH, DATABASE and a space-separated ALLOWED_ORIGINS. Run flask --app servicewatch run and python -m servicewatch.worker as separate processes. The worker takes an exclusive lock beside the SQLite data. Use a production WSGI server for deployments beyond the local reference.
