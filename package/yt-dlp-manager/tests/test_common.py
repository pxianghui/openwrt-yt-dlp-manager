import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "files"))
from unittest.mock import patch

from common import (validate_url, validate_download_dir, validate_proxy, storage_status, list_files,
                    validate_task, executable_version, get_config, EXECUTABLE_VERSION_TIMEOUT,
                    webdav_status, webdav_directory_url, validate_webdav_path, webdav_uri_path)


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
            "yt-dlp-manager.main.webdav_port='8765'",
            "yt-dlp-manager.main.proxy='http://127.0.0.1:7890'",
            "yt-dlp-manager.main.max_history='150'"
        ])
        with patch.dict(os.environ, {"YTDLPM_TEST_CONFIG": ""}):
            config = get_config()
        self.assertEqual(run.call_count, 1)
        self.assertEqual(config["download_dir"], "/mnt/sdb1/yt-dlp")
        self.assertEqual(config["max_concurrent"], 2)
        self.assertEqual(config["fragment_concurrency"], 4)
        self.assertEqual(config["webdav_port"], 8765)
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


    def test_webdav_status_uses_lan_ip_and_configured_port(self):
        with (
            patch("common.lan_ipv4_address", return_value="192.168.6.1"),
            patch("common.http.client.HTTPConnection") as connect
        ):
            response = connect.return_value.getresponse.return_value
            response.status = 207
            response.getheaders.return_value = [("DAV", "1")]
            status = webdav_status({"webdav_port": 6086, "download_dir": "/mnt/sdb1/yt-dlp"})
        self.assertTrue(status["ready"])
        self.assertEqual(status["host"], "192.168.6.1")
        self.assertEqual(status["port"], 6086)
        self.assertEqual(status["base_url"], "http://192.168.6.1:6086/")
        connect.assert_called_once_with("192.168.6.1", 6086, timeout=0.6)
        connect.return_value.request.assert_called_once_with(
            "PROPFIND", "/yt-dlp/",
            body='<?xml version="1.0" encoding="utf-8"?><D:propfind xmlns:D="DAV:"><D:allprop/></D:propfind>',
            headers={"Depth": "0", "Content-Type": "application/xml"})
        connect.return_value.close.assert_called_once()

    def test_webdav_status_probes_explicit_webdav_alias(self):
        with (
            patch("common.lan_ipv4_address", return_value="192.168.6.1"),
            patch("common.http.client.HTTPConnection") as connect
        ):
            response = connect.return_value.getresponse.return_value
            response.status = 207
            response.getheaders.return_value = [("DAV", "1")]
            status = webdav_status({
                "webdav_port": 6086,
                "download_dir": "/mnt/usb/yt-dlp",
                "webdav_path": "/shared/media"
            })
        self.assertTrue(status["ready"])
        self.assertEqual(connect.return_value.request.call_args.args[1], "/shared/media/")

    def test_webdav_status_rejects_non_webdav_http_listener(self):
        with (
            patch("common.lan_ipv4_address", return_value="192.168.6.1"),
            patch("common.http.client.HTTPConnection") as connect
        ):
            response = connect.return_value.getresponse.return_value
            response.status = 404
            response.getheaders.return_value = [("DAV", "1"), ("Allow", "OPTIONS, PROPFIND")]
            status = webdav_status({"webdav_port": 6086, "download_dir": "/mnt/sdb1/yt-dlp"})
        self.assertFalse(status["ready"])
        self.assertIn("未确认", status["reason"])

    def test_webdav_directory_url_uses_webdav_uri_not_filesystem_path(self):
        config = {"download_dir": "/mnt/sdb1/yt-dlp"}
        status = {"ready": True, "base_url": "http://192.168.6.1:6086/"}
        with (
            patch("common.validate_download_dir", return_value="/mnt/sdb1/yt-dlp"),
            patch("common.os.path.isdir", return_value=True),
            patch("common.os.path.islink", return_value=False),
            patch("common.os.path.realpath", return_value="/mnt/sdb1/yt-dlp"),
            patch("common.has_storage_mount", return_value=True)
        ):
            url = webdav_directory_url(config=config, status=status)
        self.assertEqual(url, "http://192.168.6.1:6086/yt-dlp/")

    def test_webdav_uri_path_defaults_to_download_directory_basename(self):
        config = {"download_dir": "/mnt/usb/yt-dlp"}
        self.assertEqual(webdav_uri_path(config), "/yt-dlp/")

    def test_webdav_uri_path_supports_explicit_server_alias(self):
        config = {"download_dir": "/mnt/usb/yt-dlp", "webdav_path": "/shared/media"}
        self.assertEqual(webdav_uri_path(config), "/shared/media/")

    def test_webdav_uri_path_percent_encodes_unicode_segments(self):
        config = {"download_dir": "/mnt/usb/视频 下载"}
        self.assertEqual(webdav_uri_path(config), "/%E8%A7%86%E9%A2%91%20%E4%B8%8B%E8%BD%BD/")

    def test_webdav_path_rejects_root_traversal_and_query_parts(self):
        for value in ("/", "//host/share", "/../etc", "/media/../etc", "/share?x=1", "/share#fragment", r"/share\\folder"):
            with self.subTest(path=value):
                with self.assertRaises(ValueError):
                    validate_webdav_path(value)

    def test_webdav_directory_url_is_empty_when_mount_is_not_ready(self):
        config = {"download_dir": "/mnt/sdb1/yt-dlp"}
        status = {"ready": True, "base_url": "http://192.168.6.1:6086/"}
        with (
            patch("common.validate_download_dir", return_value="/mnt/sdb1/yt-dlp"),
            patch("common.os.path.isdir", return_value=True),
            patch("common.os.path.islink", return_value=False),
            patch("common.os.path.realpath", return_value="/mnt/sdb1/yt-dlp"),
            patch("common.has_storage_mount", return_value=False)
        ):
            self.assertEqual(webdav_directory_url(config=config, status=status), "")

if __name__ == "__main__":
    unittest.main()
