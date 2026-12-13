import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "files"))
import worker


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
        self.assertIn("--no-playlist", command)
        self.assertIn("--write-subs", command)
        self.assertIn("--write-thumbnail", command)
        self.assertEqual(command[-2], "--")
        self.assertEqual(command[-1], task["url"])
        self.assertIsInstance(command, list)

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


if __name__ == "__main__":
    unittest.main()
