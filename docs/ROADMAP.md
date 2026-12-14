# Development roadmap

## Phase 0 — repository and packaging
- [x] Create an independent repository and package skeleton.
- [x] Add UCI defaults, rpcd ACL, and LuCI menu metadata.
- [x] Add source validation workflow.
- [x] Produce a successful reference IPK with the official OpenWrt 24.10.5 qualcommax/ipq807x SDK (aarch64_cortex-a53 ABI baseline).
- [x] Verify r4 package metadata, dependencies, and install scripts on a JDCloud RE-SS-01 using its configured ImmortalWrt feeds.

## Phase 1 — backend task engine
- [x] Add a procd-supervised manager service.
- [x] Add a separate yt-dlp worker process.
- [x] Persist task metadata in SQLite outside /tmp.
- [x] Add rpcd executable plugin and method allowlist.
- [x] Use explicit rpcd ubus argument types.
- [x] Prevent a fast worker from completing before its PID registration is visible to the manager.
- [x] Validate URL, format, proxy, concurrency, and queue limits.
- [x] Bound task logs and check free storage before downloading.
- [x] Add a fake yt-dlp executable integration test for progress parsing and task completion.
- [x] Smoke-test manager startup, ubus method registration, and `ytdlp status` on JDCloud RE-SS-01.
- [ ] Verify cancellation and restart/resume behavior on a router.
- [ ] Verify real yt-dlp downloads and progress reporting on a router.

## Phase 2 — LuCI interface
- [x] Task creation for videos and playlists.
- [x] Live progress, speed, size, ETA, and logs.
- [x] Cancel tasks and remove finished task history.
- [x] List downloaded files and safely delete files.
- [x] Settings for storage, concurrency, and proxy.
- [ ] Verify the LuCI page and its operations in a real RE-SS-01 browser session.
- [ ] Download files through an authenticated, permission-checked endpoint.
- [ ] Add cookie upload with restrictive permissions.
- [ ] Add richer format selection and subtitle language controls.
- [ ] Add Chinese and English translation catalogs.

## Phase 3 — security and compatibility
- [ ] Verify rpcd ACL behavior with non-root LuCI sessions.
- [ ] Verify mounted-storage detection and path confinement on-device.
- [ ] Test low-memory and low-storage behavior.
- [ ] Build against the target ImmortalWrt/OpenWrt IPQ60xx SDK.
- [x] Install r4 on JDCloud RE-SS-01 and confirm package dependencies, manager process, and ubus status response.
- [ ] Complete on-device tests for actual downloads, cancellation, restart/resume, and storage safety.
- [ ] Publish checksummed IPKs with install and upgrade notes.

## Real-device test record

### JDCloud RE-SS-01 — 2026-12-14

- Firmware: ImmortalWRT SNAPSHOT, revision `r0-c2c5ad6`.
- Target / architecture: `qualcommax/ipq60xx` / `aarch64_cortex-a53`.
- Kernel: `6.18.60`.
- Package: `luci-app-yt-dlp-manager 0.2.0-r4`.
- Result: opkg reports `install user installed`; Python 3.11.16 and declared Python modules are installed; `/etc/init.d/yt-dlp-manager status` reports `running`; manager process is present; ubus registers all expected methods; `ubus call ytdlp status '{}'` returns `ok: true`.
- Expected at this stage: yt-dlp and FFmpeg are not installed, and task counts are zero.
- Not yet tested: LuCI browser rendering, ACL with non-root users, actual download, progress, cancellation, storage confinement, and restart/resume.

## Release gate

No release will be described as production-ready until SDK builds pass, RPC methods are tested, and a real device confirms background execution, actual downloads, cancellation, storage safety, and recovery after restart.
