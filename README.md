# OpenWrt yt-dlp Manager

A standalone LuCI application for managing yt-dlp downloads on OpenWrt and ImmortalWrt.

> **Development status:** the backend task-engine foundation is under development. The full LuCI task interface and device validation are not yet complete. Do not install this development version on a production router.

## Current implementation

- Procd-supervised manager service and independent download workers.
- SQLite task metadata stored persistently under `/etc/yt-dlp-manager`.
- rpcd executable plugin with a narrow ubus method allowlist.
- URL, format, proxy, queue-size, and concurrency validation.
- yt-dlp launched with an argv array, never through a shell command string.
- Optional FFmpeg check for audio extraction.
- Bounded task logs and free-space checks.
- OpenWrt package recipe and backend validation tests.

## Planned features

- LuCI task creation, live progress, cancellation, and history.
- File listing and safe file deletion.
- User-supplied cookie upload with restrictive permissions.
- Chinese and English interface.
- IPQ60xx / aarch64_cortex-a53 SDK builds and real-device testing.

## Security principles

1. The LuCI page never launches yt-dlp directly.
2. Closing the browser does not stop the manager or its workers.
3. URLs and options are validated and passed as separate argv elements.
4. No arbitrary yt-dlp arguments or shell commands are accepted.
5. Media output should use a mounted storage path, not RAM-backed `/tmp` or internal flash.
6. Cookies will be explicitly supplied by the administrator; browser cookies and account credentials are never collected.
7. Task count, concurrency, and log size are bounded.

## Runtime dependencies

The package uses the target distribution's yt-dlp package and Python runtime rather than bundling a second Python interpreter. FFmpeg is optional and needed for audio extraction. Vendor firmware feeds may differ from upstream and must provide compatible packages.

## Build

Copy this repository into an OpenWrt build tree as a package directory, select `luci-app-yt-dlp-manager` in menuconfig, and build it. The package requires `yt-dlp`, `python3-light`, and `python3-sqlite3` from the selected feed.

## License

GPL-2.0-only.
