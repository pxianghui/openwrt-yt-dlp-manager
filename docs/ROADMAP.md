# Development roadmap

## Phase 0 — repository and packaging
- [x] Create an independent repository and package skeleton.
- [x] Add UCI defaults, rpcd ACL, and LuCI menu metadata.
- [x] Add source validation workflow.
- [ ] Validate package build against OpenWrt SDKs.

## Phase 1 — backend task engine
- [x] Add a procd-supervised manager service.
- [x] Add a separate yt-dlp worker process.
- [x] Persist task metadata in SQLite outside /tmp.
- [x] Add rpcd executable plugin and method allowlist.
- [x] Validate URL, format, proxy, concurrency, and queue limits.
- [x] Bound task logs and check free storage before downloading.
- [ ] Add integration tests with a fake yt-dlp executable.
- [ ] Verify cancellation and restart/resume behavior on a router.

## Phase 2 — LuCI interface
- [ ] Task creation for videos and playlists.
- [ ] Live progress, speed, size, ETA, and logs.
- [ ] Cancel tasks and remove finished task history.
- [ ] Download file list and safe delete/download actions.
- [ ] Settings for storage, concurrency, proxy, formats, subtitles, and thumbnails.
- [ ] Chinese and English translations.

## Phase 3 — security and compatibility
- [ ] Verify rpcd ACL behavior with non-root LuCI sessions.
- [ ] Verify mounted-storage detection and path confinement.
- [ ] Test low-memory and low-storage behavior.
- [ ] Build against ImmortalWrt/OpenWrt IPQ60xx SDKs.
- [ ] Test on RE-SS-01 / JDCloud IPQ60xx hardware.
- [ ] Publish checksummed IPKs with install and upgrade notes.

## Release gate

No release will be described as production-ready until SDK builds pass, RPC methods are tested, and a real device confirms background execution, cancellation, storage safety, and recovery after restart.
