# Security policy

Do not open public issues containing RTSP credentials, plate text, face imagery,
private camera URLs, API keys, or production topology details. Report security
issues privately to the repository owner.

The demo API is not an identity provider. Production deployments must place the
API behind OIDC/OAuth2, enforce tenant and camera authorization, rotate secrets,
encrypt storage, and separate enforcement-mode data from traffic analytics.
