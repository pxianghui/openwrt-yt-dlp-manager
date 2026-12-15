# OpenWrt yt-dlp Manager

A standalone LuCI application for managing yt-dlp downloads on OpenWrt and ImmortalWrt.

> **Development status (R10 installed; R11 YouTube authentication fix under build and device acceptance):** R10 package `0.2.0-r10` and optional `qjs-runtime 2026.06.04-r1` passed the OpenWrt 24.10.5 `aarch64_cortex-a53` SDK build and R10 has been installed on the JDCloud RE-SS-01 running ImmortalWRT SNAPSHOT. R11 changes YouTube player-client selection when a Netscape cookie jar is present; its source-validation workflow has passed, while the updated SDK package build and device retest are pending. Full LuCI acceptance (page-driven download, live progress/logs, cancellation/resume, settings persistence, storage and ACL behavior) is still in progress. A previous r7 command-line YouTube VOD HLS download completed without FFmpeg (270.58 MiB; yt-dlp exit code 0), but full-file playback and A/V integrity have not yet been confirmed. This development branch is not a production release.

## Current implementation

- Procd-supervised manager service and independent download workers.
- SQLite task metadata stored persistently under /etc/yt-dlp-manager.
- rpcd executable plugin with a narrow ubus method allowlist.
- URL, format, proxy, queue-size, task-concurrency, and HLS/DASH fragment-concurrency validation.
- yt-dlp launched with an argv array, never through a shell command string.
- With an administrator-supplied cookie jar, let yt-dlp automatically select authentication-aware YouTube player clients; without cookies, retain the tested `web_safari` profile and native-HLS fallback for YouTube on routers without FFmpeg.
- Generic socket timeout, retry/backoff, and configurable fragment concurrency.
- Optional QuickJS integration that does not disable other yt-dlp JavaScript runtimes.
- Generic Netscape cookie jar with strict permissions and legacy YouTube-cookie filename fallback.
- Bounded task logs with incremental offsets, authentication-header redaction, free-space checks, and mounted-storage/write preflight checks.
- LuCI dashboard for adding tasks, live progress and logs, router/process CPU and memory reporting, runtime/storage status, settings, and completed-file listing/deletion.
- Backend unit tests and GitHub Actions source validation.
- r7 real-device installation and one complete YouTube VOD HLS command-line download on JDCloud RE-SS-01; R10 package installation has since been reported by the maintainer.

## R11 regression and device acceptance work

- R10 `0.2.0-r10` is installed on RE-SS-01. R11 cookie-aware YouTube client selection is committed; source validation passed and the new versioned IPK build is pending.
- Verify the installed package versions and runtime dependencies, then compare the LuCI environment panel with direct SSH and ubus status results.
- Verify the configured download directory is an existing writable mount under /mnt or /media; do not write media to flash overlay.
- Run a short video download through LuCI and verify task-state updates, percent, speed, ETA, task logs, router/process CPU and memory reporting.
- Close and reopen the browser during a download to confirm the backend worker continues independently.
- Verify cancellation, preservation of yt-dlp resume sidecars, and a subsequent resume attempt using a disposable test URL.
- Verify task/fragment concurrency, proxy and download-directory settings persist across page reloads.
- Verify temporary .part/.ytdl files are hidden and cannot be deleted through the completed-file API.
- Verify Cookie ownership/mode, log redaction, and rpcd ACL behavior on the device.
- Complete full-file duration, playback, seeking and A/V sync checks on the previous 270.58 MiB sample.
- Test at least one non-YouTube site through the LuCI page. Site-specific extractor/network failures must be distinguished from plugin failures.
- Follow the detailed procedure in [R11 device acceptance checklist](docs/R10_DEVICE_ACCEPTANCE.md).
- File transfer remains outside this plugin: use an administrator-configured Samba4 share or WebDAV service on the same mounted storage.
- Keep FFmpeg optional. Test split-stream merge and audio extraction only after a compatible FFmpeg/ffprobe package is available.

## Accessing completed downloads

The plugin manages downloads on the router and lists/deletes completed files. It intentionally does not implement HTTP streaming or browser-to-PC file downloads. Transfer completed media using an existing Samba4 network share or WebDAV service that points to the same mounted storage directory. Configure share permissions and authentication in the respective Samba4/WebDAV service; this plugin does not change those services.

## Security principles

