import importlib
import os
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from unittest.mock import patch


TEST_DATA_DIR = tempfile.mkdtemp(prefix="command-center-tests-")
os.environ["COMMAND_CENTER_DATA_DIR"] = TEST_DATA_DIR

app_module = importlib.import_module("app")


class CommandCenterTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_module.init_db()
        app_module.app.config.update(TESTING=True)
        cls.client = app_module.app.test_client()

    def setUp(self):
        with app_module.cache_lock:
            app_module.runtime_cache.clear()

    def test_root_contains_ops_cockpit_and_single_frontend_bundle(self):
        response = self.client.get("/")
        html = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn('id="mission-control"', html)
        self.assertIn('id="command-palette"', html)
        self.assertEqual(html.count("/static/js/app.js"), 1)

    def test_path_boundary_does_not_allow_prefix_collision(self):
        self.assertTrue(app_module.is_path_allowed("/home/Jaafar/Desktop"))
        self.assertFalse(app_module.is_path_allowed("/home/Jaafar-not-allowed"))

    def test_allowed_root_cannot_be_deleted(self):
        response = self.client.post("/api/files/delete", json={"path": "/tmp"})

        self.assertEqual(response.status_code, 403)
        self.assertFalse(response.get_json()["success"])

    def test_cache_coalesces_concurrent_producers(self):
        calls = 0
        calls_lock = threading.Lock()

        def producer():
            nonlocal calls
            with calls_lock:
                calls += 1
            time.sleep(0.03)
            return {"value": 42}

        with ThreadPoolExecutor(max_workers=8) as executor:
            values = list(executor.map(
                lambda _: app_module.get_cached_value("test-key", 30, producer),
                range(8),
            ))

        self.assertEqual(calls, 1)
        self.assertEqual(values, [{"value": 42}] * 8)

    def test_ping_hosts_run_in_parallel(self):
        class FailedPing:
            returncode = 1
            stdout = ""
            stderr = ""

        def slow_ping(*args, **kwargs):
            time.sleep(0.08)
            return FailedPing()

        started = time.perf_counter()
        with patch.object(app_module.subprocess, "run", side_effect=slow_ping):
            response = self.client.get("/api/ping")
        elapsed = time.perf_counter() - started

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.get_json()), 3)
        self.assertLess(elapsed, 0.18)

    def test_sse_does_not_run_notification_checks_per_client(self):
        system = {
            "cpu": {"percent": 1, "temperature": 40},
            "memory": {"percent": 2},
            "swap": {"percent": 0},
            "disk": {"root": {"percent": 3}},
        }

        with (
            patch.object(app_module, "get_system_stats", return_value=system),
            patch.object(app_module, "get_pm2_list", return_value=[]),
            patch.object(app_module, "check_and_notify", side_effect=AssertionError("unexpected")),
        ):
            response = self.client.get("/api/stream", buffered=False)
            iterator = iter(response.response)
            self.assertIn(b"retry: 5000", next(iterator))
            self.assertIn(b'"system"', next(iterator))
            response.close()

    def test_recent_utc_snapshot_is_not_recollected(self):
        recent_utc = datetime.utcnow() - timedelta(minutes=5)
        with patch.object(app_module, "get_latest_snapshot_timestamp", return_value=recent_utc):
            self.assertFalse(app_module.should_collect_snapshot())

    def test_sqlite_timestamps_are_exposed_as_utc_iso(self):
        self.assertEqual(
            app_module.utc_iso("2026-07-16 13:38:03"),
            "2026-07-16T13:38:03Z",
        )

    def test_retention_only_deletes_snapshots(self):
        conn = app_module.db_connect()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO metrics (timestamp, cpu_percent) VALUES (?, ?)",
            ("2000-01-01 00:00:00", 1),
        )
        metric_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO system_snapshots (timestamp, source) VALUES (?, ?)",
            ("2000-01-01 00:00:00", "test"),
        )
        snapshot_id = cursor.lastrowid
        conn.commit()
        conn.close()

        app_module.cleanup_old_metrics()

        conn = app_module.db_connect()
        metric_exists = conn.execute("SELECT 1 FROM metrics WHERE id = ?", (metric_id,)).fetchone()
        snapshot_exists = conn.execute("SELECT 1 FROM system_snapshots WHERE id = ?", (snapshot_id,)).fetchone()
        conn.close()
        self.assertIsNotNone(metric_exists)
        self.assertIsNone(snapshot_exists)


if __name__ == "__main__":
    unittest.main()
