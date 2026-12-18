import json
import os
import tempfile
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "files"))
import worker
import manager
from common import connect_db


class WorkerCommandTests(unittest.TestCase):
    @patch("worker.shutil.which")
    def test_video_command_uses_argv_and_no_shell(self, which):
        which.return_value = "/usr/bin/yt-dlp"
        task = {
            "url": "https://example.com/video?x=1&y=2",
            "mode": "video", "quality": "720", "playlist": 0,
            "subtitles": 1, "thumbnail": 1, "audio_format": "mp3"
        }
        command = worker.build_command(task, {"proxy": ""}, "/mnt/disk/videos")
        self.assertEqual(command[0], "/usr/bin/yt-dlp")
        self.assertEqual(command[command.index("--print") + 1], "after_move:filepath")
        self.assertIn("--no-playlist", command)
        self.assertIn("--write-subs", command)
        self.assertIn("--write-thumbnail", command)
        self.assertEqual(command[-2], "--")
        self.assertEqual(command[-1], task["url"])
        self.assertIsInstance(command, list)

    @patch("worker.shutil.which")
    def test_command_enables_quickjs_when_qjs_is_available(self, which):
        which.side_effect = lambda name: {
            "yt-dlp": "/usr/bin/yt-dlp",
            "qjs": "/usr/bin/qjs"
        }.get(name)
        task = {
            "url": "https://example.com/video", "mode": "video",
            "quality": "best", "playlist": 0, "subtitles": 0,
            "thumbnail": 0, "audio_format": "mp3"
        }
        command = worker.build_command(task, {"proxy": ""}, "/mnt/disk/videos")
        self.assertIn("--js-runtimes", command)
        self.assertEqual(command[command.index("--js-runtimes") + 1], "quickjs")

    @patch("worker.shutil.which")
    def test_command_uses_private_youtube_cookie_file(self, which):
        which.side_effect = lambda name: {
            "yt-dlp": "/usr/bin/yt-dlp",
            "qjs": "/usr/bin/qjs"
        }.get(name)
        with tempfile.TemporaryDirectory() as state:
            cookie_path = os.path.join(state, "youtube-cookies.txt")
            with open(cookie_path, "w", encoding="utf-8") as handle:
                handle.write("# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t0\tTEST\tVALUE\n")
            os.chmod(cookie_path, 0o600)
            task = {
                "url": "https://www.youtube.com/watch?v=example", "mode": "video",
                "quality": "best", "playlist": 0, "subtitles": 0,
                "thumbnail": 0, "audio_format": "mp3"
            }
            with patch.dict(os.environ, {"YTDLPM_STATE_DIR": state}):
                command = worker.build_command(task, {"proxy": ""}, "/mnt/disk/videos")
        self.assertIn("--cookies", command)
        self.assertEqual(command[command.index("--cookies") + 1], cookie_path)
        self.assertNotIn("youtube:player_client=web_safari", command)

    @patch("worker.shutil.which")
    def test_command_rejects_insecure_youtube_cookie_file(self, which):
        which.side_effect = lambda name: "/usr/bin/yt-dlp" if name == "yt-dlp" else None
        with tempfile.TemporaryDirectory() as state:
            cookie_path = os.path.join(state, "youtube-cookies.txt")
            with open(cookie_path, "w", encoding="utf-8") as handle:
                handle.write("# Netscape HTTP Cookie File\n")
            os.chmod(cookie_path, 0o644)
            task = {
                "url": "https://example.com/video", "mode": "video",
                "quality": "best", "playlist": 0, "subtitles": 0,
                "thumbnail": 0, "audio_format": "mp3"
            }
            with patch.dict(os.environ, {"YTDLPM_STATE_DIR": state}):
                with self.assertRaisesRegex(RuntimeError, "chmod 600"):
                    worker.build_command(task, {"proxy": ""}, "/mnt/disk/videos")

    @patch("worker.shutil.which")
    def test_common_retry_profile_and_fragment_concurrency_are_applied(self, which):
        which.side_effect = lambda name: "/usr/bin/yt-dlp" if name == "yt-dlp" else None
        task = {
            "url": "https://example.org/video", "mode": "video",
            "quality": "best", "playlist": 0, "subtitles": 0,
            "thumbnail": 0, "audio_format": "mp3"
        }
        command = worker.build_command(task, {"proxy": "", "fragment_concurrency": 4}, "/mnt/disk/videos")
        self.assertEqual(command[command.index("--socket-timeout") + 1], "45")
        self.assertEqual(command[command.index("--concurrent-fragments") + 1], "4")
        self.assertEqual(command[command.index("--retries") + 1], "10")
        self.assertEqual(command[command.index("--extractor-retries") + 1], "10")
        self.assertEqual(command[command.index("--fragment-retries") + 1], "10")
        self.assertNotIn("--no-warnings", command)

    @patch("worker.shutil.which")
    def test_youtube_profile_is_namespaced_and_native_hls_is_not_global(self, which):
        which.side_effect = lambda name: "/usr/bin/yt-dlp" if name == "yt-dlp" else None
        common = {
            "mode": "video", "quality": "360", "playlist": 0,
            "subtitles": 0, "thumbnail": 0, "audio_format": "mp3"
        }
        with patch("worker.cookie_file", return_value=None):
            youtube = worker.build_command(dict(common, url="https://www.youtube.com/watch?v=example"), {}, "/mnt/disk/videos")
            other = worker.build_command(dict(common, url="https://video.example.org/watch/1"), {}, "/mnt/disk/videos")
        self.assertIn("youtube:player_client=web_safari", youtube)
        self.assertIn("--downloader", youtube)
        self.assertEqual(youtube[youtube.index("--downloader") + 1], "m3u8:native")
        self.assertNotIn("youtube:player_client=web_safari", other)
        self.assertNotIn("--downloader", other)

    @patch("worker.shutil.which")
    def test_youtube_native_hls_is_not_forced_when_ffmpeg_is_installed(self, which):
        which.side_effect = lambda name: {
            "yt-dlp": "/usr/bin/yt-dlp",
            "ffmpeg": "/usr/bin/ffmpeg",
            "ffprobe": "/usr/bin/ffprobe"
        }.get(name)
        task = {
            "url": "https://youtu.be/example", "mode": "video",
            "quality": "best", "playlist": 0, "subtitles": 0,
            "thumbnail": 0, "audio_format": "mp3"
        }
        command = worker.build_command(task, {}, "/mnt/disk/videos")
        self.assertNotIn("--downloader", command)

    def test_generic_hls_fallback_is_triggered_only_for_missing_ffmpeg(self):
        self.assertTrue(worker.missing_ffmpeg_error("ERROR: ffmpeg not found"))
        self.assertTrue(worker.missing_ffmpeg_error("FFmpeg is not installed"))
        self.assertFalse(worker.missing_ffmpeg_error("HTTP Error 403: Forbidden"))
        self.assertFalse(worker.missing_ffmpeg_error("ffmpeg exited with code 1"))

    def test_native_hls_fallback_options_are_before_url_separator(self):
        command = ["yt-dlp", "--format", "best", "--", "https://video.example/watch"]
        fallback = worker.native_hls_fallback_command(command)
        self.assertEqual(
            fallback,
            ["yt-dlp", "--format", "best", "--downloader", "m3u8:native",
             "--", "https://video.example/watch"]
        )

    def test_log_redaction_removes_cookie_and_authorization_values(self):
        line = "Cookie: session-secret; Authorization: Bearer secret-token"
        sanitized = worker.sanitize_log_line(line)
        self.assertNotIn("session-secret", sanitized)
        self.assertNotIn("secret-token", sanitized)
        self.assertIn("[REDACTED]", sanitized)

    @patch("worker.append_log")
    @patch("worker.subprocess.Popen")
    def test_execute_command_redacts_sensitive_headers_before_log_write(self, popen, append_log):
        class FakeStream:
            def __iter__(self):
                return iter(["Cookie: session-secret\n", "Authorization: Bearer secret-token\n"])
            def close(self):
                pass
        process = popen.return_value
        process.stdout = FakeStream()
        process.wait.return_value = 1
        result = worker.execute_command(["yt-dlp", "--", "https://example.com"], "task-id", "/tmp/task.log")
        self.assertEqual(result[0], 1)
        persisted = "\n".join(call.args[1] for call in append_log.call_args_list)
        self.assertNotIn("session-secret", persisted)
        self.assertNotIn("secret-token", persisted)
        self.assertEqual(persisted.count("[REDACTED]"), 2)

    def test_format_and_site_failure_messages_are_actionable(self):
        message = worker.friendly_error("ERROR: Requested format is not available", False, "video")
        self.assertIn("FFmpeg", message)
        self.assertIn("合并", message)
        self.assertIn("DRM", worker.friendly_error("DRM protected media", False, "video"))

    @patch("worker.shutil.which")
    def test_video_without_ffmpeg_uses_single_muxed_format(self, which):
        which.side_effect = lambda name: "/usr/bin/yt-dlp" if name == "yt-dlp" else None
        task = {
            "url": "https://example.com/video", "mode": "video",
            "quality": "720", "playlist": 0, "subtitles": 0,
            "thumbnail": 0, "audio_format": "mp3"
        }
        command = worker.build_command(task, {"proxy": ""}, "/mnt/disk/videos")
        self.assertEqual(command[command.index("--format") + 1], "best[height<=720]")

    @patch("worker.shutil.which")
    def test_video_with_ffmpeg_keeps_resolution_cap(self, which):
        which.side_effect = lambda name: {
            "yt-dlp": "/usr/bin/yt-dlp",
            "ffmpeg": "/usr/bin/ffmpeg",
            "ffprobe": "/usr/bin/ffprobe"
        }.get(name)
        task = {
            "url": "https://example.com/video", "mode": "video",
            "quality": "720", "playlist": 0, "subtitles": 0,
            "thumbnail": 0, "audio_format": "mp3"
        }
        command = worker.build_command(task, {"proxy": ""}, "/mnt/disk/videos")
        selector = command[command.index("--format") + 1]
        self.assertEqual(selector, "bv*[height<=720]+ba/b[height<=720]")
        self.assertNotIn("/best", selector)

    @patch("worker.shutil.which")
    def test_audio_requires_ffmpeg(self, which):
        which.side_effect = lambda name: "/usr/bin/yt-dlp" if name == "yt-dlp" else None
        task = {
            "url": "https://example.com/video", "mode": "audio",
            "quality": "best", "playlist": 0, "subtitles": 0,
            "thumbnail": 0, "audio_format": "mp3"
        }
        with self.assertRaisesRegex(RuntimeError, "FFmpeg"):
            worker.build_command(task, {"proxy": ""}, "/mnt/disk/videos")

    @patch("worker.read_task")
    @patch("worker.time.sleep", return_value=None)
    @patch("worker.os.getpid", return_value=4321)
    def test_worker_waits_until_manager_records_pid(self, getpid, sleep, read_task):
        read_task.side_effect = [
            {"status": "queued", "worker_pid": None},
            {"status": "running", "worker_pid": 4321}
        ]
        self.assertTrue(worker.wait_for_registration("task-id", timeout=1))
        self.assertEqual(read_task.call_count, 2)

    @patch("worker.read_task", return_value={"status": "cancelled", "worker_pid": None})
    @patch("worker.os.getpid", return_value=4321)
    def test_worker_exits_if_cancelled_before_start(self, getpid, read_task):
        self.assertFalse(worker.wait_for_registration("task-id", timeout=1))


class WorkerRunIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.state = os.path.join(self.temp.name, "state")
        self.config = os.path.join(self.temp.name, "config.json")
        self.download_dir = os.path.join(self.temp.name, "downloads")
        os.mkdir(self.download_dir)
        self.fake_ytdlp = os.path.join(self.temp.name, "yt-dlp")
        with open(self.fake_ytdlp, "w", encoding="utf-8") as handle:
            handle.write("#!" + sys.executable + "\n")
            payload = {
                "status": "downloading",
                "downloaded_bytes": 512,
                "total_bytes": 1024,
                "speed": 128,
                "eta": 4,
                "filename": "test-video.mp4"
            }
            handle.write("print(" + repr(worker.PROGRESS_PREFIX + json.dumps(payload)) + ")\n")
        os.chmod(self.fake_ytdlp, 0o755)
        with open(self.config, "w", encoding="utf-8") as handle:
            json.dump({
                "download_dir": "/mnt/test-media",
                "max_concurrent": 1,
                "max_history": 100,
                "proxy": ""
            }, handle)
        os.environ["YTDLPM_STATE_DIR"] = self.state
        os.environ["YTDLPM_TEST_CONFIG"] = self.config
        self.storage_check = patch("manager.require_storage_ready", return_value=self.download_dir)
        self.storage_check.start()
        self.task_id = manager.api_add({"url": "https://example.com/fake-video"})["id"]

    def tearDown(self):
        os.environ.pop("YTDLPM_STATE_DIR", None)
        os.environ.pop("YTDLPM_TEST_CONFIG", None)
        self.storage_check.stop()
        self.temp.cleanup()

    @patch("worker.append_log")
    @patch("worker.update_task")
    @patch("worker.read_task")
    @patch("worker.execute_command", side_effect=[(1, "ERROR: ffmpeg not found"), (0, "download complete")])
    @patch("worker.build_command", return_value=["yt-dlp", "--format", "best", "--", "https://video.example/watch"])
    @patch("worker.task_log_path", return_value="/tmp/fake-ytdlp-manager.log")
    @patch("worker.shutil.disk_usage")
    @patch("worker.has_storage_mount", return_value=True)
    @patch("worker.validate_download_dir")
    @patch("worker.shutil.which")
    @patch("worker.get_config", return_value={"download_dir": "/mnt/test-media"})
    def test_run_retries_generic_hls_with_native_downloader_when_ffmpeg_is_missing(
            self, get_config, which, validate_dir, mounted, disk_usage,
            task_log_path, build_command, execute_command, read_task, update_task, append_log):
        from types import SimpleNamespace
        which.side_effect = lambda name: "/usr/bin/yt-dlp" if name == "yt-dlp" else None
        validate_dir.return_value = self.download_dir
        disk_usage.return_value = SimpleNamespace(free=2 * 1024 * 1024 * 1024)
        read_task.side_effect = [
            {"url": "https://video.example/watch", "mode": "video", "playlist": 0},
            {"status": "running"}
        ]

        worker.run(self.task_id)

        self.assertEqual(execute_command.call_count, 2)
        retry = execute_command.call_args_list[1].args[0]
        self.assertEqual(retry[-2:], ["--", "https://video.example/watch"])
        self.assertEqual(retry[retry.index("--downloader") + 1], "m3u8:native")
        self.assertLess(retry.index("--downloader"), retry.index("--"))

    @patch("worker.shutil.disk_usage")
    @patch("worker.has_storage_mount", return_value=True)
    @patch("worker.validate_download_dir")
    @patch("worker.shutil.which")
    def test_fake_ytdlp_progress_and_completion(self, which, validate_dir, mounted, disk_usage):
        from types import SimpleNamespace
        which.side_effect = lambda name: self.fake_ytdlp if name == "yt-dlp" else None
        validate_dir.return_value = self.download_dir
        disk_usage.return_value = SimpleNamespace(free=2 * 1024 * 1024 * 1024)

        events = []
        original_append_log = worker.append_log
        original_update_task = worker.update_task

        def track_append_log(path, line):
            original_append_log(path, line)
            if line == "下载完成":
                events.append(("log", line))

        def track_update_task(task_id, **values):
            if values.get("status") in ("completed", "failed", "cancelled"):
                events.append(("terminal", values["status"]))
            return original_update_task(task_id, **values)

        with patch.object(worker, "append_log", side_effect=track_append_log):
            with patch.object(worker, "update_task", side_effect=track_update_task):
                worker.run(self.task_id)

        self.assertEqual(events, [("log", "下载完成"), ("terminal", "completed")])
        with connect_db() as db:
            task = db.execute("SELECT * FROM tasks WHERE id=?", (self.task_id,)).fetchone()
        self.assertEqual(task["status"], "completed")
        self.assertEqual(task["downloaded_bytes"], 512)
        self.assertEqual(task["total_bytes"], 1024)
        self.assertEqual(task["filename"], "test-video.mp4")
        with open(worker.task_log_path(self.task_id), "r", encoding="utf-8") as handle:
            self.assertIn("下载完成", handle.read())


if __name__ == "__main__":
    unittest.main()
