# R16 release scope — live task-log refresh

R16 is a focused maintenance release after R15 device acceptance. It preserves the R15 WebDAV URI mapping, task navigation, service controls, downloader command construction, task scheduling, progress parsing, storage checks and package dependencies.

## Problem addressed

The log dialog previously registered its refresh callback on LuCI's shared global `poll` scheduler. The same page also registers task-list, status and file-list pollers and removes those pollers as the view is detached. This couples the log dialog's refresh lifecycle to the dashboard's polling lifecycle.

R16 gives each open log dialog its own recursive `setTimeout` refresh loop. The next request is scheduled only after the previous request has settled, so requests cannot overlap. Closing the dialog or navigating away stops the timer. A failed request reports the error and retries rather than silently abandoning live updates.

## Log-stream correctness

- Read offsets remain byte offsets, matching the backend's binary file reads.
- The dialog consumes every 64 KiB response chunk, including when the task is already terminal. It no longer stops after the first chunk merely because the task status is completed/failed/cancelled.
- A terminal task is considered fully displayed only after the returned file size has been reached and two consecutive empty reads confirm that no final log line is still being appended.
- The view continues to auto-scroll only when the user was already near the bottom.
- Only one request may be in flight per dialog.
- The explicit **日志** button and task-title navigation continue to open the same log dialog for non-completed tasks.

## Worker finalization ordering

For normal success, failure and worker-observed cancellation, the worker now appends its final log line before writing the terminal status to SQLite. This prevents the UI from seeing a terminal task state before the corresponding final log line is available.

The manager's immediate cancellation request still marks a task cancelled as soon as SIGTERM is sent. The dialog's terminal drain confirmation handles the short interval before the worker appends its cancellation completion line.

## Regression scope intentionally unchanged

R16 does not modify:

- yt-dlp command arguments, extractors, cookies, proxy, retry settings or fragment concurrency;
- task creation, queue scheduling or worker process launch;
- progress-hook parsing or progress/speed/ETA database updates;
- download paths, storage validation or file deletion;
- WebDAV URI mapping, WebDAV probing or completed-task directory links;
- rpcd ACL permissions, service start/stop controls, package dependencies or QuickJS.

## Automated acceptance tests

1. Source validation: Python compile checks, all Python unit tests, rpcd executable syntax, JSON metadata, shell syntax and LuCI JavaScript module syntax.
2. Incremental log test: fetch the initial content, append another line, then fetch from the returned byte offset.
3. Large terminal log test: a terminal log larger than 64 KiB must be returned in successive chunks until the final byte offset equals the file size.
4. Worker finalization test: the final `下载完成` log write must occur before the task is marked completed in SQLite.
5. Five-target native package build and metadata verification:
   - OpenWrt 23.05.6 / ramips-mt7621 / IPK
   - OpenWrt 24.10.6 / ramips-mt7621 / IPK
   - OpenWrt 24.10.6 / qualcommax-ipq807x / IPK
   - OpenWrt 25.12.6 / ramips-mt7621 / APK
   - OpenWrt 25.12.6 / qualcommax-ipq60xx / APK

## Device acceptance checklist

After installing the R16 package on the router:

1. Start a sufficiently long download task.
2. Open its **日志** dialog while the task is running.
3. Confirm new yt-dlp log lines appear without refreshing the page or closing/reopening the dialog.
4. Keep the log dialog open until the task completes; confirm the final completion line appears before the dialog reports **任务已结束**.
5. Repeat with a failed task and a cancelled task.
6. Open a task with a log larger than 64 KiB and confirm the complete log is displayed, not just the first 64 KiB.
7. Scroll upward in the log, wait for new output, and confirm the view does not force-scroll until the user returns near the bottom.
8. Close the dialog and confirm no further log polling occurs.
9. Confirm the task list, progress, speed/ETA, file list, WebDAV directory link, and service start/stop controls still behave as in R15.

## Release identity

- Package version: `0.2.0-r16`.
- R16 is intended to be the formal release after all five build targets and metadata checks pass.
- No release artifact should be published from a failed or incomplete matrix run.
