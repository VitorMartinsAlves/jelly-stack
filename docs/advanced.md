# Advanced operations

## Interactive configuration

On a Linux terminal, run `python3 scripts/setup.py`. It creates a private .env after validating your selections, never replaces an existing configuration, and prints the deployment command. English and Brazilian Portuguese presets are available.

## Hardware transcoding (optional)

For Intel or AMD, confirm the host DRM render node is available, then set:

```dotenv
JELLYFIN_GPU=vaapi
JELLYFIN_RENDER_DEVICE=/dev/dri/renderD128
JELLYFIN_RENDER_GID=YOUR_NUMERIC_GID
```

Find the actual GID using `stat -c '%g' /dev/dri/renderD128`. Replace the placeholder with the number. Deploy and enable QSV or VA-API in Jellyfin's transcoding settings. The container uses /dev/dri/renderD128.

For NVIDIA, install the compatible host driver and NVIDIA Container Toolkit, then set `JELLYFIN_GPU=nvidia`, deploy and enable NVENC in Jellyfin. The reservation grants access to NVIDIA GPUs on the host. Set the mode to none and redeploy to return to CPU.

See [Jellyfin hardware acceleration](https://jellyfin.org/docs/general/post-install/transcoding/hardware-acceleration/) and [Docker GPU support](https://docs.docker.com/compose/how-tos/gpu-support/). CI validates Compose rendering, not physical transcoding performance. A compatible device, drivers, codecs and Jellyfin settings are required.

## Backup retention

Preview retention:

```bash
sudo python3 scripts/prune-snapshots.py --keep 3 --days 21
```

After reviewing the list, add `--apply` to delete eligible snapshots and their exact rollback tags. At least three complete, checksummed snapshots are retained by default. Corrupted/incomplete snapshots and pre-restore quarantines are not removed automatically. No media is deleted. Do not schedule deletion until you've tested restoration and verified independent backups.

## Additional CI

The ARM64 workflow runs a native Linux integration test. The image vulnerability report checks HIGH/CRITICAL vulnerabilities in upstream images; it is report-only and does not claim images are vulnerability-free. Consult the results before enabling new hardware or deploying new upstream images.

## Pinned default images

The core images use registry digests captured in [successful x86-64 integration run 47601348544](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/47601348544). The ARM64 workflow verifies that the same pins can be pulled and started on ARM64. Gluetun, Bazarr and qBittorrent are pinned to registry manifest digests resolved in [run 47605683983](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/47605683983). The live VPN test requires provider credentials. Update the repository to receive new default image pins; update.sh will not silently upgrade a pinned image.

## Optional add-ons

Set any of the following in .env and run `sudo bash deploy.sh` (use deploy, not update, when changing topology):

| Option | Local port | Purpose |
| --- | ---: | --- |
| `BAZARR_ENABLED=true` | 6767 | Subtitle management |
| `QBITTORRENT_ENABLED=true` | 8080 | Additional download client |
| `DASHBOARD_ENABLED=true` | 8780 | Service launcher and HTTP readiness |

All add-on UIs bind to 127.0.0.1 even if WEB_BIND_IP is changed. Use SSH forwarding from a remote machine. The dashboard contains no credentials, has no Docker socket access and does not administer containers. It only checks fixed internal HTTP endpoints.

### Bazarr

Open http://127.0.0.1:6767 and enable authentication. Under Settings → Library, add Sonarr (host sonarr, port 8989) and Radarr (host radarr, port 7878), with their API keys from the respective Settings → General pages. Internal media paths already match, so no path mapping should be necessary. Select authorized subtitle providers and your language preferences. See the [Bazarr setup guide](https://wiki.bazarr.media/Getting-Started/Setup-Guide/). Configuration is manual to avoid overwriting existing settings.

### qBittorrent

Open http://127.0.0.1:8080. On a new installation the temporary admin password is printed in the private container log (read it locally using `sudo bash scripts/compose.sh logs qbittorrent`). Set a permanent strong password before use. Set download paths to /data/downloads/complete and /data/downloads/incomplete if needed, and configure Radarr/Sonarr download clients manually. Use qbittorrent:8080 in direct mode or gluetun:8080 in VPN mode. Choose distinct categories. To manage download clients yourself, set DELUGE_AUTO_CONFIGURE=false and then disable the existing Deluge client manually in Radarr/Sonarr; subsequent bootstrap runs will not re-enable or rewrite it. Deluge itself remains installed and configured. This extension does not migrate existing torrents or replace Deluge automatically. See [LinuxServer's qBittorrent documentation](https://docs.linuxserver.io/images/docker-qbittorrent/).

When VPN is enabled qBittorrent shares Gluetun's network namespace; verify egress and leak protection before relying on it. Optional images are pinned by manifest digest; use the image-lock tool for the selected topology if needed. The lock filename is separated by enabled add-ons, preventing old locks from reintroducing disabled services. Existing no-add-on lock filenames are unchanged.

## Health notifications (optional)

Run `sudo python3 scripts/check-health.py` for a read-only health check. It returns 1 when a service is unavailable or unhealthy, and skips checks during a deployment/restore operation. The dashboard remains local; the monitor is a separate host command and does not expose the Docker socket to a container.

For alerts, configure a private HTTPS ntfy topic in .env using NTFY_URL and an optional NTFY_TOKEN. Then run `sudo python3 scripts/check-health.py --notify`. Only state transitions are published, including recovery, with service names and states (not credentials or logs). Delivery failures return 2 and are retried on the next check. Use an access-controlled topic and keep the token private. No external messages are sent by default. See [ntfy publishing](https://docs.ntfy.sh/publish/).

To schedule periodic checks yourself, use the root crontab, replacing the absolute installation path:

```cron
*/5 * * * * /usr/bin/python3 /absolute/path/to/jelly-stack/scripts/check-health.py --notify
```

The optional systemd timers described below can automate these checks instead of cron. The monitor cannot notify when the entire host is offline; use independent external uptime monitoring for that case. No cron entry is installed automatically.

## Automatic optional-service setup and client selection

For a new installation, the interactive wizard offers Deluge or qBittorrent and optional Bazarr. To opt in from an existing installation, set QBITTORRENT_ENABLED=true, QBITTORRENT_AUTO_CONFIGURE=true and DOWNLOAD_CLIENT=qbittorrent. For Bazarr, set BAZARR_ENABLED=true and BAZARR_AUTO_CONFIGURE=true. Fresh add-on configuration uses the shared password or the optional dedicated password; existing custom passwords are never reset. Set BAZARR_API_KEY to the existing key when adopting an existing Bazarr. The bootstrap connects Bazarr to local Arr services; providers and subtitle-language profiles still require your choices. qBittorrent uses admin, creates separate categories and configures its download paths. Switching disables the local Deluge integration without deleting jobs. DOWNLOAD_CLIENT=manual leaves existing Arr clients alone. Review active torrents before switching; this is not a torrent-state migration. Bazarr's native password storage uses MD5; use a separate strong random password and retain loopback access.

## Scheduled configuration backup and encrypted remote copies

`sudo bash scripts/backup.sh` creates a consistent configuration-only snapshot without downloading new images. It briefly stops running services and resumes them afterward. Media and container image archives are not included.

Preview timers: `python3 scripts/schedule.py preview --notify --retention`. Install with sudo and action install instead of preview; use remove to remove the timers. Scheduling is opt-in and requires systemd. Default daily backup and five-minute health check; retention and external notifications are opt-in. For remote backups install Restic, initialize your own encrypted repository and provide RESTIC_REPOSITORY and RESTIC_PASSWORD_FILE in a root-only /etc/jelly-stack/restic.env; use --remote on timer installation. Keep the password file and offsite credentials separately. Remote snapshots include only configuration; local rollback tags are not portable. On a new host, restore to a staging directory, verify checksums, inspect paths and image availability, and migrate config/.env manually before deployment. Never restore a remote archive directly over live data.

## Assisted media migration

Run `python3 scripts/migrate.py --downloads /mnt/downloads --movies /mnt/movies --tv /mnt/tv` to preview the existing paths. Add --apply only on a fresh checkout to create a validated private .env without overwriting existing settings. No files are moved or copied. Review ownership, make independent backups and deploy. Third-party application databases and active torrent migration are not automated.

## Registry rate limits

Deploy and update resolve unique image references and pull sequentially before starting or replacing services. Immutable digest references already present locally are reused; mutable references are always pulled. Transient network errors and registry rate limits (including retry-after responses) use bounded exponential backoff. A permanent error stops the operation rather than silently changing a pin. No image is replaced before the required pulls succeed.

### Snapshot safety preflight

Backup and restore refuse symlinked or non-private backup directories, malformed checksum manifests, corrupted archives, absolute or traversing archive paths, unsafe links, special files and privileged regular-file modes. The configuration archive must contain the config directory and a regular .env file. The restore validates the archive before stopping containers. Existing backup directories must be owned by root and mode 0700; review old paths and permissions manually instead of granting broad access. Configurations containing external or parent-relative symlinks require manual migration. A checksum detects corruption, not a malicious root-level attacker; only restore trusted, locally generated snapshots. Release publication requires successful AMD64 CI, ARM64 integration, optional add-on integration and secret history scan on the exact main SHA. The image vulnerability workflow is a report, not evidence of zero vulnerabilities.

## Operational diagnostics

Use `sudo python3 scripts/operations.py ports` to check planned host bindings against running containers and a socket probe. Existing Jelly Stack bindings are allowed so redeployment works. The check is advisory about future availability (another process can bind a port afterward). Deployment stops on a detected conflict. `sudo python3 scripts/operations.py report` returns read-only aggregate API and storage data; it checks at most 250 queue entries per Arr, and flags are not a definitive stall diagnosis. Tune thresholds with `--min-free-gib 10 --max-used-percent 90`. For combined notifications: `sudo python3 scripts/check-health.py --diagnostics --notify`. Preview timers with `python3 scripts/schedule.py preview --diagnostics --notify`; install using the existing schedule workflow. Configure your own HTTPS ntfy topic. Diagnostics never perform a search, restart, removal or download.

Use `sudo python3 scripts/indexer-wizard.py` for guided setup and `--test` to explicitly test existing enabled providers. When the health timer includes `--diagnostics`, progress is sampled every five minutes; a 30-minute period with unchanged remaining bytes flags a possible stall. State contains hashed IDs, bytes and timestamps in the private backup directory. Long gaps and any progress reset the observation.

## Read-only Control Center

Enable `DASHBOARD_ENABLED=true`, run deploy, and access localhost:8780 or forward that port with SSH. The collector writes aggregate data into the root-owned non-writable-by-others `dashboard-state/` directory; the dashboard mounts only the static app and this directory read-only. A snapshot is generated during deploy, and `sudo python3 scripts/check-health.py --diagnostics` publishes updated metrics and historical stall counts. Preview the periodic configuration with `python3 scripts/schedule.py preview --diagnostics`; use the documented install/remove workflow. The host CPU figure is a short sample, filesystem grouping uses device IDs without publishing them, and no actual media capacity is summed twice within a device. The UI marks snapshots stale after ten minutes. HTTP probes and host snapshots have separate freshness. Do not publish this unauthenticated read-only interface to the internet. Administrative write actions are a separate roadmap phase.

The Control Center frontend is a Vue/TypeScript project in `dashboard/frontend`. Production assets are built by `sudo python3 scripts/build-dashboard.py` (called by deploy/update when enabled), using a disposable Node container and a committed npm lockfile. Generated files are ignored by Git. The existing Python HTTP server serves only the generated index and allowlisted asset routes. No host Node.js is required. Development uses `npm ci`, `npm run dev`, `npm run build` and Playwright tests from the frontend directory.

The FastAPI backend supports optional password gating via `sudo python3 scripts/dashboard-auth.py set-password` and `DASHBOARD_AUTH_ENABLED=true`. Credentials are salted verifiers (root-owned, mode 0640, GID 65534); the panel reads them without write privileges. Sessions are bounded and expire; password rotation revokes old sessions. Cross-origin login/logout is rejected and logout requires a CSRF token. The deployment uses hash-locked wheels in the existing pinned Python image. Keep the panel on localhost or inside SSH; the session cookie is not Secure on HTTP. `dashboard-state/` is excluded from configuration snapshots; set the password again when migrating to a different host. Administrative write actions remain a separate phase.

### Local host restart agent

With dashboard authentication configured, opt in using `DASHBOARD_ADMIN_ENABLED=true` and deploy. Start `sudo python3 scripts/dashboard-agent.py serve` from the trusted checkout. The single-operation Unix socket is accessible to the dashboard UID, but the agent separately authenticates every request and accepts only a fixed restart allowlist. It verifies Docker Compose labels and container identity, acquires the shared operation lock, and records root-only audit events. No arbitrary command, Docker socket mount or remote listener is introduced. The agent is manually started, supports Linux rootful Docker, and should be stopped when not needed. After a timeout, inspect service status rather than automatically retrying. See README for configuration, limits and disable procedure.
