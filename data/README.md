# Data policy

Only small synthetic metadata and explicitly redistributable demo assets belong in Git. Do not commit private CCTV, credentials, raw license plates, faces, model weights or large generated artifacts.

For every public clip, add a sidecar record with source, license, download date, checksum, camera/time split and privacy treatment. Use DVC, object storage or a documented download script for larger datasets.
