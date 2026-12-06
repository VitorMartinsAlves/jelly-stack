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

The core images use registry digests captured in [successful x86-64 integration run 47601348544](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/47601348544). The ARM64 workflow verifies that the same pins can be pulled and started on ARM64. Gluetun remains unpinned until its VPN integration can be validated. Update the repository to receive new default image pins; update.sh will not silently upgrade a pinned image.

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

Open http://127.0.0.1:8080. On a new installation the temporary admin password is printed in the private container log (read it locally using `sudo bash scripts/compose.sh logs qbittorrent`). Set a permanent strong password before use. Set download paths to /data/downloads/complete and /data/downloads/incomplete if needed, and configure Radarr/Sonarr download clients manually. Use qbittorrent:8080 in direct mode or gluetun:8080 in VPN mode. Choose distinct categories and disable the existing Deluge client manually if you want to switch. Deluge bootstrap continues to reconcile its own local integration; this extension does not migrate existing torrents or replace Deluge automatically. See [LinuxServer's qBittorrent documentation](https://docs.linuxserver.io/images/docker-qbittorrent/).

When VPN is enabled qBittorrent shares Gluetun's network namespace; verify egress and leak protection before relying on it. Optional images initially use upstream tags; use the image-lock tool for the selected topology. The lock filename is separated by enabled add-ons, preventing old locks from reintroducing disabled services. Existing no-add-on lock filenames are unchanged.
