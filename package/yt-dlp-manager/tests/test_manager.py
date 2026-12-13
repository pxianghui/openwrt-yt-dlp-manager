import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch
from unittest.mock import patch

BASE = os.path.join(os.path.dirname(__file__), "..", "files")
sys.path.insert(0, BASE)

import manager


class ManagerApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.state = os.path.join(self.temp.name, "state")
        self.config = os.path.join(self.temp.name, "config.json")
        with open(self.config, "w", encoding="utf-8") as handle:
            json.dump({"download_dir": "/mnt/test-media", "max_concurrent": 1,
                       "max_history": 100, "proxy": ""}, handle)
        os.environ["YTDLPM_STATE_DIR"] = self.state
        os.environ["YTDLPM_TEST_CONFIG"] = self.config

    def tearDown(self):
        os.environ.pop("YTDLPM_STATE_DIR", None)
        os.environ.pop("YTDLPM_TEST_CONFIG", None)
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

    def test_rejects_invalid_url_before_inserting(self):
        with self.assertRaises(ValueError):
            manager.api_add({"url": "file:///etc/passwd"})
        self.assertEqual(manager.api_list({})["tasks"], [])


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

    def test_remove_refuses_active_task(self):
        created = manager.api_add({"url": "https://example.com/video"})
        with self.assertRaises(ValueError):
            manager.api_remove({"id": created["id"]})

    @patch("manager.subprocess.Popen")
    def test_scheduler_does_not_overwrite_fast_worker_completion(self, popen):
        from common import connect_db, update_task
        created = manager.api_add({"url": "https://example.com/video"})
        task_id = created["id"]

        class Process:
            pid = 43210

        def start_worker(*args, **kwargs):
            # Simulate the worker completing before the manager records Popen.pid.
            update_task(task_id, status="completed", worker_pid=None)
            return Process()

        popen.side_effect = start_worker
        manager.schedule_workers()
        with connect_db() as db:
            row = db.execute("SELECT status, worker_pid FROM tasks WHERE id=?", (task_id,)).fetchone()
        self.assertEqual(row["status"], "completed")
        self.assertIsNone(row["worker_pid"])


if __name__ == "__main__":
    unittest.main()
