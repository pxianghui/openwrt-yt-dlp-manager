import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "files"))
from unittest.mock import patch

from common import (validate_url, validate_download_dir, validate_proxy, storage_status, list_files,
                    validate_task, executable_version, get_config, EXECUTABLE_VERSION_TIMEOUT)


class ValidationTests(unittest.TestCase):
    @patch("common.shutil.which", return_value="/usr/bin/yt-dlp")
    @patch("common.subprocess.run")
    def test_executable_version_allows_slow_python_zipimport_startup(self, run, which):
        run.return_value.returncode = 0
        run.return_value.stdout = "2026.12.12\n"

        result = executable_version("yt-dlp", ["--version"])

        self.assertEqual(result, {"installed": True, "version": "2026.12.12"})
        self.assertEqual(run.call_args.kwargs["timeout"], 20)
        self.assertEqual(EXECUTABLE_VERSION_TIMEOUT, 20)

    def test_accepts_http_and_https(self):
        self.assertEqual(validate_url("https://example.com/video"), "https://example.com/video")
        self.assertEqual(validate_url("http://example.com/a"), "http://example.com/a")

    def test_rejects_unsafe_schemes_and_controls(self):
        for value in ("file:///etc/passwd", "ftp://example.com/x", "--help", "https://x.com/\n--exec"):
            with self.assertRaises(ValueError):
                validate_url(value)

    def test_rejects_url_credentials(self):
        with self.assertRaises(ValueError):
            validate_url("https://user:pass@example.com/video")

    def test_download_directory_is_mount_rooted(self):
        self.assertEqual(validate_download_dir("/mnt/storage/ytdlp"), "/mnt/storage/ytdlp")
        for value in ("relative/path", "/tmp/downloads", "/var/run/ytdlp", "/", "/mnt/../etc", "/mnt/bad\x7fname"):
            with self.assertRaises(ValueError):
                validate_download_dir(value)

    def test_storage_status_requires_a_mount_and_writable_directory(self):
        import tempfile
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as path:
            with (
                patch("common.validate_download_dir", return_value=path),
                patch("common.has_storage_mount", return_value=True),
                patch("common.shutil.disk_usage", return_value=SimpleNamespace(free=2 * 1024 * 1024 * 1024))
            ):
                status = storage_status(path)
            self.assertTrue(status["ready"])
            self.assertTrue(status["mounted"])
            self.assertTrue(status["writable"])
        with (
            patch("common.validate_download_dir", return_value="/mnt/missing"),
            patch("common.os.path.isdir", return_value=False)
        ):
            status = storage_status("/mnt/missing")
        self.assertFalse(status["ready"])
        self.assertIn("目录不存在", status["reason"])

    def test_file_listing_hides_resume_sidecars_and_returns_newest(self):
        import tempfile
        with tempfile.TemporaryDirectory() as path:
            for name in ("older.mp4", "newest.mp4", "newest.mp4.part",
                         "newest.mp4.ytdl", "newest.mp4.part-Frag5.part", ".hidden"):
                with open(os.path.join(path, name), "w", encoding="utf-8") as handle:
                    handle.write(name)
            os.utime(os.path.join(path, "older.mp4"), (100, 100))
            os.utime(os.path.join(path, "newest.mp4"), (200, 200))
            with patch.dict(os.environ, {"YTDLPM_STATE_DIR": os.path.join(path, "state")}):
                with (
                    patch("common.validate_download_dir", return_value=path),
                    patch("common.storage_status", return_value={"ready": True})
                ):
                    files = list_files(1)
            self.assertEqual([item["name"] for item in files], ["newest.mp4"])


    @patch("common.subprocess.run")
    def test_get_config_reads_all_uci_values_with_one_process(self, run):
        run.return_value.returncode = 0
        run.return_value.stdout = "\n".join([
            "yt-dlp-manager.main=core",
            "yt-dlp-manager.main.download_dir='/mnt/sdb1/yt-dlp'",
            "yt-dlp-manager.main.max_concurrent='2'",
            "yt-dlp-manager.main.fragment_concurrency='4'",
            "yt-dlp-manager.main.proxy='http://127.0.0.1:7890'",
            "yt-dlp-manager.main.max_history='150'"
        ])
        with patch.dict(os.environ, {"YTDLPM_TEST_CONFIG": ""}):
            config = get_config()
        self.assertEqual(run.call_count, 1)
        self.assertEqual(config["download_dir"], "/mnt/sdb1/yt-dlp")
        self.assertEqual(config["max_concurrent"], 2)
        self.assertEqual(config["fragment_concurrency"], 4)
        self.assertEqual(config["proxy"], "http://127.0.0.1:7890")
        self.assertEqual(config["max_history"], 150)

    def test_file_listing_can_reuse_already_loaded_config(self):
        import tempfile
        with tempfile.TemporaryDirectory() as path:
            with patch("common.get_config", side_effect=AssertionError("unexpected UCI read")):
                with (
                    patch("common.validate_download_dir", return_value=path),
                    patch("common.storage_status", return_value={"ready": True})
                ):
                    self.assertEqual(list_files(10, config={"download_dir": path}), [])

    def test_proxy_allowlist(self):
        self.assertEqual(validate_proxy("socks5h://127.0.0.1:1080"), "socks5h://127.0.0.1:1080")
        for value in ("file:///tmp/a", "http://user:pass@proxy:8080"):
            with self.assertRaises(ValueError):
                validate_proxy(value)

    def test_task_option_allowlist(self):
        result = validate_task({"url": "https://example.com/v", "mode": "audio", "audio_format": "m4a"})
        self.assertEqual(result["mode"], "audio")
        with self.assertRaises(ValueError):
            validate_task({"url": "https://example.com/v", "mode": "shell"})


if __name__ == "__main__":
    unittest.main()
