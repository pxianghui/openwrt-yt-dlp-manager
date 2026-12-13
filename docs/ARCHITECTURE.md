# Architecture and security model

## Runtime components

- **LuCI view:** presentation and user input only. It calls the `ytdlp` ubus object.
- **rpcd executable plugin:** `/usr/libexec/rpcd/ytdlp`; implements rpcd's `list` and `call <method>` executable-plugin protocol.
- **Local manager:** a procd-supervised Python process listening on a root-only Unix socket at `/var/run/yt-dlp-manager.sock`.
- **Task worker:** one detached process per active task. It starts yt-dlp using a fixed argv array and writes progress to SQLite.
- **SQLite state:** task metadata and bounded logs live under `/etc/yt-dlp-manager`, not `/tmp`.

## Task lifecycle

`queued -> running -> completed | failed | cancelled`

The manager enforces a maximum queue size and configured concurrency. Workers write progress and terminal state to SQLite. If the manager restarts, it checks the recorded worker PID and task ID. A missing worker is returned to the queue so yt-dlp can attempt to resume its partial download. Closing the browser has no effect on the manager or workers.

## Process execution

yt-dlp is started with `subprocess.Popen(argv)`, never through a shell. The URL is validated as HTTP/HTTPS and passed as a distinct argument after the option terminator. Only fixed mode, quality, audio format, subtitle, thumbnail, and proxy options are accepted.

## Storage

Task metadata and logs are stored under `/etc/yt-dlp-manager`. Media output defaults to `/mnt/yt-dlp`. The installer does not create this media directory automatically: the administrator must configure an existing writable mounted-storage directory. This avoids silently creating a large download directory on flash overlay when a USB disk is not mounted. The worker checks available free space before starting.

## Security requirements

1. Accept only HTTP and HTTPS URLs; reject control characters, malformed URLs, embedded credentials, and option injection.
2. Build yt-dlp arguments from a fixed allowlist. Never accept arbitrary command-line flags or shell snippets.
3. Use rpcd ACLs with separate read and write method sets.
4. Keep the manager Unix socket root-only; rpcd is the intended API entry point.
5. Bound task count, concurrency, and log size.
6. Never expose arbitrary command execution or unrestricted file reads through ubus.
7. Cookie files, when implemented, must be explicitly uploaded by the administrator and stored with restrictive permissions.
8. File operations must remain confined to the configured download root and reject symlinks and path traversal.

## Dependencies

The LuCI package depends on the distribution's `yt-dlp`, `python3-light`, and `python3-sqlite3` packages. FFmpeg is optional and required only for audio extraction. Feed availability and dependency closure must be verified for each firmware release and vendor feed.

## Compatibility priority

1. ImmortalWrt/OpenWrt qualcommax/ipq60xx, aarch64_cortex-a53.
2. Other aarch64 targets.
3. Additional architectures only after CI and device validation.
