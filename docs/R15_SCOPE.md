# R15 acceptance scope

R15 fixes the WebDAV URL mapping defect found during the R14 device test. A router filesystem path and a WebDAV URI path are separate namespaces and must never be assumed to be identical.

## Confirmed device mapping

The tested router configuration is:

- Filesystem download directory: `/mnt/usb/yt-dlp`
- WebDAV host and port: `192.168.6.1:6086`
- WebDAV-visible collection URI: `/yt-dlp/`
- Expected browser URL: `http://192.168.6.1:6086/yt-dlp/`

R14 incorrectly appended the filesystem path to the HTTP origin, producing `/mnt/usb/yt-dlp/`. R15 uses the final component of the configured download directory as the default WebDAV URI alias. This generates `/yt-dlp/` for the confirmed device mapping.

## Configurable mapping

A new UCI option, `webdav_path`, separates the two namespaces:

- Empty (default): automatically use the final directory name. For `/mnt/usb/yt-dlp`, this is `/yt-dlp/`.
- Explicit value: use the configured WebDAV-visible path, for example `/shared/media/`.
- The LuCI settings page exposes this value as **WebDAV 目录访问路径**. It must be the URI path published by the WebDAV server, not a filesystem path such as `/mnt/usb/yt-dlp`.
- The value must be a site-local absolute path. Root paths, traversal segments, query strings, fragments, control characters and backslashes are rejected.
- URI path segments are percent-encoded independently, including non-ASCII names.

## Probe correctness

- `webdav_status()` sends `PROPFIND` to the same computed URI path used by the completed-task link.
- A `207 Multi-Status` response confirms the collection.
- An authentication challenge (401/403 with `WWW-Authenticate`) is accepted so the browser can authenticate.
- A generic `DAV` or `Allow: PROPFIND` header on a 404/405 response is not sufficient; it only proves that the server supports WebDAV somewhere, not that the requested collection exists.
- The URL builder still checks that the configured filesystem download directory exists, is not a symlink, and resides on a mounted storage device.

## Task navigation contract retained

- Completed task title -> WebDAV download directory collection.
- Queued/running/failed/cancelled task title -> that task's log.
- The explicit **日志** button remains available for every task.
- Completed-task navigation does not depend on a task filename or an individual-file URL.
- If the WebDAV collection or mounted storage is unavailable, the completed-task title reports an error rather than opening logs.

## Acceptance tests

1. Configure download directory `/mnt/usb/yt-dlp`, WebDAV port `6086`, and leave WebDAV path empty.
2. Confirm the API creates `http://192.168.6.1:6086/yt-dlp/`.
3. Confirm the PROPFIND request targets `/yt-dlp/`, not `/mnt/usb/yt-dlp/`.
4. If the WebDAV server uses another alias, set **WebDAV 目录访问路径** explicitly and confirm both the probe and completed-task link use that alias.
5. Confirm path validation rejects `/`, `/../etc`, query strings, fragments and backslashes.
6. Confirm a 404 response is not treated as a valid collection merely because it includes a DAV header or advertises PROPFIND.
7. Confirm completed and non-completed task title click behavior and the explicit Logs button remain unchanged.
8. Run all Python tests, LuCI JavaScript syntax validation, metadata validation and the five-target native IPK/APK build matrix.
9. On the router, install R15 over R14 and verify the actual browser URL opens the WebDAV listing and shows the expected files.

## Package

- Package version: `0.2.0-r15`.
- R15 is a follow-up branch based on the R14 implementation; it does not merge or alter earlier pull requests.
