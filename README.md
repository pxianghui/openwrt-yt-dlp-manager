# OpenWrt yt-dlp Manager

A standalone LuCI application for managing yt-dlp downloads on OpenWrt and ImmortalWrt.

> **Development status:** the backend foundation and first LuCI dashboard are implemented, and a reference IPK has passed the official OpenWrt 24.10.5 `aarch64_cortex-a53` SDK build. Real-router installation, RPC/ACL behavior, cancellation, recovery, and download validation are still pending. This is not a production release.

## Current implementation

- Procd-supervised manager service and independent download workers.
- SQLite task metadata stored persistently under `/etc/yt-dlp-manager`.
- rpcd executable plugin with a narrow ubus method allowlist.
- URL, format, proxy, queue-size, and concurrency validation.
- yt-dlp launched with an argv array, never through a shell command string.
- Optional FFmpeg check for audio extraction.
- Bounded task logs, free-space checks, and mounted-storage guard.
- LuCI dashboard for adding tasks, progress, task logs, settings, and file listing/deletion.
- Backend unit tests and GitHub Actions source validation.

## Planned features

- Download-file retrieval through a permission-checked endpoint.
- User-supplied cookie upload with restrictive permissions.
- More detailed playlist and format selection.
- Chinese and English translation catalogs.
- Real-device testing on IPQ60xx / `aarch64_cortex-a53` routers.

## Security principles

1. The LuCI page never launches yt-dlp directly.
2. Closing the browser does not stop the manager or its workers.
3. URLs and options are validated and passed as separate argv elements.
4. No arbitrary yt-dlp arguments or shell commands are accepted.
5. Media output is restricted to an existing mounted directory under `/mnt` or `/media`; the service will not silently write media to flash overlay.
6. Cookies will be explicitly supplied by the administrator; browser cookies and account credentials are never collected.
7. Task count, concurrency, and log size are bounded.

## Runtime dependencies

The router must provide compatible `python3-light` and `python3-sqlite3` packages from its configured feeds. Install `yt-dlp` separately and ensure its executable is available in `PATH`; it is deliberately not a hard package dependency because availability varies across firmware vendors and feed snapshots. FFmpeg is optional and needed for audio extraction. Vendor firmware feeds may differ from upstream and must provide compatible packages.

The SDK workflow intentionally builds only this LuCI application IPK. It does not compile yt-dlp or its full runtime dependency tree: doing so pulled unrelated native dependencies (including glib2) into the cross-build and failed due to host/target libc header contamination. Runtime dependencies are declared in the package metadata and must be installed from the router's matching feed.

## Build

Copy this repository into an OpenWrt build tree as a package directory, select `luci-app-yt-dlp-manager` in menuconfig, and build it. The package requires `python3-light` and `python3-sqlite3` from the selected feed. Install a compatible `yt-dlp` executable separately before creating download tasks.

GitHub Actions builds a reference IPK against the official OpenWrt 24.10.5 qualcommax/ipq807x SDK, which uses the `aarch64_cortex-a53` package architecture. This is an architecture/ABI baseline, not a guarantee of binary compatibility with every ImmortalWrt vendor snapshot. The IPK build does not prove that all runtime dependencies are available on a particular router.

## License

GPL-2.0-only.
