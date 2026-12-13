import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "files"))
from common import validate_url, validate_download_dir, validate_proxy, validate_task


class ValidationTests(unittest.TestCase):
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
