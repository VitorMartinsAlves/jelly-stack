# Jelly Stack development roadmap

The project prioritizes a reproducible, secure, plug-and-play media server. Features remain opt-in unless they are required for the core stack. The maintainer may implement and merge changes without routine approval after the exact PR commit passes the relevant CI checks. This document is the durable progress tracker.

## 0 — Finish the technical completion PR

- [x] PR #13 merged; core CI, ARM64, add-on smoke test and secret scan passed.
- [x] PR #14 implements automatic Bazarr/qBittorrent setup, client selection, configuration snapshots, Restic, timers, assisted media-path migration and optional image pins.
- [x] Fix CI readiness check after a standalone backup restart (9ee3750).
- [x] Address registry retry-after errors with bounded per-image backoff and cached immutable pins; regression tests added.
- [x] Fix Restic checksum verification in CI: restored root-only directory must be entered as root. Keep 0700 permissions intact.
- [x] Verify the final PR #14 commit: lint, unit tests, AMD64, ARM64, add-on provisioning, local Restic round-trip, update/restore and forced rollback.
- [x] PR #14 merged as d4ef3a0; [main CI](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/47607514470), Pages and secret scan passed.

Evidence: [PR #14](https://github.com/VitorMartinsAlves/jelly-stack/pull/14), [registry failure](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/47605973477), [add-on failure](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/47605973467). The [4b6c7b2 add-on run](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/47606583816) passed deployment, idempotent provisioning, qBittorrent integration, standalone backup, Restic repository check and encrypted restore. Checksum verification failed because the unprivileged CI shell could not enter the root-owned restored directory. The main CI, ARM64 and secret scan passed for that SHA. The corrected commit 3ebbc40 passed [full add-on integration, encrypted Restic round-trip, checksum and rollback](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/47607015580), AMD64, ARM64 and secret scan. The PR was merged.

## 1 — Stability and security / v1.0

- [ ] Audit snapshot and restore safety, including symlinks, interrupted backups, ownership, image digest changes and topology changes. Preserve previous configuration and verify data is never removed.
- [ ] Verify the new snapshot preflight (exact manifests, private directories, safe archive paths and links) and release gates in CI.
- [ ] Test idempotent installation, existing credentials, download-client switching, split/shared storage, direct/VPN topology, all optional add-ons, update and rollback. Document unsupported migration cases.
- [ ] Complete EN/PT-BR localization while preserving stable machine-readable diagnostics. Keep docs consistent with behavior.
- [ ] Test timers, retention, Restic local round-trip and migration previews with representative fixtures.
- [ ] Review pinned image updates, vulnerability results, secret scans, dependency automation and least privilege. Fix known blocking defects.
- [ ] Validate VPN egress and kill switch with real provider credentials when available. Add controlled tests and explicitly record limitations.
- [ ] Verify release workflow requires exact main SHA and relevant checks, update changelog/README/site and publish first stable release.

## 2 — Optional services

- [x] Recyclarr optional integration merged in [PR #17](https://github.com/VitorMartinsAlves/jelly-stack/pull/17); [real preview, sync, profile preservation and rollback passed](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/47947771697).
- [x] SuggestArr/Maintainerr deployed and tested in [PR #18](https://github.com/VitorMartinsAlves/jelly-stack/pull/18); [full smoke run](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/47955151079).
- [x] Revalidated immutable SuggestArr/Maintainerr image pins in [PR #19 integration](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/47966087478).
- [ ] Assess Jellystat next, then Autobrr and Tdarr; include only compatible, maintainable, useful components.
- [ ] Evaluate Jellyfin Vue and Kometa compatibility; document rationale if omitted.
- [ ] For accepted services, add pinned images, loopback defaults, minimal privileges, healthchecks, persistence, installer options, update/rollback tests and documentation.
- [ ] Keep authorized user-supplied sources and media only; do not bundle third-party credentials or media.

## 3 — Administrative dashboard

- [ ] Design authenticated local administration with a narrow allowlisted backend, CSRF protection, session expiry and secure credential storage.
- [ ] Add configuration wizard, status metrics (CPU/RAM/disk), sanitized logs and controlled service actions.
- [ ] Add controlled backup, restore and update workflows with explicit operator confirmation for disruptive actions; no arbitrary commands or unrestricted Docker socket.
- [ ] Add UI/API tests, abuse/security tests, documentation and optional deployment.
- [ ] Publish a versioned release when integration and security checks pass.

## External validation and completion

Physical GPU transcoding, real VPN credentials, actual external ntfy delivery, remote Restic storage and third-party database/torrent migration require infrastructure or explicit operator input. Record exact blockers and do not fabricate evidence or alter a user's live homelab. Continue independent tasks while blocked.

Completion means the agreed scope has passed its applicable tests, accepted features are delivered (or omissions justified), no known blocking defects remain, and a release is published. Absolute absence of bugs is not a verifiable guarantee. Update this tracker with PR/run links as work progresses. Pause automated maintenance when these criteria are reached, or when the owner explicitly requests a pause.

## 4 — Requested automation and resume checkpoint

- [ ] Validate port preflight, queue/indexer/storage diagnostics and combined health alerts in the operations PR; test external port collision, running-stack redeploy, queue warnings and threshold boundaries. Implemented, awaiting CI.
- [x] SuggestArr: fresh opt-in dedicated Jellyfin/Seerr connection provisioning and optional TMDb key implemented; validate real startup, approval defaults and repeated deployment. Operator account/library selection remains manual. [Integration CI passed](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/47966087478). External use still requires operator validation.
- [x] Maintainerr: fresh opt-in provisioning via supported settings endpoints, connection tests and download-client deletion disabled implemented; validate real connections, preservation and retries. No rules or media mount created. [Integration CI passed](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/47966087478). External use still requires operator validation.
- [x] Recyclarr: verified TRaSH IDs and language IDs; separate opt-in 1080p/2160p profiles, conservative scores and preview-first schedule implemented. Validate real sync, idempotence and existing profile preservation in CI. [Integration CI passed](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/47966087478). External use still requires operator validation.
- [ ] Indexer setup: guided authorized-source configuration, explicit per-indexer test/status classification and redacted inventory implemented; validate external authorized providers and error handling.
- [ ] Download diagnostics: private 30-minute no-progress tracking, distinguish queueing/pauses and missing ETA from stalls implemented; validate real queue behavior and add client-specific diagnostics.
- [ ] Storage management: dashboard capacity by filesystem, hardlink feasibility, safe migration preview and explicit apply only.
- [ ] Centralized notifications: verify real delivery using operator-provided HTTPS topic, add event routing and deduplication tests; no credentials in messages.
- [ ] Public website: validate mobile/desktop, links, metadata and GitHub Pages publication. Redesign included in operations PR, awaiting validation.

Resume at the first unverified item in this section. Update README's roadmap and this tracker with exact PR/CI evidence at every merge. Do not claim release readiness until external validation and the v1.0 gates pass.

### PR #19 CI resume evidence

- [x] Previous head passed core CI, ARM64, secret scan and image manifest checks.
- [x] [Add-on failure](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/47960129285): Jellyfin 12.4 returns application keys with default `IsActive=false`; fixed discovery to verify the actual token, reject duplicates and ignore revoked keys. Added dedicated-key regression tests. Assistant provisioning, Recyclarr preview/sync, idempotence and rollback passed on b3a1b6f; [PR #19](https://github.com/VitorMartinsAlves/jelly-stack/pull/19) merged as a1b5853.

## 5 — Control Center phase 1

- [x] Validate the redesigned bilingual dashboard, loopback-only HTTP boundary, host CPU/RAM snapshot, capacity grouped by filesystem, aggregate queues and alerts. Implementation and tests included in the control center PR; no credentials or Docker socket in the container. [PR #20 integration CI](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/48211093801); physical homelab validation remains separate.
- [x] Validate snapshot collection on real host and stale/missing states; periodic updates require the existing health timer with --diagnostics. [PR #20 integration CI](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/48211093801); physical homelab validation remains separate.
- [ ] Add separately authenticated, narrowly allowlisted administrative actions with CSRF protection, explicit confirmation, audit logging and least privilege. Do not expose shell commands or unrestricted Docker access.
- [ ] Add client-specific Deluge/qBittorrent diagnosis, safe storage migration UI and notification adapters with mocked delivery tests.
- [ ] Assess Unpackerr/Jellystat and release gates after the preceding work.

Resume at the first unchecked control-center criterion. PR #19's four workflows passed on b3a1b6f; [CI](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/47966087281), [ARM64](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/47966087475), [secret scan](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/47966087356), [integration](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/47966087478). Post-merge Pages publication and external provider tests remain unverified.

## 6 — Control Center frontend migration

- [x] PR #20 merged; [CI](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/48211093742), [ARM64](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/48211093774), [secret scan](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/48211093685) and [integration](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/48211093801) passed.
- [x] Validate Vue 3, TypeScript, Vite, Pinia and Tailwind migration with committed npm lockfile, isolated Docker build, type check, real browser tests (desktop/mobile, locales, missing/stale snapshots) and full add-on integration. Initial [frontend CI](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/48213169148) passed compile/type check but Playwright lacked Ubuntu 26.04 support; runner switched to Ubuntu 24.04. The [second frontend CI](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/48213532682) passed locked install, typecheck/build and two real Chromium browser tests. Pinned the manifest digest; final head passed [frontend](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/48213782705), [core](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/48213782613), [ARM64](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/48213782511), [secret scan](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/48213782601) and [add-on/rollback](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/48213782591). PR #21 merged.
- [ ] Continue backend architecture and authenticated administrative actions as a separate security-reviewed phase; keep Docker socket outside the dashboard.

## 7 — FastAPI backend and authentication

- [x] Validate FastAPI/Uvicorn migration, exact hash-locked wheels on the pinned Alpine image, HTTP contract, asset boundary, and read-only default. [PR #22](https://github.com/VitorMartinsAlves/jelly-stack/pull/22) merged after all five workflows passed.
- [x] Validate optional single-operator password, PBKDF2 verifier permissions, login throttle, 30-minute sessions, rotation, CSRF and fail-closed behavior. [Initial HTTP tests passed](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/48215038692); Final [frontend](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/48215412238), [core](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/48215412188), [ARM64](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/48215412208), [secret scan](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/48215412428) and [integration/rollback](https://github.com/VitorMartinsAlves/jelly-stack/actions/runs/48215412535) passed.
- [ ] Add separately authorized host agent with explicit service allowlist, confirmation, lock coordination and audit logging. No Docker socket in dashboard. Restart, backup, restore and updates remain pending.
- [ ] Add download-client diagnosis, storage management and notification adapters. Validate external services and publish release only after all applicable gates pass.

## 8 — Host restart agent (administration phase 1)

- [ ] Validate opt-in host agent, separate password verification, exact container identity and restart allowlist, same deployment lock, root-only audit, bounded socket protocol, rate limit, and frontend confirmation/CSRF. Implementation and tests in restart-agent PR. Default remains read-only.
- [ ] Verify real Radarr restart changes StartedAt while disallowed services, missing session/CSRF, wrong password and absent confirmation are rejected; check audit records and rollback in CI.
- [ ] Add opt-in sanitized log viewing with bounded output and secret redaction; do not expose arbitrary shell or Docker socket.
- [ ] Add backup list/create, then explicitly confirmed update/restore through separate audited host operations with rollback. No automatic destructive actions.
- [ ] Add Deluge/qBittorrent-specific diagnosis, safe storage migration previews and notification adapters; assess Unpackerr/Jellystat, hardware/VPN/external validation and release gates.

The agent currently runs manually in a trusted Linux rootful Docker checkout; persistent systemd service and remote administration are not implemented. Do not enable or publish it by default. Resume at the first unchecked criterion.

## 9 — Administrative recovery
- [ ] Validate queued backup/update/restore, reconnect status and verified snapshot selection; service interruptions are explicit and scripts own their locks.
- [ ] Validate systemd installation from trusted root-owned checkout, read-only safe settings and recovery audit.
- [ ] Full settings editing and log diagnostics remain separate; never expose raw credentials or arbitrary shell.

## 10 — Client diagnostics
- [ ] Validate Deluge/qBittorrent local API queries, VPN topology, aggregate log summaries, privacy and dashboard rendering. Initial unit tests included. Raw log viewer, storage migration, notification adapters and end-to-end client tests remain pending.
