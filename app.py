import base64
import csv
import hmac
import io
import json
import logging
import os
import re
from pathlib import Path

ROOT = Path(__file__).parent
LOG = logging.getLogger(__name__)
FIELDS = {
    "first_name": 60, "contact": 120, "role": 20, "meds_count": 10,
    "commitment": 40, "payer": 30, "pay_method_today": 30,
    "follow_up_ok": 5, "consent_launch": 5, "source": 60,
    "utm_source": 80, "utm_medium": 80, "utm_campaign": 80,
    "referrer_host": 253, "landing_page": 120, "device_type": 10,
    "page_version": 80, "submitted_at_client": 40,
}
CHOICES = {
    "role": {"self", "caregiver", "both", "other"},
    "meds_count": {"", "1-2", "3-5", "6+"},
    "commitment": {"waitlist_only", "reserve_premium_2.99"},
    "payer": {"", "self", "relative", "will_not_pay", "unsure"},
    "pay_method_today": {"", "google_play", "gift_card", "other", "none"},
    "follow_up_ok": {"", "yes"}, "consent_launch": {"yes"},
    "device_type": {"", "mobile", "tablet", "desktop"},
}

def validate(data):
    if not isinstance(data, dict) or data.get("form-name") != "medicacare-waitlist":
        raise ValueError("form")
    if data.get("bot-field"):
        raise ValueError("honeypot")
    row = {}
    for field, maximum in FIELDS.items():
        value = data.get(field, "")
        if not isinstance(value, str) or len(value) > maximum:
            raise ValueError(field)
        row[field] = value.strip()
    for field, allowed in CHOICES.items():
        if row[field] not in allowed:
            raise ValueError(field)
    contact = row["contact"]
    if re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", contact):
        key = contact.lower()
    elif re.fullmatch(r"[+\d() .-]+", contact) and 9 <= len(re.sub(r"\D", "", contact)) <= 15:
        key = re.sub(r"\D", "", contact)
    else:
        raise ValueError("contact")
    row["source"] = row["source"] or "direct"
    return key, row

def connect():
    import psycopg
    return psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=10)

def save(data):
    from psycopg.types.json import Jsonb
    key, row = validate(data)
    with connect() as conn:
        conn.execute(
            "INSERT INTO medicacare_waitlist (contact_key, submission) VALUES (%s, %s) ON CONFLICT (contact_key) DO NOTHING",
            (key, Jsonb(row)),
        )

def init_db():
    with connect() as conn:
        conn.execute((ROOT / "schema.sql").read_text())

def authorized(environ):
    password = os.environ.get("ADMIN_PASSWORD", "")
    if not password:
        return False
    expected = "Basic " + base64.b64encode(("admin:" + password).encode()).decode()
    return hmac.compare_digest(environ.get("HTTP_AUTHORIZATION", ""), expected)

def csv_value(value):
    value = str(value or "")
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")) else value

def export_csv():
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["id", "created_at", *FIELDS])
    with connect() as conn:
        for ident, created, data in conn.execute("SELECT id, created_at, submission FROM medicacare_waitlist ORDER BY created_at"):
            writer.writerow([str(ident), created.isoformat(), *[csv_value(data.get(field)) for field in FIELDS]])
    return stream.getvalue().encode("utf-8-sig")

def response(start, status, body, media="application/json; charset=utf-8", extra=()):
    start(status, [("Content-Type", media), ("Content-Length", str(len(body))),
        ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
        ("Referrer-Policy", "strict-origin-when-cross-origin"),
        ("X-Frame-Options", "DENY"), *extra])
    return [body]

def application(environ, start):
    method = environ.get("REQUEST_METHOD", "")
    path = environ.get("PATH_INFO", "")
    def reply(status, body, media="application/json; charset=utf-8", extra=()):
        return response(start, status, body, media, extra)
    if method == "GET" and path == "/healthz":
        return reply("200 OK", b'{"ok":true}')
    if method == "GET" and path in ("/", "/index.html"):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        # Only enable the live endpoint when served by the configured backend.
        html = html.replace('formMode: "netlify"', 'formMode: "endpoint"', 1)
        html = html.replace('externalFormEndpoint: ""', 'externalFormEndpoint: "/api/waitlist"', 1)
        return reply("200 OK", html.encode(), "text/html; charset=utf-8")
    if method == "POST" and path == "/api/waitlist":
        if environ.get("CONTENT_TYPE", "").split(";")[0] != "application/json":
            return reply("415 Unsupported Media Type", b'{"ok":false}')
        try:
            length = int(environ.get("CONTENT_LENGTH") or 0)
            if not 0 < length <= 8192:
                raise ValueError("size")
            payload = json.loads(environ["wsgi.input"].read(length))
            save(payload)
            return reply("200 OK", b'{"ok":true}')
        except (ValueError, UnicodeError):
            return reply("400 Bad Request", b'{"ok":false}')
        except Exception:
            LOG.error("Waitlist storage unavailable")
            return reply("503 Service Unavailable", b'{"ok":false}')
    if method == "GET" and path == "/admin/registrations.csv":
        if not authorized(environ):
            return reply("401 Unauthorized", b'{"ok":false}', extra=(("WWW-Authenticate", 'Basic realm="MedicaCare admin"'),))
        try:
            return reply("200 OK", export_csv(), "text/csv; charset=utf-8", (("Content-Disposition", 'attachment; filename="medicacare-registrations.csv"'),))
        except Exception:
            LOG.error("CSV export unavailable")
            return reply("503 Service Unavailable", b'{"ok":false}')
    return reply("404 Not Found", b'{"ok":false}')

if __name__ == "__main__":
    init_db()
