<div align="center">

<img src="docs/assets/logo.svg" alt="Jelly Stack logo" width="100" height="100">

# Jelly Stack — Self-hosted Jellyfin Media Server with Docker Compose

**Your media. Your server. One deployment.**

An automated Docker Compose media stack for Jellyfin, Seerr, Radarr, Sonarr, Prowlarr and Deluge, with optional Gluetun VPN support. Spend less time wiring services together and more time enjoying your own media library.

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![CI](https://github.com/VitorMartinsAlves/jelly-stack/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/VitorMartinsAlves/jelly-stack/actions/workflows/ci.yml)
[![Docker Compose](https://img.shields.io/badge/Docker_Compose-2.24.4%2B-2496ED?logo=docker&logoColor=white)](#requirements)
[![Platform](https://img.shields.io/badge/Platform-Linux-FCC624?logo=linux&logoColor=black)](#requirements)
[![VPN](https://img.shields.io/badge/VPN-Optional-0891B2)](#optional-vpn)
[![Storage](https://img.shields.io/badge/Storage-Hardlink_ready-7C3AED)](#storage-and-hardlinks)

[Project website](https://vitormartinsalves.github.io/jelly-stack/) · [Roadmap](#roadmap-and-resume-point) · [Quick start](#quick-start) · [What's included](#whats-included) · [Storage](#storage-and-hardlinks) · [VPN](#optional-vpn) · [FAQ](#faq) · [Português (Brasil)](README.pt-BR.md)

</div>

---

## Roadmap and resume point

The [detailed roadmap](ROADMAP.md) is the source of truth. Resume from the first unchecked acceptance criterion; do not mark a task complete before the exact PR commit passes its tests.

| Stage | Work | Status / acceptance criteria |
| --- | --- | --- |
| 0 | Core stack, backups, Recyclarr | Merged; [Recyclarr sync and rollback evidence](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/47947771697) |
| 1 | SuggestArr and Maintainerr | [PR #18](https://github.com/VitorMartinsAlves/jelly-stack/pull/18) merged; [startup and rollback CI](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/47955151079); immutable pins verified in PR #19 |
| 2 | Operational diagnostics | Port preflight, indexer/client/queue checks, storage report, optional ntfy alerts implemented; unit and container CI passed, external validation pending |
| 3 | Automatic SuggestArr setup | Opt-in fresh connection provisioning implemented; real integration CI passed; operator still completes setup and provides TMDb key |
| 4 | Automatic Maintainerr setup | Opt-in fresh Jellyfin/Arr/Seerr connection provisioning implemented; no deletion rules; real integration CI passed |
| 5 | Recyclarr PT-BR formats | Opt-in separate 1080p/2160p profiles, local language formats and TRaSH scores implemented; real preview/sync, profile preservation and idempotence passed |
| 6 | Indexer wizard and diagnostics | Guided authorized source setup, explicit per-indexer test and sanitized error classification implemented; CI passed; real provider validation pending |
| 7 | Download/storage monitoring | Queue and disk snapshots plus 30-minute progress tracking implemented; read-only dashboard implemented; client-specific diagnosis and safe migration validation pending |
| 8 | Centralized notifications | Optional combined ntfy warnings implemented; event routing, delivery tests and provider adapters pending |
| 9 | Public website and admin UI | Public site redesigned in PR #19; read-only Control Center merged in PR #20; Vue/TypeScript merged in PR #21; FastAPI and optional password authentication merged in PR #22; opt-in allowlisted restart implementation awaiting CI; other administrative operations pending |
| 10 | Stable release | Audit security, CI, real GPU/VPN/remote backup validation and publish v1.0.0 |

**Next resume point:** [PR #22](https://github.com/VitorMartinsAlves/jelly-stack/pull/22) merged after [real container integration](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/48215412535) and all five workflows passed. Validate the host restart agent PR (independent password verification, CSRF, allowlist, lock, audit and real restart), then implement read-only sanitized logs, client-specific diagnostics, backup management, storage and notification adapters. Keep administrative actions explicitly opt-in.

## Why Jelly Stack?

Most media server setups require installing several containers, copying API keys and configuring each integration manually. Jelly Stack automates the initial provisioning through the applications' APIs and keeps the deployment manageable with a small set of commands.

- **Automated setup** — create administrative accounts, libraries, root folders, download categories and application integrations.
- **No mandatory VPN** — start directly on your network or route only Deluge through Gluetun.
- **Storage that makes sense** — use a shared data mount for hardlinks, or keep separate host paths for existing disks.
- **Secure defaults** — web interfaces bind to loopback, with optional separate service passwords.
- **Operational tools included** — healthchecks, diagnostics, image digest locking, configuration snapshots and attempted rollback on update failure.
- **Repeatable provisioning** — re-run the bootstrap to reconcile supported integrations without wiping databases.
- **Real-container CI** — test the deployment, hardlink creation, healthchecks, repeated provisioning and update/restore flows.

Designed for Linux homelabs, home media servers and VPS deployments. The project configures infrastructure; it does not supply media, subscriptions, tracker credentials or copyrighted content.

## What's included

| Application | Purpose | Local port |
| --- | --- | ---: |
| [Jellyfin](https://jellyfin.org/) | Stream your personal movies and TV library | 8096 |
| [Seerr](https://docs.seerr.dev/) | Discover and request movies and series | 5055 |
| [Radarr](https://radarr.video/) | Organize and manage movies | 7878 |
| [Sonarr](https://sonarr.tv/) | Organize and manage TV series | 8989 |
| [Prowlarr](https://prowlarr.com/) | Manage and synchronize indexers | 9696 |
| [Deluge](https://deluge-torrent.org/) | BitTorrent download client | 8112 |
| [Gluetun](https://github.com/qdm12/gluetun) | Optional VPN gateway for download clients | — |
| qBittorrent | Optional download client | 8080 |
| Bazarr | Optional subtitle automation | 6767 |
| Recyclarr | Optional quality-size synchronization | — |
| SuggestArr | Optional recommendations | 5000 |
| Maintainerr | Optional library maintenance | 6246 |
| Dashboard | Optional read-only control center | 8780 |

### How the services work together

```mermaid
flowchart LR
    U[User] --> S[Seerr]
    S --> R[Radarr]
    S --> T[Sonarr]
    R <-->|Indexers| P[Prowlarr]
    T <-->|Indexers| P
    R --> D[Deluge]
    T --> D
    D --> DL[Downloads]
    DL -->|Import| M[Movies and TV]
    R --> M
    T --> M
    M -->|Read-only library| J[Jellyfin]
    J --> U
    D -. Optional tunnel .-> V[Gluetun VPN]
```

Seerr handles requests, Radarr and Sonarr manage the libraries, Prowlarr synchronizes indexers, Deluge handles downloads, and Jellyfin serves the resulting media. Gluetun is optional and does not tunnel the other applications.

## Quick start

For guided first-install configuration on a Linux terminal, run `python3 scripts/setup.py` after cloning. The wizard never overwrites an existing `.env`. See [advanced operations](docs/advanced.md) for optional GPU support and backup retention.

### Requirements

- Linux host with Docker Engine and Docker Compose **2.24.4+** recommended (required for shared storage or VPN mode).
- Git, Bash, Python 3 (for update/restore operations), GNU coreutils, tar, and util-linux (`flock`).
- Administrative access via `sudo` and sufficient storage for media, containers and backups.
- x86-64 and ARM64 are exercised by CI; the full optional add-on smoke test runs on x86-64. Upstream image support and hardware capabilities still apply.

See [Docker's installation documentation](https://docs.docker.com/engine/install/) if Docker is not installed.

### 1. Clone and configure

```bash
git clone https://github.com/VitorMartinsAlves/jelly-stack.git
cd jelly-stack
cp .env.example .env
chmod 600 .env
id -u
id -g
```

Edit `.env` to match your host's user/group IDs and preferred time zone. The default is `America/Sao_Paulo`; choose your local IANA time zone if needed.

For a fresh deployment with the default layout, you can leave `STACK_ADMIN_PASSWORD=CHANGE_ME`. The deployment script generates and saves a strong password automatically. Set `DATA_ROOT` to a dedicated media directory if you prefer a separate drive.

### 2. Deploy

```bash
sudo bash ./deploy.sh
```

The script validates configuration, prepares directories, pulls images, starts containers and provisions service integrations. Transient image pull failures are retried. On success, stdout contains the six service credentials; warnings and diagnostic output go to stderr. Keep the output private.

### 3. Open your applications

Start with [Seerr](http://127.0.0.1:5055/) to manage requests and [Jellyfin](http://127.0.0.1:8096/) to access your library.

| Web interface | URL on the server |
| --- | --- |
| Jellyfin | http://127.0.0.1:8096 |
| Seerr | http://127.0.0.1:5055 |
| Radarr | http://127.0.0.1:7878 |
| Sonarr | http://127.0.0.1:8989 |
| Prowlarr | http://127.0.0.1:9696 |
| Deluge | http://127.0.0.1:8112 |

If the server is remote, use SSH port forwarding from your own computer:

```bash
ssh -N \
  -L 8096:127.0.0.1:8096 \
  -L 5055:127.0.0.1:5055 \
  -L 7878:127.0.0.1:7878 \
  -L 8989:127.0.0.1:8989 \
  -L 9696:127.0.0.1:9696 \
  -L 8112:127.0.0.1:8112 \
  user@your-server
```

For private LAN or Tailscale access, set `WEB_BIND_IP` to the corresponding server address. Do not expose administrative interfaces directly to the internet. Use an authenticated HTTPS reverse proxy or private network where appropriate.

> [!IMPORTANT]
> Provisioning does not guarantee a working indexer or available media. Configure sources you are authorized to use in Prowlarr. Jelly Stack attempts an optional Internet Archive integration, but skips it if the upstream definition or live test is unavailable. Only download or share media you have the legal right to use.

## What is configured automatically?

| Service | Bootstrap behavior |
| --- | --- |
| Jellyfin | Initial administrator, Movies and TV Shows libraries |
| Seerr | Jellyfin authentication, library synchronization and Radarr/Sonarr connections |
| Radarr and Sonarr | Form authentication, root folders and Deluge download client |
| Prowlarr | Radarr/Sonarr application connections and indexer synchronization |
| Deluge | WebUI password initialization, download paths, Label plugin and application categories |

By default, the bootstrap creates Brazilian Portuguese 1080p and 4K profiles, including a Portuguese audio custom format in Sonarr. Set `MEDIA_LANGUAGE=default` to retain the native Arr profiles instead, and `DEFAULT_QUALITY_PROFILE` to the name of a profile for new Seerr connections. Configure `JELLYFIN_UI_CULTURE`, `JELLYFIN_METADATA_COUNTRY` and `JELLYFIN_METADATA_LANGUAGE` for fresh Jellyfin installations (for example, `en-US`, `US`, `en`). Existing Seerr profiles and Jellyfin locale settings are preserved. Existing user profiles are not automatically replaced. Language detection depends on release metadata and the applications' own capabilities.

## Optional add-ons

Enable `BAZARR_ENABLED=true` for subtitle management, `QBITTORRENT_ENABLED=true` for an additional download client, or `DASHBOARD_ENABLED=true` for a local service launcher with HTTP readiness indicators. All three are off by default and bind to loopback. Deluge remains the default; opt in to automatic qBittorrent and Bazarr setup using the installer or the documented settings. See [optional add-on setup](docs/advanced.md#optional-add-ons) before enabling them.

### Recyclarr (optional)

Set `RECYCLARR_ENABLED=true` in `.env` and run `sudo bash deploy.sh`. The installer generates a private server key and discovers Radarr/Sonarr API keys automatically. Recyclarr initially manages only TRaSH quality size limits, not language scores, existing profiles, naming or custom formats. Size limits affect release eligibility. The default schedule is 04:00 in the configured time zone. Preview changes with `sudo bash scripts/compose.sh exec -T recyclarr recyclarr sync --preview`; apply manually with the same command without `--preview`. No ports are published. Edit `config/recyclarr/recyclarr.yml` and `settings.yml` to customize; restart after changing settings. Existing configuration is preserved. To prevent scheduled changes, disable the add-on and redeploy, or set `server.schedule.enabled: false` in its settings and restart. Backups include its private configuration. See the [Recyclarr documentation](https://recyclarr.dev/).

### SuggestArr and Maintainerr (optional)

Enable `SUGGESTARR_ENABLED=true` and/or `MAINTAINERR_ENABLED=true` in `.env`, then run `sudo bash deploy.sh`. Both are local-only, use persistent private configuration, and appear in the optional dashboard. SuggestArr is at `http://127.0.0.1:5000`, Maintainerr at `http://127.0.0.1:6246`.

Finish setup in each service's UI. For SuggestArr, supply your own [TMDb API key](https://www.themoviedb.org/settings/api), Jellyfin API key and Seerr API key, using `http://jellyfin:8096` and `http://seerr:5055` as internal URLs. Fresh settings require approval, keep authentication on and disable next-season follow-up and automatic Seerr declines; verify these settings and keep cleanup off before creating jobs. For Maintainerr, choose Jellyfin and enter its API key; optionally add Radarr (`http://radarr:7878`), Sonarr (`http://sonarr:8989`) and Seerr. No deletion rules or media mounts are provisioned; API credentials can still allow deletion through connected applications. Start with non-destructive collections and review all actions before enabling rules. Never expose setup/admin interfaces to untrusted users. For remote use, forward ports 5000 and 6246 over SSH. Existing settings are preserved. See [SuggestArr installation](https://github.com/giuseppe99barchetta/SuggestArr/blob/main/docs/INSTALLATION.md) and [Maintainerr documentation](https://docs.maintainerr.info/).

## Configuration

All deployment settings are managed through [`.env.example`](.env.example). Use literal values without leading quotes, dollar-sign interpolation, surrounding whitespace or inline comments. Place comments on separate lines.

| Setting | Default / behavior |
| --- | --- |
| `STACK_ADMIN_USERNAME` | `admin` |
| `STACK_ADMIN_PASSWORD` | `CHANGE_ME` generates a password on fresh installs; custom values must contain at least 10 characters |
| `RADARR_ADMIN_PASSWORD`, `SONARR_ADMIN_PASSWORD`, `PROWLARR_ADMIN_PASSWORD`, `DELUGE_ADMIN_PASSWORD` | Empty inherits the shared password; optional independent passwords |
| `SEERR_ADMIN_EMAIL` | `admin@localhost`; set a real address if using notifications |
| `PUID`, `PGID` | `1000`, `1000`; match media ownership |
| `TZ` | `America/Sao_Paulo` |
| `BOOTSTRAP_TIMEOUT` | `600` seconds (60–3600 allowed) |
| `STORAGE_MODE` | `auto`; shared when individual paths are empty, otherwise split |
| `DATA_ROOT` | `./data` |
| `DOWNLOADS_PATH`, `MOVIES_PATH`, `TV_PATH` | Empty uses the corresponding directory under `DATA_ROOT` |
| `WEB_BIND_IP` | `127.0.0.1` |
| `VPN_ENABLED` | `false` |

Seerr uses the Jellyfin account; Deluge WebUI is password-based and uses its internal admin identity. The Arr applications' logins are reconciled with the configured values. For existing Jellyfin or Deluge installations, update their actual credentials before changing the corresponding `.env` values; customized passwords are not silently reset. Never restore the `CHANGE_ME` placeholder on an existing installation.

## Storage and hardlinks

The default layout keeps downloads and library files under one dedicated data directory:

```text
jelly-stack/
├── config/                 # Persistent service configuration
├── backups/                # Protected configuration snapshots
└── data/                   # DATA_ROOT
    ├── downloads/
    │   ├── incomplete/
    │   └── complete/
    └── media/
        ├── movies/
        └── tv/
```

| Mode | Best for | Behavior |
| --- | --- | --- |
| `auto` | Most fresh installations | Shared if all three individual paths are empty; split otherwise |
| `shared` | One dedicated filesystem | Radarr/Sonarr receive a single `/data` mount |
| `split` | Separate drives or legacy layouts | Individual mounts; imports may require a full copy |

Hardlinks can prevent duplicate disk usage when seeding and library files are on the same filesystem and permissions permit linking. A shared mount does not overcome physical filesystem boundaries. Jellyfin retains read-only library mounts; Deluge only receives its download directory.

For a shared data drive:

```dotenv
STORAGE_MODE=shared
DATA_ROOT=/mnt/media-stack
DOWNLOADS_PATH=
MOVIES_PATH=
TV_PATH=
```

For independent disks:

```dotenv
STORAGE_MODE=split
DOWNLOADS_PATH=/mnt/downloads
MOVIES_PATH=/mnt/movies
TV_PATH=/mnt/tv
```

The internal paths remain `/data/downloads`, `/data/media/movies` and `/data/media/tv`; Jellyfin reads `/media/movies` and `/media/tv`. The configured directories must not overlap. Existing custom disks require directory traversal permissions for PUID/PGID. The installer does not recursively change ownership of existing media or automatically move/deduplicate it.

## Optional VPN

A VPN is **not required**. To route only Deluge through Gluetun, configure a supported provider in `.env`:

```dotenv
VPN_ENABLED=true
VPN_SERVICE_PROVIDER=protonvpn
VPN_TYPE=wireguard
VPN_SERVER_COUNTRIES=Netherlands
WIREGUARD_PRIVATE_KEY=your-provider-key
WIREGUARD_ADDRESSES=your-provider-address
```

Replace the placeholders with credentials provided by your VPN service. For OpenVPN, use `VPN_TYPE=openvpn`, `OPENVPN_USER`, `OPENVPN_PASSWORD` and `OPENVPN_PROTOCOL` instead. See the [Gluetun documentation](https://github.com/qdm12/gluetun-wiki) for provider-specific requirements.

Apply changes with `sudo bash ./deploy.sh`. To disable the VPN, set `VPN_ENABLED=false` and deploy again. Only Deluge shares Gluetun's network namespace; other services continue to use their normal network. Verify the actual egress and leak protection for your environment before relying on it.

## Day-to-day operations

| Command | Purpose |
| --- | --- |
| `sudo bash scripts/compose.sh ps` | Check container status |
| `sudo bash scripts/doctor.sh` | Inspect health, restart counts and disk usage |
| `sudo python3 scripts/check-health.py` | Check service health; optional ntfy notifications with `--notify` |
| `sudo bash scripts/compose.sh logs --tail=100 radarr` | Inspect service logs |
| `sudo bash scripts/compose.sh --profile bootstrap run --rm --no-deps bootstrap` | Reconcile application integrations |
| `sudo bash update.sh` | Update images with a configuration snapshot |
| `sudo bash scripts/backup.sh` | Create a configuration-only backup without updating images |
| `python3 scripts/schedule.py preview` | Preview optional scheduled maintenance |
| `sudo python3 scripts/remote-backup.py` | Upload a verified snapshot to an initialized Restic repository |
| `sudo bash scripts/lock-images.sh` | Resolve and save local image digest locks |
| `sudo bash restore.sh backups/snapshot-...` | Restore a selected snapshot |
| `sudo bash scripts/compose.sh stop` | Stop services without deleting configuration |

Use the Compose wrapper so the correct storage mode, VPN mode and local image lock are applied. If updating the repository itself, review merged changes first; for topology changes or newly added services, run the deploy script before relying on the image update workflow.

### Updates, backups and recovery

`update.sh` records local image IDs, pulls replacement images before downtime, stops services and creates a checksummed snapshot of `config/` and `.env`. It then restarts the stack and runs the bootstrap. A failure after the snapshot triggers an attempted rollback using saved configuration and retained images.

- Snapshots are private and contain sensitive credentials; keep them encrypted if copied off-host.
- The media library, Git checkout and external service effects are **not** restored by this mechanism.
- The Jellyfin cache is excluded. Keep a separate backup of valuable media.
- Retain the local `jelly-stack-rollback/*` image tags needed for restoration. Do not indiscriminately prune Docker images.
- Snapshots and rollback images currently require manual retention management.
- The core application and Python images are pinned by digest from a passing direct-mode integration run. Upgrade the Git checkout to obtain new tested defaults; an existing local image lock takes precedence. Gluetun and the optional add-ons also use pinned registry manifests; live VPN validation still requires credentials. Renovate configuration is included for dependency PRs when the service is installed.

## FAQ

**Do I need a paid subscription?**  
The stack does not require a VPN subscription for direct mode. External providers may have their own costs, accounts or licensing terms.

**Can I use Jelly Stack with an existing Jellyfin library?**  
Yes, point the media paths at the existing library and review ownership and configuration first. Keep your persistent configuration and backups. Importing an existing installation is not a fully automated migration.

**Why can't another device connect?**  
The default bind address is loopback. Use SSH forwarding, a private network IP, or a properly secured proxy. Check the configured bind address and firewall.

**Why are requests not starting downloads?**  
Check the indexer configuration, supported categories, selected quality/language profiles, download client connectivity and available authorized releases. Review warnings from provisioning; optional indexer failures do not stop deployment.

**Why are media files taking up twice the space?**  
Check whether Radarr/Sonarr use the shared data mount, whether the files reside on one filesystem, and whether the applications are configured to use hardlinks. Split mounts can require copies.

**Is the stack fully configured for English media?**  
Set `MEDIA_LANGUAGE=default`, choose the desired Jellyfin locale/metadata settings, and set `DEFAULT_QUALITY_PROFILE` to a native or existing Arr profile. For existing Seerr connections, change the selected profile in Seerr itself.

**Can I run it on Windows or macOS?**  
The deployment scripts target Linux and require Linux-style permissions and host utilities. Native Windows and macOS deployments are not tested.

## Testing and contributing

The [CI workflow](.github/workflows/ci.yml) checks shell syntax, ShellCheck, environment validation, Python unit tests, direct/VPN and shared/split Compose rendering, and an isolated installation using real containers. It also exercises hardlinks, healthchecks, repeated provisioning, updates, manual restoration and automatic recovery from an intentionally failed bootstrap.

A separate, manually triggered [VPN smoke test](.github/workflows/vpn-smoke.yml) requires repository secrets for WireGuard. It checks the gateway, shared namespace and egress IP; it is not a comprehensive kill-switch, IPv6 or DNS leak test.

```bash
python3 tests/test_bootstrap.py
python3 tests/test_deluge_init.py
bash tests/test-env-validation.sh
bash tests/test-env-generation.sh
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for development guidelines and [SECURITY.md](SECURITY.md) for reporting security concerns. Check [Issues](https://github.com/VitorMartinsAlves/jelly-stack/issues) for known problems and feature proposals.

## Acknowledgments

Jelly Stack integrates the independently maintained projects listed above, together with Docker Compose and the LinuxServer container images. All product names belong to their respective projects. This is an independent integration project, not an official Jellyfin or Servarr distribution.

## License

Jelly Stack is released under the [MIT License](LICENSE). The integrated applications and container images retain their respective licenses. See the [changelog](CHANGELOG.md) and [community code of conduct](CODE_OF_CONDUCT.md).

---

<div align="center">

**Build a media server you control.**

If Jelly Stack helps your homelab, consider starring the repository and sharing feedback with the maintainer.

[Back to top](#jelly-stack--self-hosted-jellyfin-media-server-with-docker-compose)

</div>

### Operational diagnostics

Run `sudo python3 scripts/operations.py ports` before deployment (also invoked automatically by deploy) and `sudo python3 scripts/operations.py report` for a read-only JSON report. It checks published ports, media filesystem free space, active indexers, download clients and the first 250 queue entries per Arr. Queue flags are indicators, not proof of a stuck torrent. It does not reveal titles, credentials or upstream response bodies. Use `sudo python3 scripts/check-health.py --diagnostics --notify` for combined state-change ntfy alerts, or `python3 scripts/schedule.py preview --diagnostics --notify` before installing the timer. Default storage warnings: less than 10 GiB free or at least 90% used. No media is deleted.

For a **fresh** assistant deployment, set `SUGGESTARR_AUTO_CONFIGURE=true` and/or `MAINTAINERR_AUTO_CONFIGURE=true` along with the corresponding `*_ENABLED=true`. The installer generates dedicated Jellyfin API keys and uses the local Seerr key; Maintainerr tests Jellyfin/Radarr/Sonarr/Seerr connections and disables download-client data deletion. No rules are created. SuggestArr receives connection settings and optionally `SUGGESTARR_TMDB_API_KEY`, but the operator must create an account, select libraries and confirm setup. Existing assistant data is not taken over. If an interrupted setup leaves a private pending marker, resolve configuration conflicts before retrying; do not delete an existing database. Keys have upstream administrative privileges, so protect the private configuration and loopback interfaces.

### Optional Recyclarr PT-BR profiles

Set `RECYCLARR_ENABLED=true` and `RECYCLARR_PTBR_ENABLED=true`, then redeploy. This creates two separate managed profiles per Arr, only from a fresh or unchanged stack-generated Recyclarr configuration. It refuses conflicting existing profile/format names rather than adopting them. Local language formats score Brazilian Portuguese +10000 and generic Portuguese +2000 (the latter may include PT-PT), with TRaSH Repack/Proper +5 and LQ -1000; minimum 1000. These are project-selected scores, not an official TRaSH PT-BR profile. Release language detection depends on metadata, not audio verification. No existing media or Seerr profile is reassigned. The schedule is paused for first review: run `sudo bash scripts/compose.sh exec -T recyclarr recyclarr sync --preview`, then `sudo bash scripts/compose.sh exec -T recyclarr recyclarr sync` only after reviewing the preview. Select the new profiles manually in the applications and enable the schedule in `config/recyclarr/settings.yml` when satisfied. Turning the flag off does not undo managed config or delete profiles.

Run `sudo python3 scripts/indexer-wizard.py` for setup guidance and sanitized inventory. Add only authorized sources in the Prowlarr UI, then run `sudo python3 scripts/indexer-wizard.py --test` for explicit upstream connection tests and classified errors (DNS, authentication, rate limit, TLS/network or challenge). `--json` returns machine-readable inventory. The scheduled health monitor with `--diagnostics` samples progress every five minutes and flags downloads that have not reduced their remaining bytes for 30 minutes; paused/queued items are tracked separately and long monitoring gaps reset the timer. It stores hashed identifiers and byte counts privately, not titles or URLs. It never restarts or deletes downloads automatically.

### Control Center (optional)

Set `DASHBOARD_ENABLED=true` and redeploy with `sudo bash deploy.sh`. Open `http://127.0.0.1:8780` locally or use SSH port forwarding. The dashboard shows HTTP readiness (including internal Recyclarr), host CPU and RAM, deduplicated filesystem capacity, aggregate Arr queues and warning counts. The host collector writes only sanitized aggregate data into `dashboard-state/`, mounted read-only into the unprivileged dashboard. No Docker socket, API keys, media paths or titles are mounted or exposed. Deploy creates an initial snapshot; run `sudo python3 scripts/check-health.py --diagnostics` for a fresh snapshot and historical stall counts, or install the existing health timer with `--diagnostics` (optionally `--notify`). Snapshots older than ten minutes are flagged stale. Same-device detection is advisory and does not guarantee hardlinks. The dashboard rejects non-loopback Host headers and cross-site requests and has no write actions. It is not an authenticated remote administration interface; do not expose it through a public reverse proxy. Run deploy before updating to this topology.

### Control Center frontend development

The dashboard uses Vue 3, TypeScript, Vite, Pinia and Tailwind CSS. Source lives in `dashboard/frontend/`. The optional dashboard is compiled by `deploy.sh` and `update.sh` using an isolated, non-root Node container pinned to its verified manifest digest; no host Node installation is necessary. The build uses `npm ci` with the committed lockfile, disables dependency lifecycle scripts, and reuses valid assets if source inputs are unchanged. The first build needs registry connectivity and sufficient temporary memory (up to 1 GiB). The existing minimal Python backend serves only generated HTML/CSS/JS and the read-only API. For frontend development with Node 24: `cd dashboard/frontend && npm ci && npm run dev`; `npm run build` performs TypeScript validation and builds production assets. `npx playwright install chromium && npm test` runs browser tests after build. The backend migration and administrative actions remain separate roadmap phases.

### Optional Control Center authentication

The backend uses FastAPI and Uvicorn; deployment installs hash-locked binary wheels inside the existing pinned Python container image, without adding Python packages to the host. The localhost read-only panel remains accessible by default. To require a separate operator password, run `sudo python3 scripts/dashboard-auth.py set-password` in an interactive terminal, set `DASHBOARD_AUTH_ENABLED=true` (with `DASHBOARD_ENABLED=true`) in `.env`, then redeploy. Passwords are stored only as salted PBKDF2-SHA256 verifiers in the root-owned `dashboard-state/auth-verifier.json` (0640, group 65534); the dashboard has read-only access. This state directory is outside configuration snapshots: after moving to a new host, set the password again. Sessions expire after 30 minutes and are revoked by password rotation or process restart. Login is globally rate-limited and logout requires CSRF protection and exact same-origin POST. If authentication is enabled but no valid verifier exists, metrics remain blocked. Access only through localhost or an SSH tunnel; the cookie is HttpOnly/SameSite=Strict, not Secure because plain loopback HTTP is supported. Do not expose through a public proxy. Administrative service mutations, logs and backup operations remain pending.

### Optional administrative restart agent (Linux)

The default dashboard is read-only. To allow restarting selected existing running services, set a separate operator password as documented above, enable `DASHBOARD_ENABLED=true`, `DASHBOARD_AUTH_ENABLED=true` and `DASHBOARD_ADMIN_ENABLED=true`, and redeploy. From a **trusted checkout** on the local rootful Docker host, manually start `sudo python3 scripts/dashboard-agent.py serve` in a terminal. Keep that terminal open while using the Administration section. Stop it with Ctrl+C; it is not installed as a persistent service. The root agent accepts only UID 65534 over a local Unix socket in the root-owned dashboard state directory; it independently rechecks the password and enabled flags, verifies the exact running container identity and shares the deploy/update/restore operation lock. The panel requires an authenticated session, CSRF token, explicit confirmation and password re-entry. It cannot execute arbitrary commands, create/remove containers or restart download clients/VPN/dashboard. The result confirms the Docker restart command, not application health. A lost response is reported as unknown; inspect service state before retrying. Audit events are stored root-only (0600) in `dashboard-state/admin-audit.jsonl`; keep this file private and archive it manually before its 8 MiB cap. No media, configuration, credentials or Docker socket are exposed to the browser. This feature is intended only for localhost or SSH tunneling, not public proxies. User-namespace/rootless Docker is not supported by the privileged agent. To disable, stop the agent, set `DASHBOARD_ADMIN_ENABLED=false` and redeploy.

### Administrative recovery (opt-in)
The local agent supports configuration backup, update and restore of a selected verified snapshot. Operations can stop the dashboard itself; accepted does not mean completed. Reconnect and inspect recovery status before retrying. The existing scripts retain their own operation lock and rollback behavior. The panel lists snapshots and safe configuration flags (read-only); credentials and media are not exposed. Persistent agent installation: `sudo python3 scripts/install-dashboard-agent.py install` only from a root-owned trusted checkout; `preview` and `remove` are available. Stop the agent only when no recovery job is running. Full application configuration editing and raw logs remain intentionally unavailable.

### Download client and log diagnostics
Run the existing health monitor with `--diagnostics` to collect Deluge/qBittorrent state counts from local APIs and recent log severity summaries. Client credentials remain on the host and requests use the configured loopback binding only, including Gluetun topology. The panel displays counts, not raw log lines, torrent names or hashes. Log severity classification is heuristic. Real-client and VPN validation remain required; do not interpret a missing response as a confirmed stall.
