# Architecture and security model

## Components

- **LuCI view:** presentation and user input only. It calls a narrow ubus object and never starts a process itself.
- **rpcd service:** validates the caller's requested method and input schema, then delegates to the task engine.
- **Task engine:** owns task IDs, queueing, worker lifecycle, cancellation, progress parsing, and persistent state.
- **yt-dlp worker:** a child process started with an explicit argument vector. User strings are never interpolated into a shell command.
- **Filesystem layer:** confines all task output and file operations to the configured download root.

## Runtime dependency findings

The official OpenWrt packages feed contains a `multimedia/yt-dlp` package on the `openwrt-23.05`, `openwrt-24.10`, and `openwrt-25.12` branches. The 24.10 recipe pins yt-dlp 2025.9.26 and depends on a set of split Python 3 runtime packages. The 25.12 recipe pins yt-dlp 2026.11.23 and adds QuickJS. Therefore this project will use the feed-provided `yt-dlp` package rather than bundling a Python interpreter or copying yt-dlp into the LuCI package.

The package dependency is declared explicitly. Vendor firmware feeds may diverge from upstream; if a vendor does not publish the `yt-dlp` package, that feed must be enabled or a compatible package built before this LuCI application can be installed. FFmpeg remains optional because basic downloads do not require media remuxing or audio conversion.

## Persistent data

Media files must not default to /tmp because OpenWrt commonly mounts it as RAM-backed tmpfs. Task metadata and bounded logs use a persistent state directory. The final default media path is configurable and must be checked for existence, writability, and free space before a task is accepted.

## Security requirements

1. Accept only HTTP and HTTPS URLs; reject control characters, malformed URLs, and option-like input.
2. Build yt-dlp arguments from a fixed allowlist. Do not expose arbitrary yt-dlp flags or shell snippets.
3. Pass the URL as a distinct argv element and use yt-dlp's supported URL/option separation semantics.
4. Cookie files must be explicitly uploaded by the administrator, stored with restrictive permissions, and never included in logs or diagnostic output.
5. Resolve paths beneath the configured download root and reject traversal, symlinks, and special files for destructive operations.
6. Bound task count, concurrency, history, and log size.
7. Use rpcd ACLs with read/write method separation and verify them with a non-root LuCI session.
8. Do not expose arbitrary command execution, environment variables, or unrestricted file reads through ubus.

## Compatibility priority

1. ImmortalWrt/OpenWrt qualcommax/ipq60xx, aarch64_cortex-a53.
2. Other aarch64 targets.
3. Additional architectures only after CI and device validation.
