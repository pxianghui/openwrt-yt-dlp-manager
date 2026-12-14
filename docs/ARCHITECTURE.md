# Architecture and security model

## Runtime components

- **LuCI view:** presentation and user input only. It calls the ytdlp ubus object.
- **rpcd executable plugin:** /usr/libexec/rpcd/ytdlp; implements rpcd's list and call protocol.
- **Local manager:** a procd-supervised Python process listening on a root-only Unix socket at /var/run/yt-dlp-manager.sock.
- **Task worker:** one detached process per active task. It starts yt-dlp using a fixed argv array and writes progress to SQLite.
- **SQLite state:** task metadata and bounded logs live under /etc/yt-dlp-manager, not /tmp.

## Task lifecycle

queued -> running -> completed | failed | cancelled

The manager enforces a maximum queue size and configured whole-task concurrency. Workers report progress and terminal state to SQLite. If the manager restarts, it checks the recorded worker PID and task ID. A missing worker is returned to the queue so yt-dlp can attempt to resume its partial download. Closing the browser has no effect on the manager or workers.

Fragment concurrency is a separate setting from whole-task concurrency. It controls yt-dlp's parallel HLS/DASH fragment requests within an individual task. The default is 3 based on the tested RE-SS-01 sample; the setting is limited to 1–4. Multiple active tasks multiply the fragment workload, so whole-task concurrency remains conservative by default.

## Extractor and downloader strategy

The application does not maintain a website allowlist or disable yt-dlp's Generic extractor. The submitted URL is passed to yt-dlp, which selects its site-specific extractor or Generic fallback.

- General network behavior uses a 45-second socket timeout, bounded HTTP/extractor/fragment retries, exponential retry delays, and the configured fragment concurrency.
- The tested YouTube player-client selection is passed only through the youtube extractor-argument namespace. Other extractors ignore this setting.
- QuickJS is added when qjs is installed; it is optional and does not disable other JavaScript runtimes yt-dlp may discover.
- On YouTube URLs where FFmpeg is absent, the worker selects yt-dlp's native HLS downloader because this path completed the tested VOD on the reference router. For other sites, native HLS is not forced on the first attempt; if the default HLS downloader fails specifically because FFmpeg is missing, the worker retries once with native HLS. Live HLS or advanced manifest features may still be unsupported by the native downloader.
- Without FFmpeg, video selection is restricted to a single muxed audio+video format. Sites exposing only separate adaptive video and audio streams need FFmpeg to merge them. Audio extraction also needs FFmpeg and ffprobe. The application reports this limitation rather than silently producing a video-only file.
- DRM-protected media is reported as unavailable; the plugin does not attempt to bypass DRM.

This strategy improves compatibility but cannot guarantee that every website works. Login, two-factor authentication, geo restrictions, CAPTCHAs, anti-bot checks, changing extractor code, signed URLs, and site-specific JavaScript dependencies may still prevent a download.

## Logs and task diagnostics

The worker keeps yt-dlp warnings visible and bounds each task log. The log API accepts a byte offset and returns only new bytes, allowing LuCI to poll incrementally. Authentication headers and cookie values are redacted before log persistence. The LuCI log modal polls every three seconds, preserves manual scroll position, and stops on close or a terminal task state.

Runtime diagnostics report yt-dlp, QuickJS, Requests, urllib3, FFmpeg, ffprobe, cookie-file safety, and storage readiness. Cookie status reveals only whether a file is present and safe; cookie contents are never returned.

## LuCI refresh and responsiveness

The task table is polled independently every 2 seconds; environment/storage status is polled every 15 seconds; the completed-file list is polled every 30 seconds. A slow file scan or optional-tool version probe therefore cannot hold back task-row updates. Each UI section prevents overlapping requests. Log polling is incremental and runs every 3 seconds while its modal is open.

Optional-tool version detection runs in a background thread and is cached for 10 minutes. The status RPC returns immediately with a temporary “checking” state rather than synchronously waiting for yt-dlp, FFmpeg, ffprobe, or Python import probes. UCI settings are read in one command per backend request. The file-list API is read-only and never creates/deletes a write-test file during periodic refresh; write probes remain part of task/settings preflight.

## Storage

Task metadata and logs are stored under /etc/yt-dlp-manager. The configured media directory must already exist under /mnt or /media and must reside on an actual mounted filesystem. The manager validates path confinement, mount state, directory type, write access, and free space before saving settings or queuing a task. It never creates the media directory; the administrator must mount the external disk and create the directory manually.

The worker repeats storage checks immediately before launching yt-dlp. The completed-file list hides dotfiles, active outputs, .part files, fragment partials, and .ytdl resume sidecars. The delete API independently rejects temporary/hidden artifacts, symlinks, path traversal, and active output files.

## Completed-file transfer

This application is a download/task manager, not a file-transfer server. Completed media stays in the configured router-mounted directory. Users retrieve it through a separately configured Samba4 share or WebDAV service mapped to that directory. No authenticated HTTP download endpoint, browser streaming route, or raw filesystem path exposure is part of this plugin's scope. Samba4/WebDAV authentication, access controls, and network exposure are managed by those services independently.

## Security requirements

1. Accept only HTTP and HTTPS URLs; reject control characters, malformed URLs, embedded credentials, and option injection.
2. Build yt-dlp arguments from a fixed allowlist. Never accept arbitrary command-line flags or shell snippets.
3. Use rpcd ACLs with separate read and write method sets.
4. Keep the manager Unix socket root-only; rpcd is the intended API entry point.
5. Bound task count, whole-task concurrency, fragment concurrency, and log size.
6. Never expose arbitrary command execution or unrestricted file reads through ubus.
7. Cookie jars must be explicit administrator-supplied Netscape files, regular files, root-owned when used by the root service, and mode 0600 or stricter.
8. File operations must remain confined to the configured mounted download root and reject symlinks and resume sidecars.
9. Preserve TLS certificate verification; do not weaken TLS to work around network or proxy errors.

## Dependencies and package portability

The LuCI application depends on luci-base, rpcd, python3-light, python3-sqlite3, python3-urllib, python3-uuid, python3-requests, and python3-urllib3. yt-dlp is installed separately. FFmpeg/ffprobe and QuickJS are optional.

The LuCI IPK is architecture-independent (all). The separately built QuickJS IPK targets aarch64_cortex-a53 using the OpenWrt 24.10.5 qualcommax/ipq807x SDK and depends on a compatible libatomic. Matching CPU family alone does not establish ABI compatibility; verify opkg architecture, libc/ABI, and feed compatibility for each router.

## Compatibility priority

1. ImmortalWrt/OpenWrt qualcommax/ipq60xx, aarch64_cortex-a53.
2. Other aarch64 targets after ABI and feed verification.
3. Additional architectures only after CI and device validation.
