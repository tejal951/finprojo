#!/usr/bin/env python3
"""
FinProp SQLite database.

Stores users, OTPs, form submissions, published listings, email logs,
and admin sessions in data/finprop.db. Existing JSON files are imported
once on first launch so nothing is lost.
"""

import hashlib
import json
import os
import random
import re
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
DB_PATH = os.path.join(DATA_DIR, "finprop.db")
SUBMISSIONS_JSON = os.path.join(DATA_DIR, "submissions.json")
ADMIN_ITEMS_JSON = os.path.join(DATA_DIR, "admin_items.json")

_lock = threading.RLock()
_initialized = False

DEFAULT_ADMIN_ITEMS = [
    {
        "id": "item-home-1",
        "page": "home",
        "type": "Executive Highlight",
        "title": "Private Wealth & Integrated Estate Advisory 2026",
        "badge": "Signature Offering",
        "subtitle": "Direct Partner Desk · Pune & Global NRI Portfolios",
        "location": "",
        "description": "Unified consultation combining high-value property acquisition, bespoke financing, architectural planning, and turnkey living.",
        "specs": "Portfolio Size: ₹4,300 Cr+ | Clients: 15,000+ | Turnkey Advisory: 22+ Years",
        "imageUrl": "images/real%20estate.jpeg",
        "created_at": "2026-09-01 09:00:00",
        "visible": True
    },
    {
        "id": "item-fin-1",
        "page": "finance",
        "type": "Loan Scheme",
        "title": "Exclusive 8.15% NRI Luxury Home Loan",
        "badge": "Special 2026 Rate",
        "subtitle": "Fixed ROI for up to 30 years · Nil processing charge",
        "location": "",
        "description": "Custom financing engineered for high-net-worth investors and NRI buyers purchasing premium villas and penthouses across Pune.",
        "specs": "Max Loan: ₹15 Cr | LTV: Up to 80% | Pre-payment: Zero Penalty",
        "created_at": "2026-09-01 10:00:00",
        "visible": True
    },
    {
        "id": "item-re-1",
        "page": "real-estate",
        "type": "Luxury Property",
        "title": "The Pavilion Sky Villa",
        "badge": "Exclusive Pre-Launch",
        "subtitle": "Koregaon Park North · 4 & 5 BHK Sky Mansions",
        "location": "Koregaon Park North, Pune",
        "description": "Private plunge pools, wraparound sky decks, and 360-degree city views. Developed with sustainable biophilic architecture.",
        "specs": "Price: ₹5.20 Cr onwards | Area: 3,850 - 5,100 sq.ft | Possession: Q4 2027",
        "imageUrl": "images/real%20estate.jpeg",
        "created_at": "2026-09-02 11:30:00",
        "visible": True
    },
    {
        "id": "item-arch-1",
        "page": "architecture",
        "type": "Project Showcase",
        "title": "Verdant Cantilever Residence",
        "badge": "Award Winning",
        "subtitle": "Bespoke 6,400 sq.ft Hillside Villa",
        "location": "",
        "description": "Monolithic stone masonry paired with floating glass volumes that maximize cross-ventilation and natural Pune sunlight.",
        "specs": "Typology: Luxury Residential | Timeline: 14 Months | Style: Contemporary Organic",
        "imageUrl": "images/architecture.png",
        "created_at": "2026-09-03 14:15:00",
        "visible": True
    },
    {
        "id": "item-int-1",
        "page": "interior-design",
        "type": "Turnkey Concept",
        "title": "The Nordic Basalt Living Suite",
        "badge": "New Collection",
        "subtitle": "Complete Bespoke Interior Styling",
        "location": "",
        "description": "Natural micro-cement flooring, warm fluted white oak paneling, concealed recessed cove lighting, and tailor-made brass accents.",
        "specs": "Execution: 40-Day Turnkey | Finishes: European Oak & Italian Quartz | Scope: Full Home",
        "imageUrl": "images/intd%201.png",
        "created_at": "2026-09-04 16:45:00",
        "visible": True
    }
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    public_id TEXT UNIQUE,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name TEXT NOT NULL DEFAULT '',
    phone TEXT DEFAULT '',
    method TEXT DEFAULT 'otp',
    created_at TEXT NOT NULL,
    last_login_at TEXT
);

