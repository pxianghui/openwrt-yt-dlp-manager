# Development roadmap

## Phase 0 — repository and packaging
- [x] Create an independent repository and package skeleton.
- [x] Add UCI defaults, rpcd ACL, and LuCI menu metadata.
- [x] Add source validation workflow.
- [x] Produce a successful reference IPK with the official OpenWrt 24.10.5 qualcommax/ipq807x SDK (aarch64_cortex-a53 ABI baseline).
- [ ] Verify the final package metadata and install scripts on a router with its own package feeds.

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
- [ ] Verify cancellation and restart/resume behavior on a router.

## Phase 2 — LuCI interface
- [x] Task creation for videos and playlists.
- [x] Live progress, speed, size, ETA, and logs.
- [x] Cancel tasks and remove finished task history.
- [x] List downloaded files and safely delete files.
- [x] Settings for storage, concurrency, and proxy.
- [ ] Download files through an authenticated, permission-checked endpoint.
- [ ] Add cookie upload with restrictive permissions.
- [ ] Add richer format selection and subtitle language controls.
- [ ] Add Chinese and English translation catalogs.

## Phase 3 — security and compatibility
- [ ] Verify rpcd ACL behavior with non-root LuCI sessions.
- [ ] Verify mounted-storage detection and path confinement on-device.
- [ ] Test low-memory and low-storage behavior.
- [ ] Build against the target ImmortalWrt/OpenWrt IPQ60xx SDK.
- [ ] Test on RE-SS-01 / JDCloud IPQ60xx hardware.
- [ ] Publish checksummed IPKs with install and upgrade notes.

## Release gate

No release will be described as production-ready until SDK builds pass, RPC methods are tested, and a real device confirms background execution, cancellation, storage safety, and recovery after restart.
