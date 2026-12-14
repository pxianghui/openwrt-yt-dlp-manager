# OpenWrt yt-dlp Manager

A standalone LuCI application for managing yt-dlp downloads on OpenWrt and ImmortalWrt.

> **Development status:** the backend foundation and first LuCI dashboard are implemented, and reference IPK r4 has passed the official OpenWrt 24.10.5 `aarch64_cortex-a53` SDK build. Package installation, Python dependencies, procd manager startup, and a basic ubus status call have now been verified on a JDCloud RE-SS-01 running ImmortalWrt SNAPSHOT (revision `r0-c2c5ad6`). Actual media downloads, cancellation, restart/resume, mounted-storage confinement, and non-root ACL behavior remain unverified. This is not a production release.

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
- Initial real-device installation and ubus status smoke test on JDCloud RE-SS-01.

## Planned features

- Verify actual video and audio downloads on the target router.
- Verify cancellation and restart/resume behavior on-device.
- Verify mounted-storage detection and path confinement on-device.
- Verify rpcd ACL behavior with non-root LuCI sessions.
- Download-file retrieval through a permission-checked endpoint.
- User-supplied cookie upload with restrictive permissions.
- More detailed playlist and format selection.
- Chinese and English translation catalogs.
- Low-memory and low-storage behavior tests.
- Build against the target ImmortalWrt/OpenWrt IPQ60xx SDK.

## Security principles

1. The LuCI page never launches yt-dlp directly.
2. Closing the browser does not stop the manager or its workers.
3. URLs and options are validated and passed as separate argv elements.
4. No arbitrary yt-dlp arguments or shell commands are accepted.
5. Media output is restricted to an existing mounted directory under `/mnt` or `/media`; the service will not silently write media to flash overlay.
6. Cookies will be explicitly supplied by the administrator; browser cookies and account credentials are never collected.
7. Task count, concurrency, and log size are bounded.

## Runtime dependencies

The router must provide compatible `python3-light`, `python3-sqlite3`, `python3-urllib`, and `python3-uuid` packages from its configured feeds. Install `yt-dlp` separately and ensure its executable is available in `PATH`; it is deliberately not a hard package dependency because availability varies across firmware vendors and feed snapshots. FFmpeg is optional and needed for audio extraction. Vendor firmware feeds may differ from upstream and must provide compatible packages.

For YouTube, the official zipimport `yt-dlp` executable bundles the EJS challenge scripts, but still needs a supported external JavaScript runtime. The reference build workflow also produces a separate `qjs-runtime` IPK for the target `aarch64_cortex-a53` musl ABI. When `/usr/bin/qjs` is present, the download worker automatically passes `--js-runtimes quickjs`.

### Optional YouTube cookies

For YouTube requests that require account authentication or trigger a bot check, an administrator may supply a Netscape-format cookie file manually. Upload it with SCP/WinSCP to:

```text
/etc/yt-dlp-manager/youtube-cookies.txt
```

Then restrict its permissions:

```sh
chmod 600 /etc/yt-dlp-manager/youtube-cookies.txt
```

The worker validates that the file is a regular file, has a Netscape cookie header, is no larger than 4 MiB, and is not accessible to group/other users before passing it to yt-dlp. Cookie contents are never displayed by the LuCI page or written to task logs. Cookies are login credentials: do not upload them to GitHub, share them, or expose them in support logs. YouTube may restrict accounts used with automated downloads; use account cookies only when necessary and keep request rates low.

The SDK workflow intentionally builds only this LuCI application IPK. It does not compile yt-dlp or its full runtime dependency tree: doing so pulled unrelated native dependencies (including glib2) into the cross-build and failed due to host/target libc header contamination. Runtime dependencies are declared in the package metadata and must be installed from the router's matching feed.

## Build

Copy this repository into an OpenWrt build tree as a package directory, select `luci-app-yt-dlp-manager` in menuconfig, and build it. The package requires the Python runtime modules listed above from the selected feed. Install a compatible `yt-dlp` executable separately before creating download tasks.

GitHub Actions builds a reference IPK against the official OpenWrt 24.10.5 qualcommax/ipq807x SDK, which uses the `aarch64_cortex-a53` package architecture. This is an architecture/ABI baseline, not a guarantee of binary compatibility with every ImmortalWrt vendor snapshot. The IPK build does not prove that all runtime dependencies are available on a particular router.

## License

GPL-2.0-only.