CREATE TABLE IF NOT EXISTS otps (
    email TEXT PRIMARY KEY COLLATE NOCASE,
    otp TEXT NOT NULL,
    expires_at REAL NOT NULL,
    created_at TEXT NOT NULL,
    phone TEXT DEFAULT '',
    attempts INTEGER NOT NULL DEFAULT 0,
    last_sent_at REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS submissions (
    id TEXT PRIMARY KEY,
    page TEXT NOT NULL DEFAULT 'home',
    origin_page TEXT DEFAULT '',
    name TEXT DEFAULT '',
    email TEXT DEFAULT '',
    phone TEXT DEFAULT '',
    service TEXT DEFAULT '',
    slot TEXT DEFAULT '',
    message TEXT DEFAULT '',
    subject TEXT DEFAULT '',
    status TEXT DEFAULT 'New',
    admin_notes TEXT DEFAULT '',
    assigned_to TEXT DEFAULT '',
    details_json TEXT DEFAULT '{}',
    user_public_id TEXT DEFAULT '',
    scheduled_at REAL,
    reminder_24h_sent INTEGER NOT NULL DEFAULT 0,
    reminder_2h_sent INTEGER NOT NULL DEFAULT 0,
    reminder_due_sent INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS admin_items (
    id TEXT PRIMARY KEY,
    page TEXT NOT NULL,
    type TEXT DEFAULT '',
    title TEXT NOT NULL,
    subtitle TEXT DEFAULT '',
    location TEXT DEFAULT '',
    badge TEXT DEFAULT '',
    description TEXT DEFAULT '',
    specs TEXT DEFAULT '',
    image_url TEXT DEFAULT '',
    details_json TEXT DEFAULT '{}',
    visible INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS email_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recipient TEXT NOT NULL,
    subject TEXT DEFAULT '',
    kind TEXT DEFAULT 'notification',
    success INTEGER NOT NULL DEFAULT 0,
    error_code TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS admin_sessions (
    token TEXT PRIMARY KEY,
    email TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE INDEX IF NOT EXISTS idx_submissions_page ON submissions(page);
CREATE INDEX IF NOT EXISTS idx_submissions_created ON submissions(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_items_page ON admin_items(page);
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_email_log_created ON email_log(created_at DESC);
"""


IST = timezone(timedelta(hours=5, minutes=30))
PUBLIC_ID_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def now_str():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def phone_digits(value):
    return "".join(ch for ch in str(value or "") if ch.isdigit())


def _make_public_id(email, phone=""):
    email = (email or "").strip().lower()
    digits = phone_digits(phone)
    seed = email if email and "@" in email else ("p:" + digits[-10:] if len(digits) >= 10 else "")
    if not seed:
        seed = "t:" + str(time.time()) + "-" + str(random.randint(1000, 9999))
    n = int.from_bytes(hashlib.sha256(seed.encode("utf-8")).digest()[:10], "big")
    chars = []
    for _ in range(6):
        chars.append(PUBLIC_ID_ALPHABET[n % len(PUBLIC_ID_ALPHABET)])
        n //= len(PUBLIC_ID_ALPHABET)
    return "FP-" + "".join(chars)


def _unique_public_id(conn, candidate):
    base = candidate or _make_public_id("", "")
    public_id = base
    extra = 0
    while conn.execute("SELECT 1 FROM users WHERE public_id = ?", (public_id,)).fetchone():
        extra += 1
        public_id = base + PUBLIC_ID_ALPHABET[extra % len(PUBLIC_ID_ALPHABET)]
        if extra > 40:
            public_id = "FP-" + str(int(time.time()))[-6:]
            break
    return public_id


def parse_scheduled_at(slot):
    raw = (slot or "").strip()
    if not raw:
        return None
    low = raw.lower()
    skip = ("within 24", "flexible", "next business", "priority queue", "confirmed", "active", "not provided")
    if any(token in low for token in skip):
        return None

    date_part = None
    time_part = None
    m = re.search(
        r"(\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\s*(?:at\s*)?(\d{1,2}:\d{2}\s*(?:am|pm)?)?",
        raw,
        re.I
    )
    if m:
        date_part = m.group(1)
        time_part = (m.group(2) or "").strip()
    if not date_part:
        return None
    if not time_part:
        time_part = "10:00 AM"

    date_part = date_part.replace("/", "-")
    time_norm = re.sub(r"\s+", "", time_part.upper())
    tm = re.match(r"^(\d{1,2}):(\d{2})(AM|PM)?$", time_norm)
    if tm:
        hour = int(tm.group(1))
        minute = tm.group(2)
        ampm = tm.group(3) or ""
        time_norm = f"{hour:02d}:{minute}{ampm}"
    hour24 = time_norm.replace("AM", "").replace("PM", "")
    combos = [
        ("%Y-%m-%d %I:%M%p", f"{date_part} {time_norm}"),
        ("%Y-%m-%d %H:%M", f"{date_part} {hour24}"),
        ("%d-%m-%Y %I:%M%p", f"{date_part} {time_norm}"),
        ("%d-%m-%Y %H:%M", f"{date_part} {hour24}"),
        ("%m-%d-%Y %I:%M%p", f"{date_part} {time_norm}"),
    ]
    for fmt, value in combos:
        try:
            dt = datetime.strptime(value, fmt).replace(tzinfo=IST)
            return dt.timestamp()
        except ValueError:
            continue
    return None


def format_scheduled_at(ts):
    if not ts:
        return ""
    try:
        dt = datetime.fromtimestamp(float(ts), tz=IST)
        return dt.strftime("%d %b %Y, %I:%M %p")
    except Exception:
        return ""


def _ensure_dir():
    os.makedirs(DATA_DIR, exist_ok=True)


def get_conn():
    _ensure_dir()
    conn = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def _row_dict(row):
    return dict(row) if row is not None else None


def _load_json_list(path):
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception as e:
        print(f"[Database] Could not import {path}: {e}")
        return []


def _get_meta(conn, key):
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def _set_meta(conn, key, value):
    conn.execute(
        "INSERT INTO meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value)
    )


def init_db():
    global _initialized
    with _lock:
        if _initialized:
            return DB_PATH
        _ensure_dir()
        conn = get_conn()
        try:
            conn.executescript(SCHEMA)
            try:
                conn.execute("ALTER TABLE otps ADD COLUMN phone TEXT DEFAULT ''")
            except Exception:
                pass
            otp_columns = {
                row[1] for row in conn.execute("PRAGMA table_info(otps)").fetchall()
            }
            if "attempts" not in otp_columns:
                conn.execute(
                    "ALTER TABLE otps ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0"
                )
            if "last_sent_at" not in otp_columns:
                conn.execute(
                    "ALTER TABLE otps ADD COLUMN last_sent_at REAL NOT NULL DEFAULT 0"
                )
            try:
                conn.execute("ALTER TABLE admin_items ADD COLUMN details_json TEXT DEFAULT '{}'")
            except Exception:
                pass
            _ensure_identity_schema(conn)
            migrated = _get_meta(conn, "json_migrated")
            if migrated != "1":
                _migrate_json(conn)
                _set_meta(conn, "json_migrated", "1")
            if _get_meta(conn, "default_admin_items_seeded") != "1":
                count = conn.execute("SELECT COUNT(*) AS n FROM admin_items").fetchone()["n"]
                if count == 0 and migrated != "1":
                    for item in DEFAULT_ADMIN_ITEMS:
                        _upsert_item_conn(conn, item)
                _set_meta(conn, "default_admin_items_seeded", "1")
            conn.commit()
            print(f"[Database] Ready at {DB_PATH}", flush=True)
        finally:
            conn.close()
        _initialized = True
        return DB_PATH


def _migrate_json(conn):
    submissions = _load_json_list(SUBMISSIONS_JSON)
    for rec in submissions:
        try:
            _insert_submission_conn(conn, rec, replace=True)
        except Exception as e:
            print(f"[Database] Skip submission {rec.get('id')}: {e}")

    items = _load_json_list(ADMIN_ITEMS_JSON)
    for item in items:
        try:
            _upsert_item_conn(conn, item)
        except Exception as e:
            print(f"[Database] Skip item {item.get('id')}: {e}")

    print(
        f"[Database] Migrated {len(submissions)} submissions and {len(items)} listings from JSON.",
        flush=True
    )


def _ensure_identity_schema(conn):
    alters = [
        "ALTER TABLE users ADD COLUMN public_id TEXT",
        "ALTER TABLE submissions ADD COLUMN user_public_id TEXT DEFAULT ''",
        "ALTER TABLE submissions ADD COLUMN assigned_to TEXT DEFAULT ''",
        "ALTER TABLE submissions ADD COLUMN scheduled_at REAL",
        "ALTER TABLE submissions ADD COLUMN reminder_24h_sent INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE submissions ADD COLUMN reminder_2h_sent INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE submissions ADD COLUMN reminder_due_sent INTEGER NOT NULL DEFAULT 0",
    ]
    for sql in alters:
        try:
            conn.execute(sql)
        except Exception:
            pass
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_public_id ON users(public_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_submissions_user ON submissions(user_public_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_submissions_sched ON submissions(scheduled_at)")

    for row in conn.execute("SELECT * FROM users").fetchall():
        keys = row.keys()
        if not row["public_id"] if "public_id" in keys else True:
            pid = _unique_public_id(conn, _make_public_id(row["email"], row["phone"] or ""))
            conn.execute("UPDATE users SET public_id = ? WHERE id = ?", (pid, row["id"]))

    for row in conn.execute("SELECT * FROM submissions").fetchall():
        keys = row.keys()
        current_uid = row["user_public_id"] if "user_public_id" in keys else ""
        email = row["email"] or ""
        phone = row["phone"] or ""
        name = row["name"] or ""
        if not current_uid and (email or len(phone_digits(phone)) >= 10):
            user = _upsert_user_conn(conn, {
                "email": email,
                "phone": phone,
                "name": name,
                "method": "form"
            })
            current_uid = user.get("public_id") if user else ""
        sched = None
        if "scheduled_at" in keys:
            sched = row["scheduled_at"]
        if not sched:
            sched = parse_scheduled_at(row["slot"] or "")
        conn.execute(
            "UPDATE submissions SET user_public_id = ?, scheduled_at = ? WHERE id = ?",
            (current_uid or "", sched, row["id"])
        )


def db_stats():
    init_db()
    conn = get_conn()
    try:
        def count(table):
            return conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]
        return {
            "path": DB_PATH,
            "engine": "sqlite3",
            "users": count("users"),
            "submissions": count("submissions"),
            "listings": count("admin_items"),
            "emails": count("email_log"),
            "otps": count("otps")
        }
    finally:
        conn.close()


# ── Users ──

def _upsert_user_conn(conn, data):
    email = (data.get("email") or "").strip().lower()
    if email in ("not provided", "n/a", "none", "-", "null"):
        email = ""
    name = (data.get("name") or "").strip() or "Client"
    phone = phone_digits(data.get("phone"))
    method = (data.get("method") or "otp").strip()
    stamp = now_str()

    existing = None
    if email and "@" in email:
        existing = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if not existing and len(phone) >= 10:
        rows = conn.execute("SELECT * FROM users").fetchall()
        for row in rows:
            if phone_digits(row["phone"])[-10:] == phone[-10:]:
                existing = row
                if not email:
                    email = row["email"]
                break

    if not email or "@" not in email:
        if existing:
            email = existing["email"]
        else:
            email = f"guest.{phone[-10:] if len(phone) >= 10 else int(time.time())}@finprop.local"

    if existing:
        public_id = existing["public_id"] if "public_id" in existing.keys() and existing["public_id"] else _unique_public_id(
            conn, _make_public_id(email, phone or existing["phone"])
        )
        conn.execute(
            """UPDATE users
               SET name = CASE WHEN ? != '' AND ? != 'Client' THEN ? ELSE name END,
                   phone = CASE WHEN ? != '' THEN ? ELSE phone END,
                   email = CASE WHEN ? != '' THEN ? ELSE email END,
                   method = ?,
                   last_login_at = ?,
                   public_id = COALESCE(NULLIF(public_id, ''), ?)
               WHERE id = ?""",
            (name, name, name, phone, phone, email, email, method, stamp, public_id, existing["id"])
        )
        row = conn.execute("SELECT * FROM users WHERE id = ?", (existing["id"],)).fetchone()
        return _user_from_row(row)

    public_id = _unique_public_id(conn, _make_public_id(email, phone))
    conn.execute(
        """INSERT INTO users (public_id, email, name, phone, method, created_at, last_login_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (public_id, email, name, phone, method, stamp, stamp)
    )
    row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    return _user_from_row(row)


def upsert_user(data):
    init_db()
    with _lock:
        conn = get_conn()
        try:
            saved = _upsert_user_conn(conn, data)
            conn.commit()
            return saved
        finally:
            conn.close()


def get_user(email):
    init_db()
    email = (email or "").strip().lower()
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        return _user_from_row(row)
    finally:
        conn.close()


def get_user_by_public_id(public_id):
    init_db()
    public_id = (public_id or "").strip().upper()
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM users WHERE public_id = ?", (public_id,)).fetchone()
        return _user_from_row(row)
    finally:
        conn.close()


def _submissions_for_user(conn, user):
    """All forms for a client: Client ID, email, or phone (deduped)."""
    if not user:
        return []
    pid = (user.get("public_id") or "").strip()
    email = (user.get("email") or "").strip().lower()
    phone = phone_digits(user.get("phone"))
    clauses = []
    args = []
    if pid:
        clauses.append("user_public_id = ?")
        args.append(pid)
    if email and "@" in email:
        clauses.append("lower(email) = ?")
        args.append(email)
    if len(phone) >= 10:
        clauses.append("phone LIKE ?")
        args.append("%" + phone[-10:] + "%")
    if not clauses:
        return []
    rows = conn.execute(
        "SELECT * FROM submissions WHERE " + " OR ".join(clauses) + " ORDER BY created_at DESC",
        args
    ).fetchall()
    seen = set()
    forms = []
    for row in rows:
        rec = _submission_from_row(row)
        rec_id = rec.get("id") or ""
        if rec_id in seen:
            continue
        rec_email = (rec.get("email") or "").strip().lower()
        rec_phone = phone_digits(rec.get("phone"))
        rec_pid = rec.get("user_public_id") or ""
        matched = False
        if pid and rec_pid == pid:
            matched = True
        elif email and rec_email == email:
            matched = True
        elif len(phone) >= 10 and len(rec_phone) >= 10 and rec_phone[-10:] == phone[-10:]:
            matched = True
        if matched:
            seen.add(rec_id)
            forms.append(rec)
    return forms


def list_users(query=""):
    init_db()
    conn = get_conn()
    try:
        rows = conn.execute("SELECT * FROM users ORDER BY last_login_at DESC, created_at DESC").fetchall()
        users = [_user_from_row(r) for r in rows]
        for user in users:
            user["form_count"] = len(_submissions_for_user(conn, user))
        if query:
            q = query.strip().lower()
            users = [
                u for u in users
                if q in (u.get("public_id") or "").lower()
                or q in (u.get("name") or "").lower()
                or q in (u.get("email") or "").lower()
                or q in phone_digits(u.get("phone"))
            ]
        return users
    finally:
        conn.close()


def get_client_profile(public_id):
    user = get_user_by_public_id(public_id)
    if not user:
        return None
    conn = get_conn()
    try:
        forms = _submissions_for_user(conn, user)
        user["form_count"] = len(forms)
        user["submissions"] = forms
        return user
    finally:
        conn.close()


def _user_from_row(row):
    if not row:
        return None
    keys = row.keys()
    return {
        "id": row["id"],
        "public_id": row["public_id"] if "public_id" in keys else "",
        "email": row["email"],
        "name": row["name"],
        "phone": row["phone"] or "",
        "method": row["method"],
        "created_at": row["created_at"],
        "last_login_at": row["last_login_at"]
    }


# ── OTPs ──

def set_otp(email, otp, expires_at, phone=""):
    init_db()
    email = (email or "").strip().lower()
    phone = "".join(ch for ch in str(phone or "") if ch.isdigit())
    now = time.time()
    with _lock:
        conn = get_conn()
        try:
            conn.execute(
                """INSERT INTO otps
                   (email, otp, expires_at, created_at, phone, attempts, last_sent_at)
                   VALUES (?, ?, ?, ?, ?, 0, ?)
                   ON CONFLICT(email) DO UPDATE SET
                     otp = excluded.otp,
                     expires_at = excluded.expires_at,
                     created_at = excluded.created_at,
                     phone = excluded.phone,
                     attempts = 0,
                     last_sent_at = excluded.last_sent_at""",
                (email, str(otp), float(expires_at), now_str(), phone, now)
            )
            conn.commit()
        finally:
            conn.close()


def get_otp(email):
    init_db()
    email = (email or "").strip().lower()
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM otps WHERE email = ?", (email,)).fetchone()
        if not row:
            return None
        return {
            "otp": row["otp"],
            "expires_at": row["expires_at"],
            "phone": row["phone"] if "phone" in row.keys() else "",
            "attempts": row["attempts"],
            "last_sent_at": row["last_sent_at"],
        }
    finally:
        conn.close()


def increment_otp_attempts(email):
    init_db()
    email = (email or "").strip().lower()
    with _lock:
        conn = get_conn()
        try:
            conn.execute(
                """UPDATE otps
                   SET attempts = attempts + 1
                   WHERE email = ?""",
                (email,)
            )
            conn.commit()
        finally:
            conn.close()


def delete_otp(email):
    init_db()
    email = (email or "").strip().lower()
    with _lock:
        conn = get_conn()
        try:
            conn.execute("DELETE FROM otps WHERE email = ?", (email,))
            conn.commit()
        finally:
            conn.close()


# ── Submissions ──

def _normalize_page(record):
    raw_page = (record.get("page") or "").lower()
    if not record.get("origin_page"):
        if raw_page in ["index", "home", "main", ""]:
            record["origin_page"] = "Main Page"
        elif "finance" in raw_page:
            record["origin_page"] = "Finance Page"
        elif "real-estate" in raw_page:
            record["origin_page"] = "Real Estate Page"
        elif "arch" in raw_page:
            record["origin_page"] = "Architecture Page"
        elif "interior" in raw_page:
            record["origin_page"] = "Interior Design Page"
        else:
            record["origin_page"] = (raw_page or "home").capitalize()

    page = raw_page
    if page in ["index", "main", ""]:
        page = "home"
    if page not in ["finance", "real-estate", "architecture", "interior-design", "home"]:
        page = "home"
    record["page"] = page
    return record


def _insert_submission_conn(conn, record, replace=False):
    record = dict(record)
    record["id"] = record.get("id") or (
        "SUB-" + time.strftime("%Y%m%d") + "-" + str(random.randint(1000, 9999))
    )
    record["created_at"] = record.get("created_at") or now_str()
    record["status"] = record.get("status") or "New"
    record = _normalize_page(record)
    details = record.get("details") if isinstance(record.get("details"), dict) else {}
    form_type = (record.get("form_type") or details.get("Form Type") or details.get("form_type") or "").strip()
    if form_type:
        details = dict(details)
        details["Form Type"] = form_type
    details_json = json.dumps(details, ensure_ascii=False) if details else (record.get("details_json") or "{}")

    raw_email = (record.get("email") or "").strip()
    if raw_email.lower() in ("not provided", "n/a", "none", "-"):
        raw_email = ""
    phone_val = record.get("phone") or ""
    user = None
    if raw_email or len(phone_digits(phone_val)) >= 10:
        user = _upsert_user_conn(conn, {
            "name": record.get("name") or "",
            "email": raw_email,
            "phone": phone_val,
            "method": "form"
        })
    user_public_id = (user or {}).get("public_id") or ""
    record["user_public_id"] = user_public_id
    if user and user.get("public_id"):
        details = dict(details)
        details["Client ID"] = user["public_id"]
        details_json = json.dumps(details, ensure_ascii=False)

    scheduled_at = record.get("scheduled_at")
    if scheduled_at in (None, "", 0):
        scheduled_at = parse_scheduled_at(record.get("slot") or "")
    record["scheduled_at"] = scheduled_at
    if scheduled_at:
        print(
            f"[Reminders] Visit stored for {record.get('email') or 'client'} at "
            f"{format_scheduled_at(scheduled_at)} (24h / 2h / at-time emails)",
            flush=True
        )

    cols = """id, page, origin_page, name, email, phone, service, slot, message, subject,
              status, admin_notes, details_json, user_public_id, scheduled_at,
              reminder_24h_sent, reminder_2h_sent, reminder_due_sent, created_at, updated_at"""
    values = (
        record["id"],
        record.get("page", "home"),
        record.get("origin_page", ""),
        record.get("name", ""),
        record.get("email", ""),
        record.get("phone", ""),
        record.get("service", ""),
        record.get("slot", ""),
        record.get("message", ""),
        record.get("subject", ""),
        record.get("status", "New"),
        record.get("admin_notes", "") or "",
        details_json,
        user_public_id,
        scheduled_at,
        int(record.get("reminder_24h_sent") or 0),
        int(record.get("reminder_2h_sent") or 0),
        int(record.get("reminder_due_sent") or 0),
        record["created_at"],
        record.get("updated_at")
    )
    verb = "INSERT OR REPLACE" if replace else "INSERT"
    conn.execute(f"{verb} INTO submissions ({cols}) VALUES ({','.join(['?'] * 20)})", values)
    return record


def add_submission(record):
    init_db()
    with _lock:
        conn = get_conn()
        try:
            saved = _insert_submission_conn(conn, record, replace=False)
            conn.execute(
                """DELETE FROM submissions WHERE id NOT IN (
                     SELECT id FROM (
                       SELECT id FROM submissions ORDER BY created_at DESC LIMIT 1000
                     )
                   )"""
            )
            conn.commit()
            return get_submission(saved["id"]) or saved
        finally:
            conn.close()


def get_submission(sub_id):
    init_db()
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM submissions WHERE id = ?", (sub_id,)).fetchone()
        return _submission_from_row(row)
    finally:
        conn.close()


def get_submissions(page_filter=None):
    init_db()
    conn = get_conn()
    try:
        rows = conn.execute("SELECT * FROM submissions ORDER BY created_at DESC").fetchall()
        items = [_submission_from_row(r) for r in rows]
    finally:
        conn.close()

    if not page_filter or page_filter == "all":
        return items

    if page_filter == "finance":
        return [item for item in items if item.get("page") == "finance" or any(
            w in (str(item.get("service", "")) + " " + str(item.get("message", ""))).lower()
            for w in ["loan", "finance", "emi", "rates", "interest", "mortgage"]
        )]
    if page_filter == "real-estate":
        return [item for item in items if item.get("page") == "real-estate" or any(
            w in (str(item.get("service", "")) + " " + str(item.get("message", ""))).lower()
            for w in ["property", "estate", "visit", "flat", "locality", "tour", "villa"]
        )]
    if page_filter == "architecture":
        return [item for item in items if item.get("page") == "architecture" or any(
            w in (str(item.get("service", "")) + " " + str(item.get("message", ""))).lower()
            for w in ["arch", "drawing", "plan", "structural", "blueprint", "construction"]
        )]
    if page_filter == "interior-design":
        return [item for item in items if item.get("page") == "interior-design" or any(
            w in (str(item.get("service", "")) + " " + str(item.get("message", ""))).lower()
            for w in ["interior", "decor", "styling", "modular", "renovation", "furniture"]
        )]
    if page_filter in ["home", "main"]:
        return [item for item in items if item.get("page") in ["home", "main", "index"]
                or str(item.get("origin_page", "")).lower() in ["main page", "home", "index"]]
    return [item for item in items if item.get("page") == page_filter]


def update_submission_status(sub_id, new_status=None, notes=None):
    init_db()
    with _lock:
        conn = get_conn()
        try:
            row = conn.execute("SELECT * FROM submissions WHERE id = ?", (sub_id,)).fetchone()
            if not row:
                return False
            if new_status:
                conn.execute("UPDATE submissions SET status = ?, updated_at = ? WHERE id = ?",
                             (new_status, now_str(), sub_id))
            if notes is not None:
                conn.execute("UPDATE submissions SET admin_notes = ?, updated_at = ? WHERE id = ?",
                             (notes, now_str(), sub_id))
            conn.commit()
            return True
        finally:
            conn.close()


def update_submission(sub_id, fields):
    init_db()
    allowed = ["name", "email", "phone", "service", "slot", "status", "message",
               "admin_notes", "assigned_to", "page", "subject", "origin_page",
               "user_public_id", "scheduled_at"]
    with _lock:
        conn = get_conn()
        try:
            row = conn.execute("SELECT * FROM submissions WHERE id = ?", (sub_id,)).fetchone()
            if not row:
                return False
            payload = dict(fields or {})
            name = payload.get("name", row["name"])
            email = payload.get("email", row["email"])
            phone = payload.get("phone", row["phone"])
            if any(k in payload for k in ("name", "email", "phone")):
                user = _upsert_user_conn(conn, {
                    "name": name,
                    "email": email,
                    "phone": phone,
                    "method": "form"
                })
                if user:
                    payload["user_public_id"] = user.get("public_id") or ""
            if "slot" in payload:
                new_sched = parse_scheduled_at(payload.get("slot") or "")
                payload["scheduled_at"] = new_sched
                old_sched = row["scheduled_at"] if "scheduled_at" in row.keys() else None
                if new_sched != old_sched:
                    payload["reminder_24h_sent"] = 0
                    payload["reminder_2h_sent"] = 0
                    payload["reminder_due_sent"] = 0
                    allowed = allowed + ["reminder_24h_sent", "reminder_2h_sent", "reminder_due_sent"]
            sets = []
            values = []
            for field in allowed:
                if field in payload:
                    sets.append(f"{field} = ?")
                    values.append(payload[field])
            if not sets:
                return True
            sets.append("updated_at = ?")
            values.append(now_str())
            values.append(sub_id)
            conn.execute(f"UPDATE submissions SET {', '.join(sets)} WHERE id = ?", values)
            conn.commit()
            return True
        finally:
            conn.close()


def delete_submissions(ids=None, page=None):
    init_db()
    with _lock:
        conn = get_conn()
        try:
            if ids:
                placeholders = ",".join("?" * len(ids))
                cursor = conn.execute(
                    f"DELETE FROM submissions WHERE id IN ({placeholders})",
                    list(ids),
                )
            elif page == "all":
                cursor = conn.execute("DELETE FROM submissions")
            elif page:
                cursor = conn.execute("DELETE FROM submissions WHERE page = ?", (page,))
            else:
                return 0
            conn.commit()
            return cursor.rowcount
        finally:
            conn.close()


def _submission_from_row(row):
    if not row:
        return None
    keys = row.keys()
    details = {}
    try:
        details = json.loads(row["details_json"] or "{}")
    except Exception:
        details = {}
    rec = {
        "id": row["id"],
        "page": row["page"],
        "origin_page": row["origin_page"] or "",
        "name": row["name"] or "",
        "email": row["email"] or "",
        "phone": row["phone"] or "",
        "service": row["service"] or "",
        "slot": row["slot"] or "",
        "message": row["message"] or "",
        "subject": row["subject"] or "",
        "status": row["status"] or "New",
        "admin_notes": row["admin_notes"] or "",
        "assigned_to": row["assigned_to"] if "assigned_to" in keys else "",
        "user_public_id": row["user_public_id"] if "user_public_id" in keys else "",
        "scheduled_at": row["scheduled_at"] if "scheduled_at" in keys else None,
        "scheduled_label": format_scheduled_at(row["scheduled_at"] if "scheduled_at" in keys else None),
        "reminder_24h_sent": int(row["reminder_24h_sent"] or 0) if "reminder_24h_sent" in keys else 0,
        "reminder_2h_sent": int(row["reminder_2h_sent"] or 0) if "reminder_2h_sent" in keys else 0,
        "reminder_due_sent": int(row["reminder_due_sent"] or 0) if "reminder_due_sent" in keys else 0,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"]
    }
    rec["form_type"] = (details.get("Form Type") or details.get("form_type") or "")
    if details:
        rec["details"] = details
    return rec


def collect_due_reminders():
    init_db()
    now = time.time()
    conn = get_conn()
    try:
        rows = conn.execute(
            """SELECT * FROM submissions
               WHERE scheduled_at IS NOT NULL
                 AND IFNULL(status, 'New') NOT IN ('Completed', 'Cancelled')"""
        ).fetchall()
    finally:
        conn.close()

    due = []
    for row in rows:
        rec = _submission_from_row(row)
        sched = rec.get("scheduled_at")
        if not sched:
            continue
        hours_left = (float(sched) - now) / 3600.0
        kind = None
        # At the booked time (catch-up for 2 hours after the slot)
        if not rec.get("reminder_due_sent") and -2.0 <= hours_left <= 0.25:
            kind = "due"
        # 2 hours before (catch-up until the visit starts)
        elif not rec.get("reminder_2h_sent") and 0 < hours_left <= 2.25:
            kind = "2h"
        # 24 hours before (catch-up until 3 hours before the visit)
        elif not rec.get("reminder_24h_sent") and 3.0 < hours_left <= 24.5:
            kind = "24h"
        if kind:
            rec["reminder_kind"] = kind
            rec["hours_left"] = hours_left
            due.append(rec)
    return due


def mark_reminder_sent(sub_id, kind):
    col = {
        "24h": "reminder_24h_sent",
        "2h": "reminder_2h_sent",
        "due": "reminder_due_sent"
    }.get(kind)
    if not col:
        return False
    init_db()
    with _lock:
        conn = get_conn()
        try:
            conn.execute(
                f"UPDATE submissions SET {col} = 1, updated_at = ? WHERE id = ?",
                (now_str(), sub_id)
            )
            conn.commit()
            return True
        finally:
            conn.close()


def reminder_status_for(rec, now=None):
    now = now if now is not None else time.time()
    sched = rec.get("scheduled_at")
    if not sched:
        return {
            "label": "No timed booking",
            "pending": [],
            "items": []
        }
    items = []
    pending = []

    def add(sent, name, fire_at):
        if sent:
            items.append({"name": name, "state": "sent"})
            return
        if now < fire_at:
            items.append({"name": name, "state": "pending"})
            pending.append(name)
        elif now <= float(sched) + 15 * 60:
            items.append({"name": name, "state": "due"})
            pending.append(name)
        else:
            items.append({"name": name, "state": "not sent"})
            pending.append(name)

    add(rec.get("reminder_24h_sent"), "24h reminder", float(sched) - 24 * 3600)
    add(rec.get("reminder_2h_sent"), "2h reminder", float(sched) - 2 * 3600)
    add(rec.get("reminder_due_sent"), "at scheduled time", float(sched))
    if pending:
        label = "Pending: " + ", ".join(pending)
    else:
        label = "All reminders sent"
    return {"label": label, "pending": pending, "items": items}


def summarize_submission(rec):
    if not rec:
        return "No form found."
    rstat = reminder_status_for(rec)
    msg = (rec.get("message") or "").strip()
    if len(msg) > 280:
        msg = msg[:277] + "..."
    lines = [
        "Form " + str(rec.get("id") or ""),
        "Client ID: " + (rec.get("user_public_id") or "—"),
        "Name: " + (rec.get("name") or "—"),
        "Email: " + (rec.get("email") or "—"),
        "Phone: " + (rec.get("phone") or "—"),
        "Page: " + (rec.get("origin_page") or rec.get("page") or "—"),
        "Request: " + (rec.get("service") or "—"),
        "Schedule: " + (rec.get("scheduled_label") or rec.get("slot") or "Flexible"),
        "Status: " + (rec.get("status") or "New"),
        "Received: " + (rec.get("created_at") or "—"),
        "Reminders: " + rstat["label"],
    ]
    if msg:
        lines.append("Message: " + msg)
    return "\n".join(lines)


def get_work_queue():
    items = [
        s for s in get_submissions()
        if (s.get("status") or "New") in ("New", "In Review")
    ]
    items.sort(key=lambda s: s.get("created_at") or "")
    return items


def next_in_queue(after_id=None):
    queue = get_work_queue()
    if not queue:
        return {"current": None, "next": None, "queue": [], "remaining": 0}
    if not after_id:
        return {
            "current": queue[0],
            "next": queue[1] if len(queue) > 1 else None,
            "queue": queue,
            "remaining": len(queue)
        }
    for i, item in enumerate(queue):
        if item.get("id") == after_id:
            return {
                "current": item,
                "next": queue[i + 1] if i + 1 < len(queue) else None,
                "queue": queue,
                "remaining": max(0, len(queue) - i)
            }
    return {
        "current": queue[0],
        "next": queue[1] if len(queue) > 1 else None,
        "queue": queue,
        "remaining": len(queue)
    }


def list_pending_schedules():
    now = time.time()
    upcoming = []
    for rec in get_submissions():
        if (rec.get("status") or "") in ("Completed", "Cancelled"):
            continue
        sched = rec.get("scheduled_at")
        if not sched:
            continue
        status = reminder_status_for(rec, now)
        rec = dict(rec)
        rec["reminder_status"] = status
        rec["has_pending_reminder"] = bool(status.get("pending"))
        if float(sched) + 15 * 60 >= now or status.get("pending"):
            upcoming.append(rec)
    upcoming.sort(key=lambda s: s.get("scheduled_at") or 0)
    return upcoming


def find_client_or_form(query):
    raw = (query or "").strip()
    if not raw:
        return {"client": None, "form": None}
    key = raw.upper()
    if key.startswith("FP-"):
        return {"client": get_client_profile(key), "form": None}
    if key.startswith("SUB-"):
        form = get_submission(raw if raw.startswith("SUB-") else key)
        client = get_client_profile((form or {}).get("user_public_id") or "") if form else None
        return {"client": client, "form": form}
    users = list_users(raw)
    if users:
        profile = get_client_profile(users[0].get("public_id") or "")
        forms = (profile or {}).get("submissions") or []
        return {"client": profile, "form": forms[0] if forms else None}
    for rec in get_submissions():
        blob = " ".join([
            rec.get("id") or "",
            rec.get("name") or "",
            rec.get("email") or "",
            rec.get("phone") or "",
            rec.get("user_public_id") or ""
        ]).lower()
        if raw.lower() in blob:
            client = get_client_profile(rec.get("user_public_id") or "")
            return {"client": client, "form": rec}
    return {"client": None, "form": None}


# ── Published listings (admin items) ──

def _details_from_payload(payload):
    details = payload.get("details")
    if isinstance(details, dict):
        return details
    raw = payload.get("details_json")
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}


def _upsert_item_conn(conn, payload):
    item_id = payload.get("id") or ("item-" + str(int(time.time())) + "-" + str(random.randint(100, 999)))
    created = payload.get("created_at") or now_str()
    visible = payload.get("visible")
    if visible is None:
        visible = True
    details = _details_from_payload(payload)
    details_json = json.dumps(details, ensure_ascii=False)
    conn.execute(
        """INSERT INTO admin_items
           (id, page, type, title, subtitle, location, badge, description, specs, image_url, details_json, visible, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(id) DO UPDATE SET
             page = excluded.page,
             type = excluded.type,
             title = excluded.title,
             subtitle = excluded.subtitle,
             location = excluded.location,
             badge = excluded.badge,
             description = excluded.description,
             specs = excluded.specs,
             image_url = excluded.image_url,
             details_json = excluded.details_json,
             visible = excluded.visible,
             updated_at = excluded.updated_at""",
        (
            item_id,
            payload.get("page") or "home",
            payload.get("type") or "",
            payload.get("title") or "Untitled",
            payload.get("subtitle") or "",
            payload.get("location") or "",
            payload.get("badge") or "",
            payload.get("description") or "",
            payload.get("specs") or "",
            payload.get("imageUrl") or payload.get("image_url") or "",
            details_json,
            1 if visible else 0,
            created,
            payload.get("updated_at") or now_str()
        )
    )
    payload = dict(payload)
    payload["id"] = item_id
    payload["created_at"] = created
    payload["updated_at"] = payload.get("updated_at") or now_str()
    payload["visible"] = bool(visible)
    return payload


def get_admin_items(page_filter=None):
    init_db()
    conn = get_conn()
    try:
        if page_filter and page_filter != "all":
            rows = conn.execute(
                "SELECT * FROM admin_items WHERE page = ? ORDER BY created_at DESC",
                (page_filter,)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM admin_items ORDER BY created_at DESC").fetchall()
        return [_item_from_row(r) for r in rows]
    finally:
        conn.close()


def upsert_admin_item(payload):
    init_db()
    with _lock:
        conn = get_conn()
        try:
            saved = _upsert_item_conn(conn, payload)
            conn.commit()
            items = [_item_from_row(r) for r in conn.execute(
                "SELECT * FROM admin_items WHERE id = ?", (saved["id"],)
            ).fetchall()]
            return items[0] if items else saved
        finally:
            conn.close()


def delete_admin_items(ids=None, page=None):
    init_db()
    with _lock:
        conn = get_conn()
        try:
            if ids:
                placeholders = ",".join("?" * len(ids))
                cursor = conn.execute(
                    f"DELETE FROM admin_items WHERE id IN ({placeholders})",
                    list(ids),
                )
            elif page == "all":
                cursor = conn.execute("DELETE FROM admin_items")
            elif page:
                cursor = conn.execute("DELETE FROM admin_items WHERE page = ?", (page,))
            else:
                return 0
            conn.commit()
            return cursor.rowcount
        finally:
            conn.close()


def _item_from_row(row):
    if not row:
        return None
    details = {}
    try:
        if "details_json" in row.keys():
            details = json.loads(row["details_json"] or "{}")
            if not isinstance(details, dict):
                details = {}
    except Exception:
        details = {}
    return {
        "id": row["id"],
        "page": row["page"],
        "type": row["type"] or "",
        "title": row["title"],
        "subtitle": row["subtitle"] or "",
        "location": row["location"] or "",
        "badge": row["badge"] or "",
        "description": row["description"] or "",
        "specs": row["specs"] or "",
        "imageUrl": row["image_url"] or "",
        "details": details,
        "visible": bool(row["visible"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"]
    }


# ── Email log & admin sessions ──

def log_email(recipient, subject, kind, success, error_code=""):
    init_db()
    with _lock:
        conn = get_conn()
        try:
            conn.execute(
                """INSERT INTO email_log (recipient, subject, kind, success, error_code, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (recipient, subject or "", kind or "notification", 1 if success else 0, error_code or "", now_str())
            )
            conn.commit()
        finally:
            conn.close()


def count_recent_emails(recipient, minutes=10):
    init_db()
    cutoff = datetime.fromtimestamp(
        time.time() - (minutes * 60)
    ).strftime("%Y-%m-%d %H:%M:%S")

    conn = get_conn()
    try:
        row = conn.execute(
            """SELECT COUNT(*) AS total
               FROM email_log
               WHERE recipient = ? COLLATE NOCASE
               AND created_at >= ?""",
            ((recipient or "").strip(), cutoff)
        ).fetchone()
        return int(row["total"])
    finally:
        conn.close()


def create_admin_session(token, email):
    init_db()
    with _lock:
        conn = get_conn()
        try:
            conn.execute(
                """INSERT OR REPLACE INTO admin_sessions (token, email, created_at, expires_at)
                   VALUES (?, ?, ?, ?)""",
                (token, email, now_str(), time.time() + 86400)
            )
            conn.commit()
        finally:
            conn.close()
