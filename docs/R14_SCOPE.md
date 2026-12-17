# R14 acceptance scope

R14 is a follow-up to R13. It corrects the task-title navigation contract rather than trying to generate a direct link to each completed media file.

## Required click behavior

- A task with status `completed`: clicking its title opens the WebDAV collection URL for the configured download directory.
- A task with any other status (`queued`, `running`, `failed`, or `cancelled`): clicking its title opens that task's log modal.
- The explicit **日志** button remains available for every task, including completed tasks.
- A completed task does not depend on its recorded filename, file existence, post-processing output, or a per-file URL to navigate to the directory.
- If WebDAV is unavailable or the configured storage directory is not mounted, clicking a completed task shows a clear error instead of incorrectly opening the log.

## URL mapping

For the configured directory `/mnt/sdb1/yt-dlp`, WebDAV port `6086`, and LAN address `192.168.6.1`, the expected collection URL is:

```text
http://192.168.6.1:6086/mnt/sdb1/yt-dlp/
```

The path is derived from the configured download directory, not from a task's filename. URL path segments are percent-encoded independently. The WebDAV daemon must expose the router filesystem namespace at that URI path, consistent with the deployment's expected mapping.

## Implementation

- `common.webdav_directory_url()` validates the configured path, rejects symlinks/non-directories, confirms the storage mount, and constructs the directory URL.
- `common.webdav_status()` now sends PROPFIND to that exact directory URI rather than probing only `/`. A working WebDAV root with an invalid/mismapped download-directory URI is therefore reported as unavailable instead of generating a misleading link.
- `manager.api_list()` supplies `download_dir_url` only for completed tasks. It does not inspect each task's filename.
- LuCI routes completed titles to `download_dir_url`; all non-completed statuses open logs.
- The old per-file `webdav_file_url()` helper and its tests are removed to avoid reintroducing file-dependent click behavior.
- The main-service start/stop controls from R13 remain unchanged.

## Acceptance tests

1. Set download directory to `/mnt/sdb1/yt-dlp` and WebDAV port to `6086`.
2. Confirm the API returns `http://192.168.6.1:6086/mnt/sdb1/yt-dlp/` for completed tasks even if their task filename field is empty.
3. Confirm queued, running, failed, and cancelled task titles open their own logs.
4. Confirm completed task titles open the directory listing, not an individual file and not a log.
5. Confirm the explicit **日志** button still opens logs for completed tasks.
6. Stop WebDAV or unmount storage and confirm a completed-task click reports the unavailable directory instead of silently opening logs.
7. Confirm Chinese filenames appear in the directory listing after WebDAV authentication.
8. Re-run all Python tests, LuCI JavaScript syntax checks, and the native IPK/APK build matrix.
9. On the router, install R14 over R13 and verify UCI settings, task history, download behavior, and the R13 main-service controls remain intact.
