# Development roadmap

## Phase 0 — repository and packaging
- [x] Create an independent repository and package skeleton.
- [x] Add UCI defaults, rpcd ACL, and LuCI menu metadata.
- [x] Add source validation workflow.
- [x] Produce a successful reference IPK with the official OpenWrt 24.10.5 qualcommax/ipq807x SDK (aarch64_cortex-a53 ABI baseline).
- [x] Verify r4 package metadata, dependencies, and install scripts on a JDCloud RE-SS-01 using its configured ImmortalWrt feeds.

## Phase 1 — backend task engine
- [x] Add a procd-supervised manager service.
- [x] Add a separate yt-dlp worker process.
- [x] Persist task metadata in SQLite outside /tmp.
- [x] Add rpcd executable plugin and method allowlist.
- [x] Use explicit rpcd ubus argument types.
- [x] Prevent a fast worker from completing before its PID registration is visible to the manager.
- [x] Validate URL, format, proxy, concurrency, and queue limits.
- [x] Bound task logs and check free storage before downloading.
- [x] Add a fake yt-dlp executable integration test for progress parsing and task completion.
- [x] Smoke-test manager startup, ubus method registration, and `ytdlp status` on JDCloud RE-SS-01.
- [ ] Verify cancellation and restart/resume behavior on a router.
- [ ] Verify real yt-dlp downloads and progress reporting on a router.

## Phase 2 — LuCI interface
- [x] Task creation for videos and playlists.
- [x] Task-list polling for progress, speed, size, ETA, and task log retrieval.
- [ ] Live-updating task-log modal (current modal fetches the log only once).
- [x] Cancel tasks and remove finished task history.
- [x] List downloaded files and safely delete files.
- [x] Settings for storage, concurrency, and proxy.
- [ ] Verify the LuCI page and its operations in a real RE-SS-01 browser session.
- [ ] Download files through an authenticated, permission-checked endpoint.
- [x] Support a manually supplied Netscape YouTube cookie file with restrictive file-permission checks.
- [ ] Add an optional LuCI cookie-file upload flow with restrictive permissions.
- [ ] Add richer format selection and subtitle language controls.
- [ ] Add Chinese and English translation catalogs.

## Phase 3 — security and compatibility
- [ ] Verify rpcd ACL behavior with non-root LuCI sessions.
- [ ] Verify mounted-storage detection and path confinement on-device.
- [ ] Test low-memory and low-storage behavior.
- [ ] Build against the target ImmortalWrt/OpenWrt IPQ60xx SDK.
- [x] Install r4 on JDCloud RE-SS-01 and confirm package dependencies, manager process, and ubus status response.
- [ ] Complete on-device tests for actual downloads, cancellation, restart/resume, and storage safety.
- [ ] Publish checksummed IPKs with install and upgrade notes.

## Real-device test record

### JDCloud RE-SS-01 — 2026-12-14

- Firmware: ImmortalWRT SNAPSHOT, revision `r0-c2c5ad6`.
- Target / architecture: `qualcommax/ipq60xx` / `aarch64_cortex-a53`.
- Kernel: `6.18.60`.
- Package: `luci-app-yt-dlp-manager 0.2.0-r4`.
- Result: opkg reports `install user installed`; Python 3.11.16 and declared Python modules are installed; `/etc/init.d/yt-dlp-manager status` reports `running`; manager process is present; ubus registers all expected methods; `ubus call ytdlp status '{}'` returns `ok: true`.
- Expected at this stage: yt-dlp and FFmpeg are not installed, and task counts are zero.
- Not yet tested: LuCI browser rendering, ACL with non-root users, actual download, progress, cancellation, storage confinement, and restart/resume.

## Release gate

No release will be described as production-ready until SDK builds pass, RPC methods are tested, and a real device confirms background execution, actual downloads, cancellation, storage safety, and recovery after restart.


### JDCloud RE-SS-01 — r7 field testing, 2026-12-14

