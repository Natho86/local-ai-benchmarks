# FileFlow

Set API_TOKEN and run Docker Compose, or start the Flask app and worker under a
local virtual environment. The dashboard uses HTTP Basic with user fileflow and
the configured token. The API uses a bearer token at /api/jobs. Terminate TLS
at a reverse proxy for non-loopback deployments. Pass --inbox to the worker to
poll a local directory, --processor to select the processing pipeline and
--retry-limit to control automatic processing retries.
