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