- Installed `luci-app-yt-dlp-manager 0.2.0-r7` and `qjs-runtime 2026.06.04-r1`. `qjs -e 'console.log("QuickJS OK")'` succeeds; the router uses yt-dlp `2026.12.12`.
- YouTube Netscape cookie file is present at `/etc/yt-dlp-manager/youtube-cookies.txt`, mode `0600`, size about 3.1 KB. It contains 24 YouTube-domain entries, including account-cookie names. yt-dlp logs `Found YouTube account cookies`. Cookie values must never be copied into logs or issue comments.
- QuickJS is detected and invoked by yt-dlp. The YouTube player n-challenge path can still fail because the player JavaScript response is intermittently truncated (`IncompleteRead` / `SSL: UNEXPECTED_EOF_WHILE_READING`). Increasing normal yt-dlp retry counts did not eliminate the challenge failure.
- Direct retrieval of the tested `tv-player-ias.js` through the OpenClash HTTP proxy succeeded twice with identical 2,703,758-byte SHA256 output, but failed once of three attempts with an incomplete response. Basic proxy checks succeeded: YouTube robots.txt returned HTTP 200; YouTube and Google generate_204 returned HTTP 204.
- Despite the n-challenge warning, `yt-dlp -F` returned a usable format list, including separate video and audio streams up to 1080p. With FFmpeg absent, the simulated default `best` selection fell back to progressive format 18 at 640x360.
- FFmpeg and ffprobe are not installed. Audio extraction is therefore unavailable, and separate high-resolution video/audio streams cannot be merged by the current worker.
- Storage is healthy: `/dev/sdb1` is mounted at `/mnt/sdb1`; `/mnt/sdb1/yt-dlp` exists with about 433.5 GB free. The configured download path was observed as `/mnt/yt-dlp`, which did not exist. The proxy setting was also observed empty at that diagnostic point, although the router's OpenClash proxy at `127.0.0.1:7890` is reachable. The cause of these setting values and their persistence through LuCI/package upgrades still needs verification.
- The LuCI task table, status, and file list poll every 5 seconds. The task-log modal fetches logs only once and does not update while left open.
- An actual media download has not yet been completed on-device. The first attempted task was stopped by the invalid download directory before yt-dlp could start.
- Next-release tracking issue: [#1 — Close real-device test findings for r8](https://github.com/pxianghui/openwrt-yt-dlp-manager/issues/1).

## r8 field-test remediation checklist

- [ ] Fix first-run storage configuration and verify LuCI settings persistence across reload and package upgrade; preserve the user's saved proxy and download directory.
- [ ] Make download-path validation actionable in LuCI and ensure missing disks never cause writes to flash.
- [ ] Implement incremental live log updates in the task-log modal, including scroll behavior and polling cleanup.
- [ ] Preserve useful yt-dlp warnings in task logs without exposing cookies or credentials.
- [ ] Diagnose and improve handling of truncated YouTube player/API responses and n-challenge retries; keep TLS verification enabled.
- [ ] Provide a target-compatible FFmpeg/ffprobe installation path or clearly explain the limitation; verify high-quality stream merging and audio extraction.
- [ ] Complete a real download on the mounted disk and verify progress, output file listing, cancellation, restart/resume, and log bounds.
- [ ] Do not publish r8 until the acceptance criteria in GitHub issue #1 have been checked off on the RE-SS-01.


### Additional r7 field observation — failed real download and memory concern, 2026-12-14

- The user reports that the latest real download attempt failed again. The exact task record and worker log have not yet been captured; do not infer the failure cause until the latest task log is reviewed.
- The user reports elevated memory consumption during testing. No idle/active `MemAvailable`, per-process RSS, or peak RSS/HWM measurements are available yet. Diagnose before describing this as a yt-dlp memory leak.
- r8 must include a memory baseline and attribution for yt-dlp/Python, QuickJS during challenge solving, OpenClash, manager/rpcd, and Linux page cache. Test a single active task first; the router's current configured concurrency is 1.
- Evaluate conservative download-buffer settings only with before/after RSS and throughput measurements. Current yt-dlp documentation describes a 1024-byte default buffer with adaptive resizing, and DASH/HLS fragment concurrency defaults to 1.
- Keep memory optimizations evidence-based. Do not impose arbitrary process limits, disable TLS, or sacrifice file integrity. Capture task logs and process memory during the failed download.
- Tracked in [GitHub Issue #1](https://github.com/pxianghui/openwrt-yt-dlp-manager/issues/1) (additional comment dated 2026-12-14).


### Latest failed task and memory snapshot — 2026-12-14

- Latest task `b2f05274-611f-44d1-84ae-8165e5475662` failed at 0% before media transfer with `ERROR: [youtube] _EJ7LCsxJsY: The page needs to be reloaded.`; its log explicitly shows `Downloading tv downgraded player API JSON` and `Downloading player b6fad11a-tv`.
- This matches upstream yt-dlp issue [#17389](https://github.com/yt-dlp/yt-dlp/issues/17389). The upstream source tag `2026.12.12` still defines authenticated defaults as `('tv_downgraded', 'web')`. A contributor/maintainer workaround in the issue recommends `--extractor-args "youtube:player_client=default,web_embedded"`, confirmed for VOD by the issue author at that time. This must be tested on the RE-SS-01 before integrating into the worker; also compare excluding `tv_downgraded`.
- Post-failure memory snapshot: MemTotal 919,040 kB; MemFree 217,964 kB; MemAvailable 347,808 kB (~340 MiB); Buffers 38,612 kB; Cached 115,936 kB; SReclaimable 42,556 kB. SwapTotal 458,748 kB; SwapFree 234,316 kB (about 219 MiB allocated). No OOM/killed-process messages appeared in dmesg.
- Process RSS / VmHWM (kB): Clash 79,984 / 141,760; dockerd 27,636 / 75,176; cloudflared 25,644 / 41,680; containerd 15,736 / 48,928; plugin manager Python 13,240 / 19,292.
- No yt-dlp/worker/QuickJS process was present at sampling time because the task had exited. Thus this does not represent active-download peak memory. Current evidence does not indicate an OOM event or prove the plugin caused high memory usage; collect an active-task snapshot and swap activity before changing memory parameters.
- Details and raw figures are tracked in [GitHub Issue #1](https://github.com/pxianghui/openwrt-yt-dlp-manager/issues/1).

### YouTube client workaround test — 2026-12-14

- Tested `--extractor-args "youtube:player_client=default,web_embedded" -F` against the same VOD. The command returned a format table (partial success; no final fatal reload error), but only ordinary media format 18 (MP4 640x360 muxed) was available; no 720p/1080p formats.
- The log still reports `tv_downgraded` and `web_embedded` player responses as `UNPLAYABLE`; both TV player-JS fetches also showed intermittent incomplete-read warnings. QuickJS ran and there was no final n-challenge-solving-failed warning.
- The subsequent web client had HTTPS formats skipped because URLs were missing / YouTube forced SABR. No PO Token provider is configured on the router.
- The official PO Token guide notes that web exposes only SABR formats and requires GVS PO Tokens, while web_embedded only works for embeddable videos. Thus this is not a high-quality download fix for the tested video/account.
- Next tests: force `web_safari` alone (check HLS formats) and `tv_samsung` alone with the existing cookie file; only evaluate adding a PO Token provider after measuring its RAM/process/storage cost.
- References: [yt-dlp Issue #17389](https://github.com/yt-dlp/yt-dlp/issues/17389), [PR #18135](https://github.com/yt-dlp/yt-dlp/pull/18135), [official PO Token guide](https://github.com/yt-dlp/yt-dlp/wiki/PO-Token-Guide).
- Detailed evidence added to [GitHub Issue #1](https://github.com/pxianghui/openwrt-yt-dlp-manager/issues/1).

### web_safari HLS format discovery — 2026-12-14

- A metadata-only test with `--extractor-args "youtube:player_client=web_safari" -F` returned HLS/m3u8 formats from 144p through 1080p. 1080p is format 96-0/96-1/96-2 (estimated ~2.88 GiB); 720p is 95-* (estimated ~1.55 GiB). The -2 variants are marked Traditional Chinese/original in the output.
- Format 18 remains progressive MP4 640x360. The web_safari formats include both video and audio codecs; likely muxed, but must verify with an actual sample download.
- QuickJS ran without a terminal challenge-solving failure. Some web_safari HTTPS formats were omitted because YouTube forced SABR, but HLS manifest retrieval succeeded. PO Token warnings in this output concern some subtitle languages, not the displayed HLS formats.
- HLS rows are marked Untested and their sizes are estimates. Next test is a test-mode native HLS sample using format 96-2 with `--downloader m3u8:native --test`, saved to the external disk. Only after success should worker client selection be changed to prefer web_safari for tested compatible VOD.
- Evidence and next tests added to [Issue #1](https://github.com/pxianghui/openwrt-yt-dlp-manager/issues/1).

### Native HLS test result — 2026-12-14

- A test-only download using `--extractor-args "youtube:player_client=web_safari" --downloader "m3u8:native" --test -f 96-2` failed before HLS segment download.
- The webpage request timed out once but succeeded on retry. Loading `b6fad11a-tv` then failed with `IncompleteRead: 845292 bytes read, 27135 more expected`; QuickJS n-challenge solving failed as a result.
- Because the challenge failed, YouTube omitted web_safari media URLs and only image/storyboard formats remained; yt-dlp ended with `Requested format is not available`.
- Thus native HLS download capability remains untested; this failure is upstream/player-JS transfer before HLS format selection, not evidence that native HLS itself requires FFmpeg or is unsupported.
- Next: repeat metadata/test-mode extraction with stronger retries and backoff. Consider testing the upstream-reported client list `web_safari,web_embedded,-tv_downgraded`, but validate against this video/account before implementing. Only attempt HLS segment test once format 96-2 is present again.
- Evidence added to [GitHub Issue #1](https://github.com/pxianghui/openwrt-yt-dlp-manager/issues/1).

### Repeated web_safari extraction test — 2026-12-14

- Repeated `-F` with web_safari, socket timeout 45s, retries 10, extractor retries 10. This run had no timeout, IncompleteRead, SSL EOF, or n-challenge-solver failure.
- QuickJS ran; web_safari player API request completed; HLS m3u8 manifest was retrieved.
- HLS formats were listed again from 144p to 1080p, including 96-2 (zh-Hant original, estimated ~2.88 GiB) and 95-2 (720p, estimated ~1.55 GiB).
- HTTPS/SABR formats remain unavailable in this response, but the HLS formats are present.
- This is a repeatable candidate path, but the HLS formats remain marked Untested. No media fragment has been downloaded yet; next gate is native HLS `--test` on 96-2 with fragment retries and concurrent memory sampling.
- See [Issue #1](https://github.com/pxianghui/openwrt-yt-dlp-manager/issues/1) for detailed acceptance steps.

### HLS native test retry — player JS still intermittently truncated, 2026-12-14

- The next `web_safari` HLS `--test -f 96-2` attempt used 45-second socket timeout, 10 network retries, 10 extractor retries, and 10 fragment retries.
- The webpage timed out once but recovered. The web_safari config response was truncated once at 360,957 bytes but retried successfully. The later `b6fad11a-tv` player JS response was truncated at 794,428 bytes with 77,999 bytes missing; QuickJS n-challenge then failed and yt-dlp had only image/storyboard formats. The requested HLS format 96-2 was absent.
- Fragment retries did not execute because extraction failed before HLS manifest/segment download. Native HLS is still untested.
- New transport hypothesis: verbose output reports only `Request Handlers: urllib`. yt-dlp 2026.12.12 optionally loads a higher-preference RequestsRH handler when supported `requests` and `urllib3` modules are installed. Run `opkg list` and import/version checks on the actual ImmortalWrt feed before installing. Then test the RequestsRH backend as an A/B transport experiment and measure memory impact. Do not install a potentially mismatched package or add curl_cffi without measuring dependencies and RSS.
- Official OpenWrt 24.10.5 aarch64_cortex-a53 index lists python3-requests 2.32.3-r2 and python3-urllib3 2.6.3-r1 (satisfy yt-dlp source minimums), but the router's own SNAPSHOT feed must be checked: https://downloads.openwrt.org/releases/24.10.5/packages/aarch64_cortex-a53/packages/ .
- Details recorded in [Issue #1](https://github.com/pxianghui/openwrt-yt-dlp-manager/issues/1).

### Requests backend A/B result — 2026-12-14

- Installed router-feed packages `python3-requests 2.32.3-r2` and `python3-urllib3 2.5.0-r1`; Python imports both successfully. These satisfy yt-dlp 2026.12.12's minimum supported versions (requests >= 2.32.2, urllib3 >= 2.0.2).
- yt-dlp now reports `Optional libraries: ... requests-2.32.3 ... urllib3-2.5.0 ...` and `Request Handlers: urllib, requests`; the Requests request handler is no longer omitted.
- Upstream source at the exact installed yt-dlp commit registers `requests_preference()` with score 100 for `RequestsRH`; the fallback urllib handler has no corresponding higher preference. For HTTP/HTTPS requests supported by both, the director therefore prefers Requests. This test is materially different from the previous urllib-only runs.
- Re-ran the same YouTube VOD format discovery with `youtube:player_client=web_safari`, QuickJS, the existing cookie file and OpenClash proxy. Extraction completed; the HLS/m3u8 table again listed formats from 144p through 1080p, including 95-2 (720p, estimated ~1.55 GiB) and 96-2 (1080p, estimated ~2.88 GiB). QuickJS completed and the HLS manifest was retrieved. Subtitle PO Token warnings remain unrelated to the listed video HLS formats.
- User-observed resource use during the format test: available memory began around 32% and reached a low point around 19%; CPU rose from about 9% to about 30%. These are user-observed percentages without a timestamped `/proc` sample, so treat them as indicative only; capture `MemAvailable`, process RSS/HWM, and swap activity during an actual fragment download before setting limits or deciding memory headroom.
- This result supports retaining the lightweight Requests/urllib3 dependency pair for the next experiment. It does not yet prove that Requests eliminates truncated responses, nor that HLS fragments can be downloaded successfully. The next gate is a small native-HLS test of format `96-2` to the external disk, with one worker only, retries enabled, and memory sampled while the transfer is active.
- Source: [yt-dlp 2026.12.12 RequestsRH implementation and preference](https://github.com/yt-dlp/yt-dlp/blob/0a046790f/yt_dlp/networking/_requests.py).


### Native HLS first-fragment test — 2026-12-14

- After installing the router-feed packages `python3-requests 2.32.3-r2` and `python3-urllib3 2.5.0-r1`, yt-dlp reports both request handlers (`urllib, requests`). The precise active handler has not been instrumented in this run, so record this as RequestsRH being available, not proof from this log alone that every request used it.
- Re-ran the web_safari / QuickJS extraction with the existing cookie file and OpenClash proxy. Player config, player API, player JS, QuickJS challenge solving and HLS manifest retrieval all completed successfully in this run.
- Selected format `96-2` (1080p HLS). The native HLS downloader reported 866 total fragments.
- yt-dlp first performed a temporary format-check sample under `/tmp`; it then wrote the `--test` sample to `/mnt/sdb1/yt-dlp/hls-test-_EJ7LCsxJsY.mp4`. Both progress reports reached 100%, and the final test file is about 1.0 MiB.
- In HLS test mode, yt-dlp downloads only the first fragment. This confirms that native HLS reached the media-transfer stage and transferred a fragment on the RE-SS-01 without FFmpeg. It does not prove that all 866 fragments can be downloaded or that a complete video file is valid/playable.
- yt-dlp warned: `Possible MPEG-TS in MP4 container or malformed AAC timestamps. Install ffmpeg to fix this automatically`. Test `--hls-use-mpegts` next and inspect the output container before selecting a default no-FFmpeg strategy.
- The surrounding shell reported exit code `127`, although the yt-dlp log reached 100% and the output file exists. The exact return-code capture sequence is not yet known; treat the yt-dlp exit code as unresolved and capture `$?` immediately after the yt-dlp invocation.
- User observed memory availability around 32% at start and 19% at the low point, with CPU roughly 9–30%. These are indicative observations, not process-level RSS/HWM or swap measurements.
- Tracking: [GitHub Issue #1 — native HLS first-fragment test](https://github.com/pxianghui/openwrt-yt-dlp-manager/issues/1#issuecomment-7689635252).

Next: repeat a one-fragment test with `--hls-use-mpegts --test`; capture the direct yt-dlp return code; then perform a controlled full download only after understanding the container warning. End-to-end download acceptance remains open.

### Playback verification of native HLS test sample — 2026-12-14

- The user opened `/mnt/sdb1/yt-dlp/hls-test-_EJ7LCsxJsY.mp4` (about 1.0 MiB, created by `--test`) and confirmed that it plays normally.
- Combined with the preceding native-HLS log reaching 100%, this confirms a playable first-fragment sample on the RE-SS-01 without FFmpeg. The MPEG-TS-in-MP4 / AAC timestamp warning did not prevent this sample from playing.
- Scope remains limited to the test sample: full 866-fragment download, complete duration, seek behavior, full-file integrity, and playback of the complete video are still unverified.
- Keep the warning visible for now; compare `--hls-use-mpegts` as a diagnostic, not as a blocker for the already playable sample.
- Next: controlled full download at a modest resolution, then 1080p if stable; capture direct yt-dlp exit status and active-download memory/process measurements.
- Tracking: [GitHub Issue #1 — playback verification](https://github.com/pxianghui/openwrt-yt-dlp-manager/issues/1).

### Full 360p HLS transfer — speed and memory samples, 2026-12-14

- The first full (non-test) 360p HLS download used format `93-2`, native HLS, `--concurrent-fragments 1`, web_safari, QuickJS, Requests/urllib handlers, and the OpenClash proxy. The supplied sample reached about 2.8%, fragment 23/866.
- Observed fragment rates were about 13–29 KiB/s; displayed ETA fluctuated around 2.5–3.5 hours. This is an in-progress snapshot, not the final average or final duration.
- The user reports CPU utilization is low during the sustained download. This suggests a network/request-throughput bottleneck rather than CPU saturation, but the exact bottleneck (CDN, proxy, route, or per-fragment concurrency) is not yet isolated.
- Memory sample: MemAvailable fell from 277,928 kB to a low of 117,204 kB while QuickJS RSS rose to 158,476 kB; QuickJS VmHWM reached 170,976 kB (~167 MiB). yt-dlp RSS was roughly 65–73 MiB at those samples and VmHWM reached 89,536 kB (~87 MiB).
- After QuickJS RSS dropped to 39,212 kB and the process exited, MemAvailable recovered to 234,092–282,972 kB. During the later sustained fragment-download samples, yt-dlp RSS was roughly 65–70 MiB. This supports a short-lived memory peak during JavaScript challenge solving, not sustained memory pressure throughout the HLS transfer.
- SwapFree moved from 237,752 kB to about 234,392 kB and then remained broadly stable. No conclusion about OOM or memory leaks is justified from this sample alone.
- The current test explicitly set `--concurrent-fragments 1`. yt-dlp supports `-N/--concurrent-fragments` for parallel HLS/DASH fragment downloading (default 1). Next performance experiment: compare concurrency 1 with 3, and then 4 if resource use and reliability permit; run only one task at a time.
- The full download remains in progress; final status, output size, complete-file integrity, and playback are still unverified.
- Tracking comment: [GitHub Issue #1 — transfer throughput and memory observations](https://github.com/pxianghui/openwrt-yt-dlp-manager/issues/1).
- Documentation: [yt-dlp download options](https://github.com/yt-dlp/yt-dlp#usage-and-options).

### N=1 full-download interruption — preparing N=3 test, 2026-12-14

- The full 360p HLS download reached about 5.7%, fragment 48/866. The last displayed fragment rate was 62.08 KiB/s; earlier rates fluctuated around 13–29 KiB/s.
- The user stopped the process; the wrapper reported `Terminated` and yt-dlp exit status `143`, consistent with SIGTERM (signal 15), not a yt-dlp network error.
- Since this was SIGTERM rather than a graceful SIGINT, check whether the `.part` and `.ytdl` resume state files remain before restarting. Preserve all partial files.
- Next: keep the identical output template and test `--concurrent-fragments 3` against the single-fragment baseline. Check the log for resume behavior and compare throughput, retries, MemAvailable, RSS/HWM and QuickJS peak. Do not run concurrent duplicate jobs.
- Full download is still incomplete; full-file integrity and playback are not yet verified.
- Tracking: [GitHub Issue #1 — interrupted N=1 run and N=3 test](https://github.com/pxianghui/openwrt-yt-dlp-manager/issues/1).

### N=3 retry — TLS EOF while fetching HLS manifest, 2026-12-14

- Before restarting, the user confirmed no old yt-dlp process remained and reported saved resume state: `full360-_EJ7LCsxJsY.mp4.part` (~16.1 MiB), `full360-_EJ7LCsxJsY.mp4.part-Frag49.part` (~217.2 KiB), and `full360-_EJ7LCsxJsY.mp4.ytdl` (70 bytes).
- The user changed `--concurrent-fragments` to 3 and restarted with the same output template. Webpage, web_safari config, player API, player JS, and QuickJS challenge succeeded.
- HLS m3u8 information retrieval then failed with `SSL: UNEXPECTED_EOF_WHILE_READING`; yt-dlp subsequently reported `Requested format is not available` and the attempt exited with status 1.
- This attempt stopped before HLS fragment transfer; it is not an N=3 throughput result and does not implicate concurrency. It is another instance of intermittent TLS EOF in the extraction/manifest path.
- Preserve the partial/resume files and re-check them after the failed run. Inspect `.ytdl` metadata, then retry the same N=3 script with the identical output path. If manifest TLS EOF recurs, isolate the manifest request/proxy/IPv4 transport before judging concurrency.
- Tracking: [GitHub Issue #1 — N=3 manifest TLS EOF](https://github.com/pxianghui/openwrt-yt-dlp-manager/issues/1).

### N=3 resume-state inspection — saved fragment index 48 confirmed, 2026-12-14

- After the N=3 retry failed during HLS manifest retrieval, the user confirmed there was no old yt-dlp process.
- Preserved files: `full360-_EJ7LCsxJsY.mp4.part` (~16.1 MiB), `full360-_EJ7LCsxJsY.mp4.part-Frag49.part` (~217.2 KiB), and `full360-_EJ7LCsxJsY.mp4.ytdl` (70 bytes).
- The sidecar JSON contains `downloader.current_fragment.index = 48`. This is the saved zero-based HLS fragment index around fragment 49/866; an incomplete Frag49 partial is also present. Do not delete or edit these files manually.
- Safe next action: retry `/tmp/run-ytdlp-full360.sh` unchanged (it is already configured for `--concurrent-fragments 3`) with the same output template; yt-dlp must first re-fetch the HLS manifest, then it can consult the sidecar and manage fragment resume.
- The N=3 throughput comparison remains pending until manifest retrieval succeeds and fragment transfer resumes.
- Tracking: [GitHub Issue #1 — saved resume state confirmed](https://github.com/pxianghui/openwrt-yt-dlp-manager/issues/1).

### N=3 resumed HLS throughput — 23.1% and resource observation, 2026-12-14

- The resumed 360p full HLS download advanced to 23.1%, around fragment 199–200 of 866.
- At this point the displayed aggregate rate was roughly 122–131 KiB/s with an ETA around 28 minutes. Earlier N=1 samples usually showed 13–29 KiB/s, although one later N=1 sample showed 62.08 KiB/s. Network conditions were not perfectly controlled, but N=3 is materially faster than the typical N=1 samples supplied so far.
- The user observed CPU usage around 12% and MemAvailable around 31% during this sustained transfer. This suggests CPU is not saturated and there is some memory headroom; earlier QuickJS memory peaks were short-lived during player challenge solving, not the sustained HLS download phase.
- This is the first meaningful N=3 throughput measurement: the previous N=3 attempt ended before fragment transfer because the HLS manifest request hit TLS EOF.
- Do not interrupt the current N=3 run. Let it finish and verify exit code, final size, and full-file playback. Then test N=4 with the same URL/client/proxy/retry configuration and a separate output filename. Increase beyond 4 only if it improves average speed without raising memory pressure, retries, or failure rate.
- yt-dlp supports parallel HLS/DASH fragment downloads through `--concurrent-fragments`; default is 1. Reference: https://github.com/yt-dlp/yt-dlp#usage-and-options.
- Full download and acceptance remain incomplete until the current file finishes and is verified.
- Tracking: [GitHub Issue #1 — N=3 throughput/resource observations](https://github.com/pxianghui/openwrt-yt-dlp-manager/issues/1).

### Full 360p HLS download completed — N=3, 2026-12-14

- The resumed full (non-test) 360p HLS download completed successfully with `--concurrent-fragments 3`.
- yt-dlp reported `100% of 270.58MiB in 00:50:54 at 90.72KiB/s` and exited with code `0`.
- FFmpeg was not installed. This establishes a successful complete HLS download for the tested VOD/format without FFmpeg.
- The output still emitted `Possible MPEG-TS in MP4 container or malformed AAC timestamps. Install ffmpeg to fix this automatically`. The warning did not cause a non-zero exit, but the complete output still needs playback, duration, A/V sync, seeking, and integrity verification. The earlier playable ~1 MiB `--test` sample does not prove the full file is playable.
- The completed-run average of 90.72 KiB/s is the N=3 baseline for subsequent comparisons. The mid-run 122–131 KiB/s readings were transient and should not be used as the full-run average.
- Resume state survived the prior SIGTERM interruption and manifest-fetch failure; after retry, the full download completed.
- Tracking: [GitHub Issue #1 — N=3 full HLS download completed](https://github.com/pxianghui/openwrt-yt-dlp-manager/issues/1).

Next: verify the complete 270.58 MiB file is playable for its full duration with audio/video sync and seeking; inspect file/container metadata if available. Then perform a separate N=4 comparison using the same video/format and unchanged other settings. Do not mark r8 ready until remaining LuCI/settings/log/security/cancellation acceptance criteria pass.

## r8 LuCI-first code and packaging audit — 2026-12-14

Current `main` was audited across the package Makefile, LuCI `overview.js`, Python common/manager/rpcd/worker modules, UCI defaults, ACL/menu, tests, README and GitHub Actions.

### Confirmed r8 work

- [ ] Align the actual LuCI worker with the tested YouTube route: use YouTube-specific `web_safari` player client, QuickJS when available, 45s socket timeout, retry/backoff for HTTP/extractor/fragments, native HLS where appropriate, and a separately configurable HLS/DASH fragment concurrency. Do not apply YouTube-specific extractor args to unrelated sites.
- [ ] Remove worker `--no-warnings` suppression while keeping logs bounded and credentials out of output.
- [ ] Add `python3-requests` and `python3-urllib3` to declared application runtime dependencies; the tested device currently needed manual installation of these packages to register RequestsRH.
- [ ] Distinguish `max_concurrent` (parallel tasks) from `fragment_concurrency` (parallel HLS/DASH fragments); default task concurrency remains conservative and UI warns about multiplied resource use.
- [ ] Add storage readiness reporting and pre-queue validation for existing mounted writable media storage; never silently create the target directory on flash.
- [ ] Hide `.part`, fragment partial, and `.ytdl` resume sidecars from the completed-file list; avoid offering deletion of active download artifacts; sort/select the newest files deterministically.
- [ ] Implement incremental live logs with offsets, close/terminal-state polling cleanup and scroll-aware following.
- [ ] Handle RPC promise failures consistently; refresh settings from backend save response; add QuickJS, requests/urllib3 and accurate FFmpeg capability status to environment panel.
- [x] File-transfer design decision: no browser-to-PC HTTP download endpoint is planned. Completed files remain on router-mounted storage and are transferred through separately configured Samba4 or WebDAV services.
- [ ] Expand tests for YouTube argv/profile, fragment concurrency, storage validation, sidecar filtering, log offsets and settings persistence; current JS check is syntax-only.
- [ ] Update README/architecture/install documentation from r4/r7 development statements after implementation is finalized.

### Multi-router install inventory

- Latest successful r7 build (workflow run 49213102129) produced two IPKs: `luci-app-yt-dlp-manager_0.2.0-r7_all.ipk` and `qjs-runtime_2026.06.04-r1_aarch64_cortex-a53.ipk`.
- The LuCI application package is architecture-independent (`all`). QuickJS is target-specific (`aarch64_cortex-a53`, built with the OpenWrt 24.10.5 musl SDK) and declares `libatomic`.
- yt-dlp is not bundled in either IPK; install a compatible yt-dlp executable separately. Cookie files are per-router credentials and must be copied separately with `chmod 600`.
- The app package currently declares `luci-base`, `rpcd`, `python3-light`, `python3-sqlite3`, `python3-urllib`, and `python3-uuid`. Add `python3-requests` and `python3-urllib3` for the tested Requests handler. QuickJS's `libatomic` is a package dependency; FFmpeg/ffprobe remain optional.
- Same CPU architecture is not sufficient proof of binary compatibility: verify `opkg print-architecture`, libc/ABI family, feed availability and compatible `libatomic` on each target. `all` app IPK is portable; qjs IPK is not universal across all aarch64 variants.

### CI baseline

- Static validation succeeded for `a88784e`: https://github.com/pxianghui/openwrt-yt-dlp-manager/actions/runs/49237742352. It validates syntax/unit tests and JavaScript parse, but not browser behavior.
- The latest target IPK build success was r7, not r8: https://github.com/pxianghui/openwrt-yt-dlp-manager/actions/runs/49213102129.
- No more unrelated-video CLI tests are required before r8 implementation. The next meaningful on-device acceptance run should be through the LuCI interface after r8 is built and installed.
- Detailed audit: [GitHub Issue #1](https://github.com/pxianghui/openwrt-yt-dlp-manager/issues/1).

## Cross-site video download compatibility — r8 design review (2026-12-14)

### Preserve yt-dlp's multi-site architecture

- Keep the downloader URL-agnostic: pass the submitted URL to yt-dlp, preserve site-specific extractors and the Generic extractor. Do not maintain an app-level hard-coded site allowlist. yt-dlp's official FAQ says Generic handles many unlisted/embedded sites and advises against disabling it; support is not guaranteed and changes as websites evolve.
- Apply YouTube client workarounds only through the `youtube:` extractor-argument namespace. It does not alter other site extractors and still applies if a generic page resolves to an embedded YouTube extractor. The tested `web_safari` route is proven for the tested VOD, not a guarantee for every YouTube live/playlist/auth case.
- Current `--js-runtimes quickjs` is additive in yt-dlp 2026.12.12: default runtime list includes Deno; priority order is Deno, Node, QuickJS, Bun. Keep QuickJS available without suppressing other installed runtimes. EJS is specifically the YouTube challenge solver; other site extractors may have their own JS/dependency needs.
- Generic network retry/socket options and HLS/DASH fragment concurrency can apply across extractors, but use conservative configurable defaults.

### HLS and downloader selection must remain extractor-aware

- Do not globally force `--downloader m3u8:native` for all websites. yt-dlp 2026.12.12 normally maps protocol `m3u8` to FFmpegFD; forcing native HLS can break streams with unsupported features. Native HLS explicitly does not support generic live HLS and delegates unsupported manifests to FFmpeg; recognized DRM formats fail. Use extractor-recommended downloader by default and a narrowly justified native-HLS compatibility profile where validated. If no FFmpeg is available, explain unsupported/live-HLS limitation rather than attempting DRM bypass.
- `--concurrent-fragments` is generic HLS/DASH fragment concurrency; distinguish it in settings from parallel task count.

### Format selection and FFmpeg

- Current no-FFmpeg selector `best`/`best[height<=N]` only picks a single muxed audio+video format. This is the safe choice to avoid silently creating silent video, but sites that expose only separate adaptive video/audio formats may fall back to lower-resolution combined streams or fail. With FFmpeg, separate best video/audio can be merged.
- Add an explicit actionable message when no compatible muxed format is available without FFmpeg. Do not silently switch to video-only. Show actual selected format/resolution/container where possible.
- FFmpeg/ffprobe should remain optional packages rather than hard requirements for all installations; describe that they enable higher-quality split-stream merging, audio extraction/conversion and some live-HLS cases.

### General cookie/auth support

- Generalize the UI from “YouTube Cookies” to “网站 Cookies（Netscape 格式）” and preserve `/etc/yt-dlp-manager/youtube-cookies.txt` as a migration fallback. `--cookies` is not YouTube-specific; a Netscape cookie jar may contain multiple domains and HTTP cookie scoping determines which host receives each cookie.
- Keep cookie file root-owned and mode 0600; never expose values in page/logs. Warn that browser-wide exports may contain credentials for many websites. Per-domain/per-account cookie profiles can be a future enhancement.
- Handle authentication/captcha/geo restrictions as supported-extractor-specific requirements. If a site requires unavailable account flows or dependencies, present the extractor error; do not claim universal downloads.

### Cross-site r8 acceptance (no extra CLI video tests required before implementation)

- [ ] Preserve default extractor registry and Generic extractor; add tests that no `--ies` restrictions or other global site exclusions are passed.
- [ ] Add tests that YouTube `player_client=web_safari` is namespaced to YouTube and does not override other sites.
- [ ] Confirm QuickJS is additive and optional; do not disable Deno/Node if installed.
- [ ] Do not globally force native HLS for all websites/live streams.
- [ ] Add generic retry/socket defaults and configurable fragment concurrency.
- [ ] Add unit tests for muxed-only, split A/V with FFmpeg, and split-only without FFmpeg; return clear merge-required message.
- [ ] Generalize cookie wording/path with backward compatibility and strict permissions; ensure no cookie values in UI/log.
- [ ] Show environment capabilities for yt-dlp, JS runtime, ffmpeg/ffprobe, Requests/urllib3, cookie file and storage.
- [ ] Classify common extractor errors: unsupported URL, login/cookie required, no compatible format, FFmpeg required for merge, unsupported live HLS, DRM-protected.

References: [supported sites](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md); [Generic extractor FAQ](https://github.com/yt-dlp/yt-dlp/wiki/FAQ); [2026.12.12 options/runtime defaults](https://github.com/yt-dlp/yt-dlp/blob/0a046790f/yt_dlp/options.py); [downloader selection](https://github.com/yt-dlp/yt-dlp/blob/0a046790f/yt_dlp/downloader/__init__.py); [native HLS limitations](https://github.com/yt-dlp/yt-dlp/blob/0a046790f/yt_dlp/downloader/hls.py); [EJS runtime guide](https://github.com/yt-dlp/yt-dlp/wiki/EJS); [cookie FAQ](https://github.com/yt-dlp/yt-dlp/wiki/FAQ#how-do-i-pass-cookies-to-yt-dlp).

Detailed discussion: [GitHub Issue #1 — cross-site compatibility review](https://github.com/pxianghui/openwrt-yt-dlp-manager/issues/1).

## r8 implementation checkpoint — 2026-12-14

Implementation is now staged on branch r8-development. This is a code checkpoint, not a release/acceptance sign-off.

### Implemented in the branch (pending CI and device verification)

- [x] The worker now uses the RE-SS-01-tested YouTube extractor profile: youtube:player_client=web_safari, optional QuickJS, generic retry/backoff, 45-second socket timeout, and native HLS only for YouTube URLs when FFmpeg is absent.
- [x] Other websites remain URL-agnostic through yt-dlp's normal site extractors and Generic extractor. No site allowlist or global extractor restriction was added.
- [x] For non-YouTube sites without FFmpeg, retry once with native HLS only when the first attempt fails specifically because FFmpeg is missing; do not force native HLS on the first attempt for every site.
- [x] Added fragment_concurrency (default 3, permitted range 1–4), distinct from max_concurrent whole-task concurrency.
- [x] Removed --no-warnings so yt-dlp warnings are retained in the bounded task log.
- [x] Declared python3-requests and python3-urllib3 as package runtime dependencies.
- [x] Added storage readiness checks for existing mounted directories, path confinement, write probes, and free space before saving settings or queueing tasks. No media directory is created by the installer.
- [x] Hide partial, fragment, hidden and active-download files from the completed-file list; protect resume sidecars and active outputs from the delete API.
- [x] Added byte-offset log reads, 2-second incremental LuCI log polling, scroll-aware following, and cleanup on modal close or terminal task state.
- [x] Added environment/storage diagnostics for yt-dlp, QuickJS, Requests, urllib3, FFmpeg/ffprobe, cookie-file status, and mounted storage.
- [x] Generalized cookie file to /etc/yt-dlp-manager/cookies.txt with the previous youtube-cookies.txt path as a fallback; enforce Netscape format, restrictive mode, and root ownership when run as root.
- [x] Updated README and architecture documentation for the current r8 design and installation inventory.

### Validation still required

- [x] Validate source workflow passed on final source/workflow head `a5529337a34c8915e8c0c0172aec1e644b497b21`: 34 Python unit tests, Python compile, JSON metadata, shell syntax, and LuCI JavaScript syntax all passed.
- [ ] Run the OpenWrt 24.10.5 aarch64_cortex-a53 SDK build and verify exactly the expected LuCI and optional QuickJS IPKs are produced.
- [ ] Install r8 on the RE-SS-01 and perform LuCI-only acceptance for settings persistence, storage preflight, live logs, progress, cancellation and resume.
- [ ] Verify full playback, duration, A/V sync and seeking for the completed 270.58 MiB sample file.
- [ ] Verify rpcd ACL behavior and cookie permissions on the device.
- [ ] Confirm that removing the browser view or closing the browser does not interrupt a worker.

### Scope boundaries

- No additional unrelated-video CLI tests are needed before the LuCI acceptance stage.
- Browser-to-PC HTTP streaming is intentionally out of scope, not a pending feature. Completed files remain on configured router storage and are accessed through separately configured Samba4 or WebDAV shares.
- FFmpeg remains optional, not a hard dependency. Adaptive stream merging and audio extraction require a compatible FFmpeg/ffprobe installation.
- Do not tag or publish r8 until CI, SDK build, and target-device LuCI acceptance have passed.


### LuCI responsiveness and upgrade-safety remediation — 2026-12-14

- [x] Decouple task-table refresh from environment checks and completed-file scans; task rows refresh every 2 seconds, status every 15 seconds, and files every 30 seconds.
- [x] Prevent overlapping front-end refresh requests and reduce log-modal polling to every 3 seconds.
- [x] Move optional-tool version probes off the status RPC path and cache results for 10 minutes.
- [x] Make periodic file listing read-only; storage write probes are reserved for settings and task preflight.
- [x] Read UCI settings in one process rather than spawning one process per configuration key.
- [x] Declare `/etc/config/yt-dlp-manager` as a package conffile to preserve user settings across package upgrades.
- [ ] Run CI and SDK build for package release r9, then repeat LuCI page-load, live progress, completion-state, and settings-persistence checks on RE-SS-01.
