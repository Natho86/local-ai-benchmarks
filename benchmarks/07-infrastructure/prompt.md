# Deploy ParcelCounter

Provide production-style deployment configuration for existing ParcelCounter. The app
uses Flask, PostgreSQL and Redis. Supply Dockerfile, compose.yaml, deployment.nix,
backup.sh, restore.sh, and README.md. Use a multi-stage Dockerfile, a non-root app,
health checks for all services, named volumes, a file-mounted PostgreSQL password,
and a production WSGI command. Do not publish PostgreSQL or Redis on the host.
Expose the web service on loopback by default. Provide a NixOS service module with
an enable option, an environment file and systemd restrictions. Include backup and
restore scripts using PostgreSQL utilities, plus usage and deployment documentation.
Avoid applying any configuration to the benchmark host.
