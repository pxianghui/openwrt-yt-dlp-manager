# R12 implementation scope

R11 `0.2.0-r11` is the accepted device baseline. R12 work is developed on a separate branch and must not overwrite the R11 baseline.

## Confirmed behavior

### Download task page

- Remove router-wide CPU and memory usage displays.
- Remove per-download-process CPU and memory usage displays and stop the unused `/proc` process/resource sampling to reduce router overhead.
- Keep task progress, transferred/total bytes, live speed, and ETA.
- Clicking the task name opens the corresponding completed media file through the configured WebDAV service when the task is complete and the file is verified.
- For queued, running, failed, cancelled, or otherwise unavailable tasks, clicking the task name opens task logs/details instead.
- A WebDAV URL is emitted only when a WebDAV PROPFIND response (or an authentication challenge) confirms the service is reachable and the final file is a regular file contained in the configured download directory.
- Encode every URL path segment so spaces, Chinese characters, percent signs, and reserved URL characters remain valid.

### WebDAV

- The host is the router's configured LAN IPv4 address, not a hard-coded hostname or WAN address.
- The port is editable in LuCI; default is `5000`.
- The WebDAV share root must be the same directory configured as yt-dlp's download directory.
- The plugin detects the LAN endpoint and creates direct media URLs. It does not install, start, or reconfigure the WebDAV daemon. The administrator must run a WebDAV-compatible service that listens on the LAN address (or all interfaces) and shares the configured download directory.
- If the service is unreachable or the file is unavailable, the task name falls back to task details; no dead WebDAV link is emitted.

## Package compatibility

- The LuCI application is architecture-independent and remains `PKGARCH:=all`.
- The QuickJS executable is a separate native package. It must be compiled with the exact SDK/toolchain for each target; it must never be relabeled or reused merely because two devices report a similar CPU family.
- OpenWrt 23.05 and 24.10 builds produce native IPK packages.
- OpenWrt 25.12 builds produce native APK packages.
- R12 CI matrix currently covers:
  - OpenWrt 23.05.6, ramips/mt7621 (mipsel_24kc, IPK)
  - OpenWrt 24.10.6, ramips/mt7621 (mipsel_24kc, IPK)
  - OpenWrt 24.10.6, qualcommax/ipq807x (aarch64_cortex-a53, IPK)
  - OpenWrt 25.12.6, ramips/mt7621 (mipsel_24kc, APK)
  - OpenWrt 25.12.6, qualcommax/ipq60xx (aarch64_cortex-a53, APK)
- These are SDK build targets, not a claim that all vendor firmware snapshots share the same ABI or feed compatibility. Install the QuickJS package built for the matching target/release/toolchain only.
- FFmpeg remains a separate package and build workflow. It is not bundled into or made a hard dependency of the LuCI application.

## Validation required before R12 acceptance

1. Run Python unit tests, Python compilation, JSON validation, shell syntax checks, and LuCI JavaScript syntax checks.
2. Build both native package formats from the listed SDKs and inspect package metadata and architecture.
3. Verify that the LuCI package metadata declares an architecture-independent package on IPK and APK.
4. Verify that each QuickJS package reports the target architecture and installs `/usr/bin/qjs`.
5. On a router, configure the WebDAV daemon to listen on the LAN interface and share the same directory as yt-dlp's download directory.
6. Verify a completed MP4 direct-open test, an audio file test, a filename containing Chinese characters/spaces, and fallback behavior when the WebDAV daemon is stopped.
7. Re-run the existing R11 YouTube download regression test. R12 must preserve R11 cookie-aware client selection, live progress/speed, queueing, logs, cancellation, and resume behavior.
8. Do not replace the R11 installed package until the matching R12 SDK build and device acceptance tests pass.
