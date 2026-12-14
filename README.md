# OpenWrt yt-dlp Manager

A standalone LuCI application for managing yt-dlp downloads on OpenWrt and ImmortalWrt.

> **Development status (r8 in progress):** the r7 package installed on a JDCloud RE-SS-01 running ImmortalWrt SNAPSHOT r0-c2c5ad6. On that device, a YouTube VOD HLS download completed without FFmpeg (270.58 MiB; yt-dlp exit code 0); full-file playback and integrity have not yet been confirmed. The r8 branch now integrates the tested YouTube request profile into the worker, adds general multi-site retry settings, storage preflight checks, incremental logs, runtime diagnostics, and safer file listing. The final source-validation workflow passed (34 Python tests plus JS/JSON/shell checks); the target-IPK SDK build and device acceptance are still pending. Do not treat this development branch as a production release.

## Current implementation

- Procd-supervised manager service and independent download workers.
- SQLite task metadata stored persistently under /etc/yt-dlp-manager.
- rpcd executable plugin with a narrow ubus method allowlist.
- URL, format, proxy, queue-size, task-concurrency, and HLS/DASH fragment-concurrency validation.
- yt-dlp launched with an argv array, never through a shell command string.
- Namespaced YouTube player-client profile; unrelated site extractors remain yt-dlp-managed.
- Generic socket timeout, retry/backoff, and configurable fragment concurrency.
- Optional QuickJS integration that does not disable other yt-dlp JavaScript runtimes.
- Generic Netscape cookie jar with strict permissions and legacy YouTube-cookie filename fallback.
- Bounded task logs with incremental offsets, authentication-header redaction, free-space checks, and mounted-storage/write preflight checks.
- LuCI dashboard for adding tasks, progress, live task logs, runtime/storage status, settings, and completed-file listing/deletion.
- Backend unit tests and GitHub Actions source validation.
- r7 real-device installation and one complete YouTube VOD HLS download on JDCloud RE-SS-01.

## Remaining r8 acceptance work

- Run Python unit tests, LuCI JavaScript syntax validation, and package build CI on the r8 branch.
- Install the r8 IPKs on the JDCloud RE-SS-01 and verify the LuCI page, UCI settings persistence, storage preflight, live logs, cancellation, and resume.
- Verify the completed 270.58 MiB sample plays from start to finish with correct duration, A/V sync, and seeking.
- Confirm cookie redaction, root ownership/mode checks, and rpcd ACL behavior on-device.
- File transfer is intentionally handled outside this plugin: keep completed media on the router's mounted storage and access it through an administrator-configured Samba4 share or WebDAV service.
- Keep FFmpeg optional. Test its merge/audio-extraction path only on a target where a compatible package is available.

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

The worker passes youtube:player_client=web_safari in the YouTube extractor-argument namespace. This does not change unrelated site extractors. For YouTube URLs without FFmpeg, native HLS is selected based on the successful device test. The application does not force native HLS for unrelated sites or live streams. For another website, if a download fails specifically because the HLS downloader cannot find FFmpeg, the worker retries once with the native HLS downloader. Live HLS or advanced manifest features may still be unsupported by the native downloader.

### Optional website cookies

For sites that require login or authentication, an administrator may supply a Netscape-format cookie file manually. Upload it with SCP/WinSCP to:

    /etc/yt-dlp-manager/cookies.txt

Then restrict its permissions:

    chmod 600 /etc/yt-dlp-manager/cookies.txt

The worker validates the file type, Netscape header, 4 MiB maximum size, restrictive permissions, and root ownership when running as root. For migration, youtube-cookies.txt remains a fallback when cookies.txt is absent. Browser-wide exports may include credentials for many sites; review the export carefully and never commit or share it. Cookie contents and authentication header values are redacted from task logs.

## Install packages

The reference workflow builds two IPKs:

1. luci-app-yt-dlp-manager_0.2.0-r8_all.ipk — architecture-independent LuCI application and backend.
2. qjs-runtime_2026.06.04-r1_aarch64_cortex-a53.ipk — optional target-specific QuickJS runtime; requires a compatible libatomic package.

yt-dlp is installed separately. The LuCI package declares Python runtime dependencies, which are resolved from the router's configured feeds. Cookies are per-router credentials and are never part of an IPK. FFmpeg/ffprobe remain optional packages.

The LuCI application package uses architecture all and is portable across compatible OpenWrt/ImmortalWrt systems. The QuickJS binary is not universal across all aarch64 devices: verify opkg print-architecture, libc/ABI family, libatomic availability, and feed compatibility before installing it on another router. The reference build uses the official OpenWrt 24.10.5 qualcommax/ipq807x SDK as the aarch64_cortex-a53 ABI baseline.

## Build

Copy this repository into an OpenWrt build tree as a package directory, select luci-app-yt-dlp-manager in menuconfig, and build it. Install a compatible yt-dlp executable separately before creating tasks.

GitHub Actions validates Python unit tests, JSON/shell metadata, and LuCI JavaScript syntax. The package build workflow produces the LuCI and QuickJS IPKs; a successful CI build does not prove compatibility with every vendor snapshot or feed.

## License

GPL-2.0-only.
