"""Private, dependency-free intake service. Run behind the site's Nginx proxy."""

import json
import os
import re
import sqlite3
import threading
import time
from datetime import datetime, timezone
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


DB_PATH = Path(os.environ.get("LEADS_DB", "/var/lib/pamyatniki34/leads.sqlite3"))
ORIGIN = "https://pamyatniki34.ru"
METHODS = {"phone", "max", "telegram", "whatsapp"}
SOURCE_FIELDS = ("utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term", "yclid", "gclid")
SOURCE_PATTERN = re.compile(r"^[A-Za-z0-9._~-]{1,120}$")
PHONE_PATTERN = re.compile(r"^\+?[0-9 ()-]{10,22}$")


def connection():
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA busy_timeout=10000")
    db.execute("PRAGMA foreign_keys=ON")
    return db


def initialize():
    DB_PATH.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(DB_PATH.parent, 0o700)
    with connection() as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS leads (
                id TEXT PRIMARY KEY, submission_key TEXT NOT NULL UNIQUE,
                created_at INTEGER NOT NULL, name TEXT NOT NULL, phone TEXT NOT NULL,
                request TEXT NOT NULL, contact_method TEXT NOT NULL,
                contact_value TEXT NOT NULL, consent_at INTEGER NOT NULL,
                consent_version TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS lead_sources (
                lead_id TEXT PRIMARY KEY REFERENCES leads(id), page TEXT NOT NULL,
                utm_source TEXT, utm_medium TEXT, utm_campaign TEXT,
                utm_content TEXT, utm_term TEXT, yclid TEXT, gclid TEXT
            );
            CREATE TABLE IF NOT EXISTS notification_outbox (
                lead_id TEXT PRIMARY KEY REFERENCES leads(id), status TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0, next_attempt_at INTEGER NOT NULL,
                last_error TEXT
            );
        """)
    os.chmod(DB_PATH, 0o600)


def validate(body):
    if not isinstance(body, dict):
        raise ValueError("Некорректный запрос")
    try:
        submission_key = str(uuid.UUID(body.get("submission_key", "")))
    except (ValueError, AttributeError, TypeError):
        raise ValueError("Некорректный идентификатор заявки") from None
    name = str(body.get("name", "")).strip()
    phone = str(body.get("phone", "")).strip()
    request = str(body.get("request", "")).strip()
    method = body.get("contact_method")
    contact = str(body.get("contact_value", "")).strip()
    if not 2 <= len(name) <= 100 or not PHONE_PATTERN.fullmatch(phone):
        raise ValueError("Проверьте имя и телефон")
    if not 5 <= len(request) <= 2000 or method not in METHODS:
        raise ValueError("Проверьте описание и способ связи")
    if method == "phone":
        contact = phone
    elif method in {"max", "whatsapp"} and not PHONE_PATTERN.fullmatch(contact):
        raise ValueError("Укажите номер для выбранного мессенджера")
    elif method == "telegram" and not re.fullmatch(r"@[A-Za-z0-9_]{5,32}|\+?[0-9 ()-]{10,22}", contact):
        raise ValueError("Укажите ник или номер Telegram")
    if body.get("consent") is not True:
        raise ValueError("Требуется согласие на обработку данных")
    page = body.get("page", "/")
    if not isinstance(page, str) or not page.startswith("/") or page.startswith("//") or "?" in page or "#" in page or len(page) > 200:
        raise ValueError("Некорректный адрес страницы")
    source = body.get("source", {})
    if not isinstance(source, dict):
        raise ValueError("Некорректный источник")
    cleaned_source = {}
    for field in SOURCE_FIELDS:
        value = source.get(field)
        cleaned_source[field] = value if isinstance(value, str) and SOURCE_PATTERN.fullmatch(value) else None
    return (submission_key, name, phone, request, method, contact, page, cleaned_source)


def save_lead(body):
    key, name, phone, request, method, contact, page, source = validate(body)
    now = int(time.time())
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        existing = db.execute("SELECT id FROM leads WHERE submission_key=?", (key,)).fetchone()
        if existing:
            return existing["id"], True
        lead_id = str(uuid.uuid4())
        db.execute(
            "INSERT INTO leads VALUES (?,?,?,?,?,?,?,?,?,?)",
            (lead_id, key, now, name, phone, request, method, contact, now, "2026-09-25"),
        )
        db.execute(
            "INSERT INTO lead_sources VALUES (?,?,?,?,?,?,?,?,?)",
            (lead_id, page, *(source[field] for field in SOURCE_FIELDS)),
        )
        db.execute(
            "INSERT INTO notification_outbox VALUES (?, 'pending', 0, ?, NULL)",
            (lead_id, now),
        )
    return lead_id, False


def notification_config():
    if os.environ.get("NOTIFICATION_RECIPIENT_CONFIRMED") != "1":
        return None
    channel = os.environ.get("NOTIFICATION_CHANNEL", "")
    if channel == "max":
        if os.environ.get("MAX_OWNER_PROFILE_VERIFIED") != "1" or os.environ.get("MAX_LEAD_NOTIFICATIONS_APPROVED") != "1":
            return None
        token = os.environ.get("MAX_BOT_TOKEN")
        recipient = os.environ.get("MAX_RECIPIENT_USER_ID")
        if token and recipient and recipient.isdecimal():
            return (channel, token, recipient)
    if channel == "telegram":
        token = os.environ.get("TELEGRAM_BOT_TOKEN")
        recipient = os.environ.get("TELEGRAM_RECIPIENT_CHAT_ID")
        if token and recipient and re.fullmatch(r"-?\d+", recipient):
            return (channel, token, recipient)
    return None


def send_notification(lead, config):
    channel, token, recipient = config
    message = (
        f"Заявка {lead['id']}\nИмя: {lead['name']}\nТелефон: {lead['phone']}\n"
        f"Запрос: {lead['request']}\nСвязаться: {lead['contact_method']} — {lead['contact_value']}"
    )
    if channel == "max":
        url = "https://platform-api2.max.ru/messages?" + urllib.parse.urlencode({"user_id": recipient})
        payload = {"text": message}
        headers = {"Authorization": token, "Content-Type": "application/json"}
    else:
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        payload = {"chat_id": recipient, "text": message}
        headers = {"Content-Type": "application/json"}
    req = urllib.request.Request(url, json.dumps(payload).encode(), headers, method="POST")
    with urllib.request.urlopen(req, timeout=8) as response:
        result = json.load(response)
        if response.status != 200 or (channel == "telegram" and not result.get("ok")):
            raise RuntimeError("messenger rejected notification")


def deliver_due(send=send_notification, now=None):
    config = notification_config()
    if config is None:
        return 0
    now = int(time.time()) if now is None else now
    with connection() as db:
        rows = db.execute("""
            SELECT l.* FROM leads l JOIN notification_outbox o ON o.lead_id=l.id
            WHERE o.status='pending' AND o.next_attempt_at<=?
            ORDER BY l.created_at LIMIT 10
        """, (now,)).fetchall()
    for lead in rows:
        try:
            send(lead, config)
        except (urllib.error.URLError, TimeoutError, OSError, RuntimeError) as exc:
            with connection() as db:
                attempts = db.execute("SELECT attempts FROM notification_outbox WHERE lead_id=?", (lead["id"],)).fetchone()["attempts"] + 1
                delay = min(3600, 30 * 2 ** min(attempts - 1, 7))
                db.execute("UPDATE notification_outbox SET attempts=?, next_attempt_at=?, last_error=? WHERE lead_id=?",
                           (attempts, now + delay, type(exc).__name__, lead["id"]))
        else:
            with connection() as db:
                db.execute("UPDATE notification_outbox SET status='sent', attempts=attempts+1, last_error=NULL WHERE lead_id=?", (lead["id"],))
        if config[0] == "max":
            time.sleep(0.6)  # MAX allows no more than two messages per second per dialog.
    return len(rows)


def remove_expired(now=None):
    """Keep applicants' details for at most the agreed 12 calendar months."""
    current = datetime.fromtimestamp(int(time.time()) if now is None else now, timezone.utc)
    try:
        cutoff = current.replace(year=current.year - 1)
    except ValueError:  # 29 February in a non-leap previous year
        cutoff = current.replace(year=current.year - 1, day=28)
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM notification_outbox WHERE lead_id IN (SELECT id FROM leads WHERE created_at < ?)", (int(cutoff.timestamp()),))
        db.execute("DELETE FROM lead_sources WHERE lead_id IN (SELECT id FROM leads WHERE created_at < ?)", (int(cutoff.timestamp()),))
        result = db.execute("DELETE FROM leads WHERE created_at < ?", (int(cutoff.timestamp()),))
    return result.rowcount


class Handler(BaseHTTPRequestHandler):
    def log_message(self, _format, *_args):
        pass  # Do not put applicant data or URLs in access logs.

    def reply(self, status, payload):
        data = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/healthz":
            self.reply(200, {"ok": True})
        else:
            self.reply(404, {"ok": False})

    def do_POST(self):
        if self.path != "/api/leads":
            return self.reply(404, {"ok": False})
        if self.headers.get("Origin") != ORIGIN or self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self.reply(403, {"ok": False, "error": "Запрос отклонён"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 8192:
                raise ValueError("Слишком большой запрос")
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError("Некорректный запрос")
            if body.get("website"):
                raise ValueError("Запрос отклонён")
            lead_id, duplicate = save_lead(body)
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            return self.reply(400, {"ok": False, "error": str(exc)})
        except sqlite3.Error:
            return self.reply(503, {"ok": False, "error": "Не удалось сохранить заявку. Попробуйте позже."})
        self.reply(200, {"ok": True, "id": lead_id, "duplicate": duplicate})


def worker():
    next_cleanup = 0
    while True:
        try:
            deliver_due()
            if time.time() >= next_cleanup:
                remove_expired()
                next_cleanup = time.time() + 86400
        except sqlite3.Error:
            pass
        time.sleep(15)


if __name__ == "__main__":
    initialize()
    threading.Thread(target=worker, daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("LEADS_PORT", "8794"))), Handler).serve_forever()
