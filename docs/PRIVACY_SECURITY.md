# Privacy and security

## Threat model

Protected assets include camera credentials, live location/context, raw frames, plate/face imagery, derived trajectories, API write actions, review exports and control recommendations. Threats include credential leakage, unauthorized surveillance, linkage across cameras, tampered events, model-evasion, denial of service and unsafe use of advisory control output.

## Defaults

- raw frames are not stored;
- redacted snapshots are overwritten rather than accumulated;
- person and plate regions are blurred in operator output;
- source URI credentials are masked in the database/API;
- ANPR is disabled;
- cross-camera ReID is disabled;
- API writes require a secret key;
- audit records capture review/alert state changes;
- control records always say `simulation_only`.

## Production requirements

1. Use OIDC and role-based authorization instead of a shared API key.
2. Encrypt streams where camera capability permits; isolate the camera network.
3. Store secrets in a managed secret store and rotate them.
4. Sign or authenticate edge events and enforce schema validation.
5. Encrypt databases/object storage and use short, automated retention policies.
6. Restrict review and enforcement roles separately.
7. Log access without placing personal data in logs.
8. Conduct a data-protection impact assessment and legal review.
9. Test redaction recall and fail closed when redaction is unavailable.
10. Require independent traffic-engineering and functional-safety review before any field actuation.

## Plate mode

The included interface can crop a plate and call an optional recognizer, but enforcement mode is not enabled by default. When enabled for a lawful, approved use case, normalize the text, immediately create an HMAC token, discard plaintext unless strictly required and record an audit event. A simple OCR library is not enforcement-grade ANPR.
