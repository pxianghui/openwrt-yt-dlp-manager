import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

BASE = os.path.join(os.path.dirname(__file__), "..", "files")
sys.path.insert(0, BASE)

import manager
from common import connect_db


class ManagerApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.state = os.path.join(self.temp.name, "state")
        self.config = os.path.join(self.temp.name, "config.json")
        with open(self.config, "w", encoding="utf-8") as handle:
            json.dump({"download_dir": "/mnt/test-media", "max_concurrent": 1,
                       "max_history": 100, "fragment_concurrency": 3, "proxy": ""}, handle)
        os.environ["YTDLPM_STATE_DIR"] = self.state
        os.environ["YTDLPM_TEST_CONFIG"] = self.config
        self.storage_check = patch("manager.require_storage_ready", return_value="/mnt/test-media")
        self.storage_check.start()

    def tearDown(self):
        os.environ.pop("YTDLPM_STATE_DIR", None)
        os.environ.pop("YTDLPM_TEST_CONFIG", None)
        self.storage_check.stop()
        self.temp.cleanup()

    def test_add_cancel_remove_task(self):
        created = manager.api_add({"url": "https://example.com/video"})
        self.assertEqual(created["status"], "queued")
        task_id = created["id"]
        listed = manager.api_list({"limit": 10})
        self.assertEqual(listed["tasks"][0]["id"], task_id)
        cancelled = manager.api_cancel({"id": task_id})
        self.assertEqual(cancelled["status"], "cancelled")
        removed = manager.api_remove({"id": task_id})
        self.assertTrue(removed["ok"])
        with self.assertRaises(ValueError):
            manager.api_get({"id": task_id})

    def test_add_refuses_unavailable_storage_before_inserting(self):
        with patch("manager.require_storage_ready", side_effect=ValueError("存储未挂载")):
            with self.assertRaisesRegex(ValueError, "存储未挂载"):
                manager.api_add({"url": "https://example.com/video"})
        self.assertEqual(manager.api_list({})["tasks"], [])

    def test_logs_are_returned_incrementally_by_byte_offset(self):
        task_id = manager.api_add({"url": "https://example.com/video"})["id"]
        from common import task_log_path
        path = task_log_path(task_id)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write("first line\\n".encode("utf-8"))
        first = manager.api_logs({"id": task_id, "offset": 0})
        self.assertEqual(first["logs"], "first line\\n")
        with open(path, "ab") as handle:
            handle.write("second line\\n".encode("utf-8"))
        second = manager.api_logs({"id": task_id, "offset": first["next_offset"]})
        self.assertEqual(second["logs"], "second line\\n")
        self.assertFalse(second["terminal"])


    def test_files_api_uses_read_only_storage_check(self):
        config = {"download_dir": "/mnt/test-media"}
        with (
            patch("manager.get_config", return_value=config),
            patch("manager.list_files", return_value=[]) as list_files,
            patch("manager.storage_status", return_value={"ready": True}) as storage_status
        ):
            result = manager.api_files({"limit": 25})
        self.assertEqual(result["files"], [])
        list_files.assert_called_once_with(25, config=config)
        storage_status.assert_called_once_with("/mnt/test-media", probe_write=False)

    def test_status_schedules_version_detection_without_waiting_for_it(self):
        config = {"download_dir": "/mnt/test-media"}
        with (
            patch("manager._schedule_version_refresh") as schedule,
            patch.dict(manager._VERSION_CACHE, {"refreshing": True}),
            patch("manager.get_config", return_value=config),
            patch("manager.storage_status", return_value={"ready": True})
        ):
            result = manager.api_status()
        schedule.assert_called_once_with()
        self.assertTrue(result["version_checking"])

    def test_list_includes_active_download_resource_metrics(self):
        created = manager.api_add({"url": "https://example.com/video"})
        task_id = created["id"]
        manager.update_task(task_id, status="running", worker_pid=43212)
        with patch("manager._read_process_group_usage", return_value={
            43212: {"cpu_percent": 3.5, "memory_bytes": 12 * 1024 * 1024}
        }):
            listed = manager.api_list({"limit": 10})
        task = next(item for item in listed["tasks"] if item["id"] == task_id)
        self.assertEqual(task["resource"]["cpu_percent"], 3.5)
        self.assertEqual(task["resource"]["memory_bytes"], 12 * 1024 * 1024)
        self.assertNotIn("worker_pid", task)

    def test_completed_tasks_include_webdav_file_url_when_service_is_ready(self):
        created = manager.api_add({"url": "https://example.com/video"})
        task_id = created["id"]
        manager.update_task(task_id, status="completed", filename="/mnt/test-media/video.mp4")
        dav = {"ready": True, "base_url": "http://192.168.6.1:5000/"}
        with (
            patch("manager.webdav_status", return_value=dav),
            patch("manager.webdav_file_url", return_value="http://192.168.6.1:5000/video.mp4") as make_url
        ):
            listed = manager.api_list({"limit": 10})
        task = next(item for item in listed["tasks"] if item["id"] == task_id)
        self.assertEqual(task["webdav_url"], "http://192.168.6.1:5000/video.mp4")
        make_url.assert_called_once()

    def test_incomplete_tasks_do_not_get_webdav_file_url(self):
        created = manager.api_add({"url": "https://example.com/video"})
        task_id = created["id"]
        with patch("manager.webdav_status", return_value={"ready": True}), \
             patch("manager.webdav_file_url") as make_url:
            listed = manager.api_list({"limit": 10})
        task = next(item for item in listed["tasks"] if item["id"] == task_id)
        self.assertEqual(task["webdav_url"], "")
        make_url.assert_not_called()

    def test_system_resource_reader_returns_bounded_values(self):
        resources = manager._system_resources()
        self.assertGreaterEqual(resources["cpu_cores"], 1)
        self.assertGreaterEqual(resources["memory_total_bytes"], 0)
        self.assertGreaterEqual(resources["memory_used_bytes"], 0)
        if resources["cpu_percent"] is not None:
            self.assertGreaterEqual(resources["cpu_percent"], 0.0)
            self.assertLessEqual(resources["cpu_percent"], 100.0)

    def test_rejects_invalid_url_before_inserting(self):
        with self.assertRaises(ValueError):
            manager.api_add({"url": "file:///etc/passwd"})
        self.assertEqual(manager.api_list({})["tasks"], [])

    def test_remove_refuses_active_task(self):
        created = manager.api_add({"url": "https://example.com/video"})
        with self.assertRaises(ValueError):
            manager.api_remove({"id": created["id"]})

    @patch("manager.subprocess.Popen")
    def test_scheduler_does_not_overwrite_fast_worker_completion(self, popen):
        created = manager.api_add({"url": "https://example.com/short"})
        task_id = created["id"]

        class FinishedWorker:
            pid = 43210

        def finish_before_parent_records_pid(*args, **kwargs):
            manager.update_task(task_id, status="completed", worker_pid=None, progress=100.0)
            return FinishedWorker()

        popen.side_effect = finish_before_parent_records_pid
        manager.schedule_workers()

        task = manager.api_get({"id": task_id})["task"]
        self.assertEqual(task["status"], "completed")
        self.assertEqual(task["progress"], 100.0)

    @patch("manager.subprocess.Popen")
    def test_scheduler_preserves_cancellation_during_worker_start(self, popen):
        created = manager.api_add({"url": "https://example.com/video"})
        task_id = created["id"]

        class StartingWorker:
            pid = 43211

        def cancel_before_parent_records_pid(*args, **kwargs):
            result = manager.api_cancel({"id": task_id})
            self.assertEqual(result["status"], "cancelled")
            return StartingWorker()

        popen.side_effect = cancel_before_parent_records_pid
        manager.schedule_workers()

        with connect_db() as db:
            task = db.execute("SELECT status, worker_pid FROM tasks WHERE id=?", (task_id,)).fetchone()
        self.assertEqual(task["status"], "cancelled")
        self.assertIsNone(task["worker_pid"])


if __name__ == "__main__":
    unittest.main()
