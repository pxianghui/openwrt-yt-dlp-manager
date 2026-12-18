# OpenWrt yt-dlp Manager

A standalone LuCI application for managing yt-dlp downloads on OpenWrt and ImmortalWrt.

> **Device-tested baseline:** R15 has been installed and tested on the router, including the corrected WebDAV collection URL. R16 is a narrowly scoped follow-up for live task-log refresh: it replaces the log modal's dependency on LuCI's shared poll scheduler with a dedicated non-overlapping refresh loop, drains all log chunks before stopping on terminal tasks, and writes the final log line before publishing the terminal state. See [R16 release scope](docs/R16_SCOPE.md).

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
- Bounded task logs with incremental byte offsets, independent live refresh, terminal-output draining, authentication-header redaction, free-space checks, and mounted-storage/write preflight checks.
- LuCI dashboard for adding and managing download tasks, live progress/speed/ETA and logs, runtime/storage status, and settings. Media-file listing and deletion are intentionally not provided in LuCI.
- Backend unit tests and GitHub Actions source validation.
- r7 real-device installation and one complete YouTube VOD HLS command-line download on JDCloud RE-SS-01; R11 is now installed and a YouTube LuCI download plus live speed refresh have passed device acceptance after refreshing the cookie jar.

## R11 regression and device acceptance work

- R11 `0.2.0-r11` is installed on RE-SS-01. The R11 source-validation workflow and versioned SDK/IPK build passed.
- Device acceptance passed for a YouTube video download initiated through LuCI and real-time download-speed updates. The first retest exposed an expired/invalid YouTube cookie session (`LOGIN_REQUIRED`); after the administrator re-exported a fresh Netscape cookie jar, the same workflow downloaded successfully.
- This confirms that the plugin reads and passes the generic cookie jar and that yt-dlp accepts the refreshed YouTube session. It does not yet confirm compatibility with non-YouTube sites.
- Verify the installed package versions and runtime dependencies, then compare the LuCI environment panel with direct SSH and ubus status results.
- Verify the configured download directory is an existing writable mount under /mnt or /media; do not write media to flash overlay.
- Run a short video download through LuCI and verify task-state updates, percent, speed, ETA, and task logs.
- Close and reopen the browser during a download to confirm the backend worker continues independently.
- Verify cancellation, preservation of yt-dlp resume sidecars, and a subsequent resume attempt using a disposable test URL.
- Verify task/fragment concurrency, proxy and download-directory settings persist across page reloads.
- Verify temporary .part/.ytdl files are hidden and cannot be deleted through the completed-file API.
- Verify Cookie ownership/mode, log redaction, and rpcd ACL behavior on the device.
- Complete full-file duration, playback, seeking and A/V sync checks on the previous 270.58 MiB sample.
- Test at least one non-YouTube site through the LuCI page. The worker passes the same generic Netscape cookie jar to yt-dlp for all sites; the file can contain cookies for multiple domains, but each site's own valid cookies must be present. A YouTube-only export does not authenticate other sites. Site-specific extractor/network failures must be distinguished from plugin failures.
- Follow the detailed procedure in [R11 device acceptance checklist](docs/R10_DEVICE_ACCEPTANCE.md).
- R14 makes completed task titles open the WebDAV download-directory collection, while non-completed task titles open their logs. R15 separates the router filesystem path from the WebDAV URI alias (for example, `/mnt/usb/yt-dlp` -> `/yt-dlp/`) and lets the administrator configure that alias. R16 restores reliable live log refresh and ensures terminal task status is not shown before the worker's final log line is written. R17 removes the LuCI completed-file browser, file-list polling, and file-deletion controls; downloads remain on disk and are accessed externally through Samba4/WebDAV.
- Keep FFmpeg/ffprobe as separate optional packages. They are built and installed independently of the LuCI application; R12 must not bundle them or change their separate build workflow.

## Accessing completed downloads

Completed task titles open the WebDAV collection for the configured download directory. The router filesystem path and the WebDAV URI path are separate namespaces. For example, the filesystem directory `/mnt/usb/yt-dlp` may be published by the WebDAV service as `/yt-dlp/`; the resulting URL is `http://192.168.6.1:6086/yt-dlp/`, not `.../mnt/usb/yt-dlp/`.

In LuCI, configure the WebDAV port and **WebDAV 目录访问路径**. Leave the path empty to use the final component of the download directory automatically (so `/mnt/usb/yt-dlp` maps to `/yt-dlp/`), or enter the exact URI alias published by the WebDAV server, such as `/shared/media/`. Do not enter the router filesystem path in this field. The host is derived from the router's LAN IPv4 address. The manager probes the exact collection URI with PROPFIND before generating completed-task links.

The manager does not install, start, or configure the WebDAV daemon, and it does not embed credentials in URLs. Configure WebDAV authentication and firewall access in the daemon itself. Completed task titles open the directory listing; queued, running, failed and cancelled task titles open their logs. The explicit **日志** button remains available for every task.

## Security principles

