# OpenWrt yt-dlp Manager

A standalone LuCI application for managing yt-dlp downloads on OpenWrt and ImmortalWrt.

> **Development status:** early development. The repository is being built from scratch. Do not install this project on a production router yet.

## Goals

- Persistent background downloads that continue after the browser is closed.
- LuCI task management: submit, inspect, cancel, and review downloads.
- Download directory and yt-dlp options managed through UCI.
- Strict RPC authorization and argument validation; no arbitrary shell command execution.
- Optional FFmpeg integration for media merging and audio extraction.
- Chinese and English interface.
- Build and package validation for OpenWrt/ImmortalWrt, with IPQ60xx (aarch64_cortex-a53) as the first target.

## Design principles

1. The LuCI page never launches yt-dlp directly.
2. The backend owns task lifecycle and persists task metadata outside `/tmp`.
3. User input is converted to a validated argument vector; it is never interpolated into a shell command.
4. File operations are confined to the configured download directory.
5. Cookies are user-supplied files with restrictive permissions. Browser cookies and account credentials are never collected.
6. Optional media tools remain optional so a router can run a lightweight download-only installation.

## Repository layout

```text
luci-app-yt-dlp-manager/
├── Makefile
├── README.md
├── LICENSE
├── docs/
├── htdocs/luci-static/resources/view/yt-dlp-manager/
├── root/
│   ├── etc/config/
│   ├── etc/init.d/
│   └── usr/share/rpcd/acl.d/
└── .github/workflows/
```

## Runtime dependency strategy

The application will use the distribution's yt-dlp package where available instead of bundling a second Python runtime. Package availability and dependency names vary by OpenWrt release and vendor feed; build workflows and package metadata must validate the selected target rather than assume every firmware has the same package manager or feed.

## Development

See [docs/ROADMAP.md](docs/ROADMAP.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## License

GPL-2.0-only.