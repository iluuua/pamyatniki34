import json
import os
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path

from server import lead_service as leads


def valid_body():
    return {
        "submission_key": str(uuid.uuid4()),
        "name": "Тестовый клиент",
        "phone": "+7 900 000-00-00",
        "request": "Тестовая заявка на памятник",
        "contact_method": "telegram",
        "contact_value": "@test_client_123",
        "consent": True,
        "page": "/",
        "source": {"utm_source": "direct", "utm_campaign": "pamyatniki_test", "utm_term": "private@example.com"},
    }


class LeadServiceTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_path = leads.DB_PATH
        leads.DB_PATH = Path(self.temp.name) / "data" / "leads.sqlite3"
        leads.initialize()

    def tearDown(self):
        leads.DB_PATH = self.old_path
        self.temp.cleanup()

    def test_saves_before_notification_and_keeps_source_separate(self):
        body = valid_body()
        lead_id, duplicate = leads.save_lead(body)
        self.assertFalse(duplicate)
        with leads.connection() as db:
            lead = db.execute("SELECT * FROM leads WHERE id=?", (lead_id,)).fetchone()
            source = db.execute("SELECT * FROM lead_sources WHERE lead_id=?", (lead_id,)).fetchone()
            outbox = db.execute("SELECT * FROM notification_outbox WHERE lead_id=?", (lead_id,)).fetchone()
        self.assertEqual(lead["phone"], body["phone"])
        self.assertEqual(source["utm_source"], "direct")
        self.assertIsNone(source["utm_term"])
        self.assertEqual(outbox["status"], "pending")
        self.assertNotIn("phone", source.keys())
        self.assertNotIn("utm_source", lead.keys())
        self.assertEqual(leads.DB_PATH.stat().st_mode & 0o777, 0o600)

    def test_duplicate_is_idempotent_and_invalid_consent_is_not_saved(self):
        body = valid_body()
        first_id, _ = leads.save_lead(body)
        second_id, duplicate = leads.save_lead(body)
        self.assertEqual(first_id, second_id)
        self.assertTrue(duplicate)
        body["submission_key"] = str(uuid.uuid4())
        body["consent"] = False
        with self.assertRaises(ValueError):
            leads.save_lead(body)
        with leads.connection() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM leads").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT count(*) FROM notification_outbox").fetchone()[0], 1)

    def test_failed_delivery_is_retried_without_losing_lead(self):
        lead_id, _ = leads.save_lead(valid_body())
        env = {"NOTIFICATION_RECIPIENT_CONFIRMED": "1", "NOTIFICATION_CHANNEL": "max",
               "MAX_OWNER_PROFILE_VERIFIED": "1", "MAX_LEAD_NOTIFICATIONS_APPROVED": "1",
               "MAX_BOT_TOKEN": "synthetic", "MAX_RECIPIENT_USER_ID": "12345"}
        old = {key: os.environ.get(key) for key in env}
        os.environ.update(env)
        try:
            sent = []
            def fail(_lead, _config):
                raise TimeoutError("synthetic failure")
            with leads.connection() as db:
                due = db.execute("SELECT next_attempt_at FROM notification_outbox WHERE lead_id=?", (lead_id,)).fetchone()[0]
            leads.deliver_due(send=fail, now=due)
            with leads.connection() as db:
                row = db.execute("SELECT * FROM notification_outbox WHERE lead_id=?", (lead_id,)).fetchone()
            self.assertEqual((row["status"], row["attempts"]), ("pending", 1))
            self.assertGreater(row["next_attempt_at"], due)
            leads.deliver_due(send=lambda lead, config: sent.append((lead["id"], config[0])), now=row["next_attempt_at"])
            with leads.connection() as db:
                row = db.execute("SELECT * FROM notification_outbox WHERE lead_id=?", (lead_id,)).fetchone()
            self.assertEqual(sent, [(lead_id, "max")])
            self.assertEqual(row["status"], "sent")
        finally:
            for key, value in old.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    def test_http_path_rejects_bad_origin_and_accepts_once(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), leads.Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/api/leads"
            payload = json.dumps(valid_body()).encode()
            def post(origin):
                req = urllib.request.Request(url, payload, {"Content-Type": "application/json", "Origin": origin})
                return urllib.request.urlopen(req, timeout=2)
            with self.assertRaises(urllib.error.HTTPError) as rejected:
                post("https://other.example")
            self.assertEqual(rejected.exception.code, 403)
            with post(leads.ORIGIN) as response:
                result = json.load(response)
                self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertTrue(result["ok"])
            with leads.connection() as db:
                self.assertEqual(db.execute("SELECT count(*) FROM leads").fetchone()[0], 1)
        finally:
            server.shutdown()
            server.server_close()

    def test_twelve_month_retention_removes_old_personal_and_source_data(self):
        old_id, _ = leads.save_lead(valid_body())
        new_id, _ = leads.save_lead(valid_body())
        now = int(datetime(2026, 9, 25, tzinfo=timezone.utc).timestamp())
        with leads.connection() as db:
            db.execute("UPDATE leads SET created_at=? WHERE id=?", (int(datetime(2025, 9, 24, tzinfo=timezone.utc).timestamp()), old_id))
            db.execute("UPDATE leads SET created_at=? WHERE id=?", (int(datetime(2025, 9, 26, tzinfo=timezone.utc).timestamp()), new_id))
        self.assertEqual(leads.remove_expired(now), 1)
        with leads.connection() as db:
            for table in ("leads", "lead_sources", "notification_outbox"):
                self.assertIsNone(db.execute(f"SELECT 1 FROM {table} WHERE {('id' if table == 'leads' else 'lead_id')}=?", (old_id,)).fetchone())
                self.assertIsNotNone(db.execute(f"SELECT 1 FROM {table} WHERE {('id' if table == 'leads' else 'lead_id')}=?", (new_id,)).fetchone())


if __name__ == "__main__":
    unittest.main()
