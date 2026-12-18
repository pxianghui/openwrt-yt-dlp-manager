# R17 scope: task-only LuCI dashboard

## Goal

Keep LuCI focused on download-task management. The page must not act as a media-file browser or provide controls that encourage deleting completed downloads to make the page usable.

## Changes

- Remove the **下载文件** section and its table from the LuCI overview.
- Remove frontend RPC declarations and calls for `files` and `delete_file`.
- Remove file-list rendering and the 30-second file-list polling loop.
- Keep task creation, task status, progress, speed, ETA, cancellation, task-record deletion, and task logs.
- Keep runtime/storage status and service settings.
- Do not remove, move, rename, or otherwise modify downloaded files.
- Downloaded media stays in the configured mounted directory and is accessed with Samba4/WebDAV or other external file services.

## Performance

The LuCI page must no longer scan the download directory or refresh a media-file listing. Periodic UI requests are limited to task metadata and runtime/service status.

## Safety distinction

- **删除记录** removes only a terminal task's database record and its task log.
- It must never delete the corresponding downloaded media file.
- Cancelling a task remains separate from deleting a task record.
- This release does not change the download worker, storage path validation, WebDAV configuration, or file contents.

## Acceptance

1. No **下载文件** heading, file table, or file **删除** button appears in LuCI.
2. Browser network activity from the overview does not call the `files` or `delete_file` RPC methods.
3. The page does not poll or enumerate files in the download directory.
4. Adding, cancelling, monitoring, opening logs, and deleting terminal task records still work.
5. Deleting a task record leaves its downloaded media file untouched.
6. Existing media remains accessible through Samba4/WebDAV.
7. JavaScript syntax checks and the existing source-validation test suite pass.
