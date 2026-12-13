# Architecture and security model

## Components

- **LuCI view:** presentation and user input only. It calls a narrow ubus object and never starts a process itself.
- **rpcd service:** validates the caller's requested method and input schema, then delegates to the task engine.
- **Task engine:** owns task IDs, queueing, worker lifecycle, cancellation, progress parsing, and persistent state.
- **yt-dlp worker:** a child process started with an explicit argument vector. User strings are never interpolated into a shell command.
- **Filesystem layer:** confines all task output and file operations to the configured download root.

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

## Runtime and packaging

yt-dlp is Python-based. The LuCI package will not vendor a Python runtime. It will initially depend on a distribution-provided yt-dlp executable/package where the target feed supports it. Since OpenWrt and vendor firmware feeds differ, the package will expose a dependency strategy only after each target's package metadata and dependency closure are verified. FFmpeg remains optional.

## Compatibility priority

1. ImmortalWrt/OpenWrt qualcommax/ipq60xx, aarch64_cortex-a53.
2. Other aarch64 targets.
3. Additional architectures only after CI and device validation.
