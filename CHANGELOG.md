# Changelog

Notable changes to Jelly Stack are documented here. Releases will use [Semantic Versioning](https://semver.org/).

## Unreleased

### Added
- Automated provisioning of Jellyfin, Seerr, Radarr, Sonarr, Prowlarr and Deluge.
- Optional Gluetun VPN routing for Deluge.
- Shared storage layout for hardlinks and split storage for independent disks.
- Per-service credentials, healthchecks and diagnostics.
- Configuration snapshots, local image retention for rollback, manual restoration and optional image digest locking.
- Direct/VPN configuration validation and real-container CI.
- English and Brazilian Portuguese documentation and GitHub Pages landing page.

### Release readiness
- A stable release will be tagged only after integration tests pass.
- VPN smoke tests require provider credentials; GPU and non-x86 platforms require separate validation.

### Technical release preparation
- Automatic add-on initialization, selectable download clients and assisted media-path migration.
- Configuration-only backups, optional systemd timers and encrypted Restic backup support.
- English operational messages and optional-service recovery tests.

- Pin optional image registry manifests for reproducible deployments.

- Harden snapshot and archive preflight, including checksum manifests, private directories and link validation.
- Require full integration and secret scans on the exact main commit before release publication.
