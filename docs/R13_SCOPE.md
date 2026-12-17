# R13 implementation scope (superseded for task-click behavior by R14)

R13 is developed on top of the R12 WebDAV and multi-architecture branch. It does not replace the R11 stable baseline or the R12 test branch.

## WebDAV path mapping

- The manager uses the configured LAN IPv4 address and WebDAV port.
- For the tested deployment, the WebDAV service exposes the router filesystem namespace. A completed file under `/mnt/sdb1/yt-dlp` is therefore linked using the URI path `/mnt/sdb1/yt-dlp/<filename>`, not only `/<filename>`.
- Every path segment is URL-encoded independently. Chinese characters, spaces, percent signs, and reserved characters are preserved.
- The backend continues to verify that the resolved file is a real regular file inside the configured download directory before generating a link.
- The WebDAV daemon must map the URI path to the same filesystem location. If its configured collection root is already the download directory, its URI path convention differs and must be configured accordingly; the manager does not infer a daemon's private URL mapping.

## Final filename tracking

- yt-dlp progress events can report a temporary pre-merge filename or no final filename.
- The worker now requests yt-dlp's `after_move:filepath` output and records the actual post-processed path after the file exists.
- The normal progress hook remains in place for live progress, speed, ETA, and interim filename updates.
- R14 no longer uses a per-file WebDAV URL for task-title clicks; directory URL generation validates the configured mount and directory.

## Main service controls

- LuCI exposes explicit start and stop actions for the `yt-dlp-manager` procd service.
- The service actions are handled directly by the rpcd helper, so the start button remains usable when the manager daemon is stopped and its Unix socket is unavailable.
- Service status checks the actual manager process in `/proc`, rather than relying only on the existence of a potentially stale socket.
- Stopping the manager service does not uninstall the plugin or remove task history. Start it again to resume manager scheduling and API availability.

## Acceptance tests

1. Install R13 over the R12 test package and confirm UCI settings and task history remain intact.
2. Complete a new video download and confirm the task record stores the final path after yt-dlp post-processing.
3. Confirm a completed task under `/mnt/sdb1/yt-dlp` opens a URL containing `/mnt/sdb1/yt-dlp/<filename>` on port `6086`.
4. Authenticate to WebDAV and confirm the target file is returned, including a filename with Chinese characters and spaces.
5. Confirm an unavailable service or a file outside the configured download directory never receives a direct link.
6. Stop the manager from LuCI, verify the status changes to stopped, and verify start remains available while the manager socket is absent.
7. Start the manager from LuCI and verify status returns to running and task/API polling recovers.
8. Re-run the R12/R11 regression tests: YouTube cookies, progress/speed/ETA, cancellation, logs, storage validation, and task persistence.
9. Build and inspect the R13 package for each supported IPK/APK SDK target before release.
