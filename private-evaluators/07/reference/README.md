# ParcelCounter deployment

Create secrets/postgres_password with a generated password readable by the app's container UID.
Run docker compose up -d --build and check http://127.0.0.1:8000/health. The database and
cache remain on the Compose network. Back up with bash backup.sh parcels.dump. Restore
with bash restore.sh parcels.dump against a fresh database before starting the web service.
For NixOS, import deployment.nix and set services.parcelcounter.enable, package and
environmentFile. Package the WSGI launcher as bin/parcelcounter and provide database and cache
configuration in the runtime environment file. Keep credentials out of the Nix store.