1. The LuCI page never launches yt-dlp directly.
2. Closing the browser does not stop the manager or its workers.
3. URLs and options are validated and passed as separate argv elements.
4. No arbitrary yt-dlp arguments or shell commands are accepted.
5. Media output is restricted to an existing mounted directory under /mnt or /media; the service will not silently write media to flash overlay.
6. Cookie files are explicitly supplied by the administrator, stored with restrictive permissions, and never displayed or logged.
7. Task count, concurrency, and log size are bounded.
8. Temporary .part/.ytdl resume data is hidden from the completed-file list and cannot be deleted through the file API.

## Runtime dependencies

The router must provide compatible python3-light, python3-sqlite3, python3-urllib, python3-uuid, python3-requests, and python3-urllib3 packages from its configured feeds. Install a compatible yt-dlp executable separately and ensure it is available in PATH; it is deliberately not bundled because availability varies across firmware vendors and feed snapshots.

FFmpeg and ffprobe are optional. They enable merging separate adaptive video/audio streams, audio extraction/conversion, and some HLS workflows. Without them, the worker requests a single muxed audio+video format and provides an actionable error when a site exposes only separate streams.

For YouTube, the official zipimport yt-dlp executable bundles the EJS challenge scripts but needs a supported external JavaScript runtime. The reference build workflow produces a separate qjs-runtime IPK for the aarch64_cortex-a53 musl ABI baseline. When /usr/bin/qjs is present, the worker adds --js-runtimes quickjs without disabling other yt-dlp JavaScript runtimes.

When a Netscape cookie file is present, the worker passes it with --cookies and leaves youtube:player_client unspecified so yt-dlp can choose its authentication-aware clients. Without a cookie file, it retains youtube:player_client=web_safari as the tested no-FFmpeg HLS compatibility profile. For YouTube URLs without FFmpeg, native HLS remains enabled based on the previous successful device test. The application does not force native HLS for unrelated sites or live streams. For another website, if a download fails specifically because the HLS downloader cannot find FFmpeg, the worker retries once with the native HLS downloader. Live HLS or advanced manifest features may still be unsupported by the native downloader.

### Optional website cookies

For sites that require login or authentication, an administrator may supply a Netscape-format cookie file manually. Upload it with SCP/WinSCP to:

    /etc/yt-dlp-manager/cookies.txt

Then restrict its permissions:

    chmod 600 /etc/yt-dlp-manager/cookies.txt

The worker validates the file type, Netscape header, 4 MiB maximum size, restrictive permissions, and root ownership when running as root. A successful safety check proves only file format and permissions, not that the YouTube login session is current or accepted. For YouTube anti-bot prompts, export a fresh Netscape cookie file from a browser session that can play the target video; for troubleshooting, test it with yt-dlp directly before retrying the LuCI task. For migration, youtube-cookies.txt remains a fallback when cookies.txt is absent. Browser-wide exports may include credentials for many sites; review the export carefully and never commit or share it. Cookie contents and authentication header values are redacted from task logs.

## Install packages

The reference workflow builds two IPKs:

1. luci-app-yt-dlp-manager_0.2.0-r11_all.ipk — architecture-independent LuCI application and backend.
2. qjs-runtime_2026.06.04-r1_aarch64_cortex-a53.ipk — optional target-specific QuickJS runtime; requires a compatible libatomic package.

yt-dlp is installed separately. The LuCI package declares Python runtime dependencies, which are resolved from the router's configured feeds. Cookies are per-router credentials and are never part of an IPK. FFmpeg/ffprobe remain optional packages.

The LuCI application package uses architecture all and is portable across compatible OpenWrt/ImmortalWrt systems. The QuickJS binary is not universal across all aarch64 devices: verify opkg print-architecture, libc/ABI family, libatomic availability, and feed compatibility before installing it on another router. The reference build uses the official OpenWrt 24.10.5 qualcommax/ipq807x SDK as the aarch64_cortex-a53 ABI baseline.

## Build

Copy this repository into an OpenWrt build tree as a package directory, select luci-app-yt-dlp-manager in menuconfig, and build it. Install a compatible yt-dlp executable separately before creating tasks.

GitHub Actions validates Python unit tests, JSON/shell metadata, and LuCI JavaScript syntax. The R10 source-validation run passed 41 Python tests and the R10 package-build run produced the LuCI and QuickJS IPKs. The R11 source-validation run also passes after the YouTube cookie-aware player-client change; its versioned SDK build is in progress. A successful CI build does not prove that all device-side behavior or compatibility with every vendor snapshot/feed has passed.

## License

GPL-2.0-only.