1. The LuCI page never launches yt-dlp directly.
2. Closing the browser does not stop the manager or its workers.
3. URLs and options are validated and passed as separate argv elements.
4. No arbitrary yt-dlp arguments or shell commands are accepted.
5. Media output is restricted to an existing mounted directory under /mnt or /media; the service will not silently write media to flash overlay.
6. Cookie files are explicitly supplied by the administrator, stored with restrictive permissions, and never displayed or logged.
7. Task count, concurrency, and log size are bounded.
8. LuCI does not enumerate or delete downloaded media files. Completed files remain in the configured storage directory and are accessed through the user's Samba4/WebDAV services.

## Runtime dependencies

The router must provide compatible python3-light, python3-sqlite3, python3-urllib, python3-uuid, python3-requests, and python3-urllib3 packages from its configured feeds. Install a compatible yt-dlp executable separately and ensure it is available in PATH; it is deliberately not bundled because availability varies across firmware vendors and feed snapshots.

FFmpeg and ffprobe are optional. They enable merging separate adaptive video/audio streams, audio extraction/conversion, and some HLS workflows. Without them, the worker requests a single muxed audio+video format and provides an actionable error when a site exposes only separate streams.

For YouTube, the official zipimport yt-dlp executable bundles the EJS challenge scripts but needs a supported external JavaScript runtime. The build matrix produces a separate qjs-runtime package for each selected target SDK. QuickJS is a native executable and must be built for the exact target ABI; it is not a universal binary. When /usr/bin/qjs is present, the worker adds --js-runtimes quickjs without disabling other yt-dlp JavaScript runtimes.

When a Netscape cookie file is present, the worker passes it with --cookies and leaves youtube:player_client unspecified so yt-dlp can choose its authentication-aware clients. Without a cookie file, it retains youtube:player_client=web_safari as the tested no-FFmpeg HLS compatibility profile. For YouTube URLs without FFmpeg, native HLS remains enabled based on the previous successful device test. The application does not force native HLS for unrelated sites or live streams. For another website, if a download fails specifically because the HLS downloader cannot find FFmpeg, the worker retries once with the native HLS downloader. Live HLS or advanced manifest features may still be unsupported by the native downloader.

### Optional website cookies

For sites that require login or authentication, an administrator may supply a Netscape-format cookie file manually. Upload it with SCP/WinSCP to:

    /etc/yt-dlp-manager/cookies.txt

Then restrict its permissions:

    chmod 600 /etc/yt-dlp-manager/cookies.txt

The worker validates the file type, Netscape header, 4 MiB maximum size, restrictive permissions, and root ownership when running as root. The same `/etc/yt-dlp-manager/cookies.txt` file is passed to yt-dlp for every supported website, not only YouTube. A Netscape cookie jar can contain entries for multiple domains; yt-dlp applies matching cookies to the corresponding site. Therefore, one file can serve multiple websites if it contains each site's own current, valid cookies and the site supports cookie-based authentication. A YouTube-only export does not provide login credentials for other sites. If combining exports, retain exactly one Netscape header and append the cookie records; do not expose the file because it contains account credentials. A successful safety check proves only file format and permissions, not that any site's session is current or accepted. For YouTube anti-bot prompts, export a fresh Netscape cookie file from a browser session that can play the target video; for another site, export cookies from a session that can access that site's content. Test with yt-dlp directly before retrying the LuCI task. For migration, `youtube-cookies.txt` remains a fallback when `cookies.txt` is absent. Browser-wide exports may include credentials for many sites; review the export carefully and never commit or share it. Cookie contents and authentication header values are redacted from task logs.

## Install packages

R11 remains the installed baseline. The R16 release build matrix produces native packages from each matching SDK:

- OpenWrt 23.05.6 and 24.10.6: IPK.
- OpenWrt 25.12.6: APK.
- The LuCI package is architecture-independent (`all` / `noarch`).
- `qjs-runtime` is a separate target-specific package built by the same SDK/toolchain as the router firmware.

The current matrix covers `ramips/mt7621` (mipsel_24kc), `qualcommax/ipq807x` (aarch64_cortex-a53), and `qualcommax/ipq60xx` (aarch64_cortex-a53) across the release/package-format combinations listed in [R12 implementation scope](docs/R12_SCOPE.md). OpenWrt 23.05 is end-of-life; prefer a supported release when possible.

Do not install a QuickJS binary solely because the CPU architecture string looks similar. Match the firmware release, target, musl/toolchain ABI, package manager and `libatomic` dependency. yt-dlp is installed separately. Python dependencies are resolved from the router's configured feeds. Cookies are per-router credentials and are never included in packages. FFmpeg/ffprobe remain separate optional packages and are not bundled into the LuCI application.

## Build

Copy this repository into an OpenWrt build tree as a package directory, select luci-app-yt-dlp-manager in menuconfig, and build it. Install a compatible yt-dlp executable separately before creating tasks.

GitHub Actions validates Python unit tests, JSON/shell metadata, and LuCI JavaScript syntax. The five-target matrix builds native IPK/APK packages and a separate target-specific QuickJS package. R15 corrects the filesystem-to-WebDAV-URI mapping; R16 fixes live task-log refresh and terminal log draining. See [R15 acceptance scope](docs/R15_SCOPE.md) and [R16 release scope](docs/R16_SCOPE.md). R11 remains the installed baseline; its fresh-cookie YouTube LuCI download and live speed refresh have been confirmed. A successful CI build does not prove compatibility with every device, site, vendor snapshot or feed.

## License

GPL-2.0-only.
