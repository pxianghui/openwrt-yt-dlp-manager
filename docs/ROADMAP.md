# Development roadmap

This roadmap is a delivery checklist, not a claim that the listed features are already implemented.

## Phase 0 — repository and packaging foundation
- [x] Create an independent repository and first commit.
- [x] Add package metadata, default UCI configuration, and initial LuCI menu/ACL declarations.
- [ ] Validate menu schema and ACL behavior on supported LuCI/rpcd versions.
- [ ] Add reproducible SDK builds and package artifact publication.

## Phase 1 — runtime and task engine
- [ ] Verify yt-dlp package availability and dependency closure for each target feed.
- [ ] Implement a persistent task supervisor with bounded concurrency and restart recovery.
- [ ] Persist task state and bounded logs under a configurable persistent state directory.
- [ ] Launch yt-dlp with an argv array (never shell-concatenated input).
- [ ] Parse progress safely and handle cancellation, exit status, and stale PID recovery.
- [ ] Add unit tests for URL validation, option allowlists, path confinement, and state transitions.

## Phase 2 — LuCI interface
- [ ] Overview, task submission, progress, task details, and history.
- [ ] Download file listing and safe delete operations.
- [ ] Settings for destination, concurrency, proxy, format, subtitles, and thumbnails.
- [ ] Chinese and English translations.

## Phase 3 — hardening and compatibility
- [ ] Verify rpcd ACLs using non-root sessions.
- [ ] Test low-storage and low-memory behavior.
- [ ] Test IPQ60xx / aarch64_cortex-a53 on ImmortalWrt 24.10-derived and 25.12-derived SDKs where available.
- [ ] Test a legacy opkg-based target and document unsupported combinations.
- [ ] Release signed/checksummed IPKs with install and upgrade notes.

## Release gate
No release will be described as installable until the package builds, the RPC methods are exercised, and a real device test confirms that downloads survive closing the browser and restarting the LuCI page.
