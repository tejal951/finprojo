import hashlib
import hmac
import html
import json
import logging
import os
import secrets
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

from django.conf import settings
from django.db import connection, transaction


logger = logging.getLogger(__name__)
OTP_COOLDOWN_SECONDS = 60
OTP_LIFETIME_SECONDS = 600
OTP_MAX_ATTEMPTS = 5
PUBLIC_ID_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class OTPError(Exception):
    def __init__(self, message, status, code, retry_after=None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code
        self.retry_after = retry_after


def _ensure_postgres():
    if connection.vendor != "postgresql":
        raise RuntimeError("Persistent OTP storage requires PostgreSQL.")


def _ensure_tables(cursor):
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS fp_otp_challenges (
            email VARCHAR(254) PRIMARY KEY,
            code_hash VARCHAR(64) NOT NULL,
            phone VARCHAR(32) NOT NULL,
            expires_at DOUBLE PRECISION NOT NULL,
            last_sent_at DOUBLE PRECISION NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS fp_registered_clients (
            id BIGSERIAL PRIMARY KEY,
            public_id VARCHAR(32) NOT NULL UNIQUE,
            email VARCHAR(254) NOT NULL UNIQUE,
            name VARCHAR(150) NOT NULL DEFAULT '',
            phone VARCHAR(32) NOT NULL DEFAULT '',
            method VARCHAR(16) NOT NULL DEFAULT 'otp',
            created_at TIMESTAMPTZ NOT NULL,
            last_login_at TIMESTAMPTZ NOT NULL
        )
        """
    )


def _code_hash(email, phone, code):
    message = "{}:{}:{}".format(email, phone, code).encode("utf-8")
    key = settings.SECRET_KEY.encode("utf-8")
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def _send_email(email, name, code, phone):
    api_key = os.environ.get("RESEND_API_KEY", "").strip()
    sender = os.environ.get("EMAIL_FROM", "").strip()
    if not api_key or not sender:
        raise OTPError(
            "Email delivery is not configured. Set RESEND_API_KEY and EMAIL_FROM in the backend environment.",
            503,
            "EMAIL_NOT_CONFIGURED",
        )

    subject = "{} is your FinProp verification code".format(code)
    safe_name = html.escape(name)
    html_content = (
        "<div style=\"font-family:Arial,sans-serif;max-width:520px;margin:auto;color:#242424\">"
        "<h2>FinProp verification code</h2>"
        "<p>Hello <strong>{}</strong>, use this code to complete registration:</p>"
        "<p style=\"font-size:32px;font-weight:bold;letter-spacing:8px\">{}</p>"
        "<p>This code expires in 10 minutes and verifies the mobile ending in {}.</p>"
        "<p>If you did not request this code, you can ignore this email.</p></div>"
    ).format(safe_name, code, html.escape(phone[-4:]))
    text_content = (
        "Hello {},\n\nYour FinProp verification code is: {}\n"
        "It expires in 10 minutes and verifies the mobile ending in {}.\n"
        "If you did not request this code, ignore this email."
    ).format(name, code, phone[-4:])
    request = urllib.request.Request(
        "https://api.resend.com/emails",
        data=json.dumps({
            "from": sender,
            "to": [email],
            "subject": subject,
            "html": html_content,
            "text": text_content,
        }).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + api_key,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            if response.status not in (200, 201):
                raise OTPError("Email provider did not accept the message.", 502, "EMAIL_SEND_FAILED")
    except urllib.error.HTTPError as error:
        logger.warning("Resend rejected an OTP email with HTTP %s", error.code)
        raise OTPError("Email provider could not deliver the verification code.", 502, "EMAIL_SEND_FAILED")
    except (urllib.error.URLError, TimeoutError, OSError):
        logger.exception("Could not reach the email provider while sending an OTP")
        raise OTPError("Email delivery is temporarily unavailable. Please try again.", 502, "EMAIL_SEND_FAILED")


def send_otp(email, name, phone):
    _ensure_postgres()
    now = time.time()
    code = "{:06d}".format(secrets.randbelow(900000) + 100000)
    digest = _code_hash(email, phone, code)

    with transaction.atomic():
        with connection.cursor() as cursor:
            _ensure_tables(cursor)
            cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [email])
            cursor.execute(
                "SELECT last_sent_at FROM fp_otp_challenges WHERE email = %s FOR UPDATE",
                [email],
            )
            previous = cursor.fetchone()
            if previous:
                remaining = OTP_COOLDOWN_SECONDS - (now - float(previous[0]))
                if remaining > 0:
                    retry_after = int(remaining) + 1
                    raise OTPError(
                        "Please wait {} seconds before requesting another OTP.".format(retry_after),
                        429,
                        "OTP_RATE_LIMITED",
                        retry_after,
                    )
            cursor.execute(
                """
                INSERT INTO fp_otp_challenges
                    (email, code_hash, phone, expires_at, last_sent_at, attempts)
                VALUES (%s, %s, %s, %s, %s, 0)
                ON CONFLICT (email) DO UPDATE SET
                    code_hash = EXCLUDED.code_hash,
                    phone = EXCLUDED.phone,
                    expires_at = EXCLUDED.expires_at,
                    last_sent_at = EXCLUDED.last_sent_at,
                    attempts = 0
                """,
                [email, digest, phone, now + OTP_LIFETIME_SECONDS, now],
            )

    try:
        _send_email(email, name, code, phone)
    except OTPError:
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(
                    "DELETE FROM fp_otp_challenges WHERE email = %s AND code_hash = %s",
                    [email, digest],
                )
        raise

    return {
        "success": True,
        "delivered": True,
        "recipient": email,
        "message": "Verification code delivered. Please check your inbox.",
    }


def _new_public_id(cursor, email):
    seed = int.from_bytes(hashlib.sha256(email.encode("utf-8")).digest()[:10], "big")
    chars = []
    for _ in range(6):
        chars.append(PUBLIC_ID_ALPHABET[seed % len(PUBLIC_ID_ALPHABET)])
        seed //= len(PUBLIC_ID_ALPHABET)
    base = "FP-" + "".join(chars)
    candidate = base
    suffix = 0
    while True:
        cursor.execute(
            "SELECT 1 FROM fp_registered_clients WHERE public_id = %s AND email <> %s",
            [candidate, email],
        )
        if not cursor.fetchone():
            return candidate
        suffix += 1
        candidate = base + PUBLIC_ID_ALPHABET[suffix % len(PUBLIC_ID_ALPHABET)]


def get_registered_client(email):
    _ensure_postgres()
    with connection.cursor() as cursor:
        _ensure_tables(cursor)
        cursor.execute(
            "SELECT id, public_id, email, name, phone, method, created_at, last_login_at "
            "FROM fp_registered_clients WHERE email = %s",
            [email],
        )
        user = cursor.fetchone()
    if not user:
        return None
    return {
        "id": user[0],
        "public_id": user[1],
        "email": user[2],
        "name": user[3],
        "phone": user[4],
        "method": user[5],
        "created_at": user[6].isoformat(),
        "last_login_at": user[7].isoformat(),
    }


def verify_otp(email, submitted_code, name, phone):
    _ensure_postgres()
    now = time.time()
    error = None
    user = None

    with transaction.atomic():
        with connection.cursor() as cursor:
            _ensure_tables(cursor)
            cursor.execute(
                "SELECT code_hash, phone, expires_at, attempts "
                "FROM fp_otp_challenges WHERE email = %s FOR UPDATE",
                [email],
            )
            record = cursor.fetchone()
            if not record:
                error = OTPError(
                    "No active OTP found for this email. Please request a new code.",
                    400,
                    "NO_OTP_FOUND",
                )
            else:
                expected_hash, saved_phone, expires_at, attempts = record
                if now > float(expires_at):
                    cursor.execute("DELETE FROM fp_otp_challenges WHERE email = %s", [email])
                    error = OTPError(
                        "The OTP code has expired. Please request a new one.",
                        400,
                        "OTP_EXPIRED",
                    )
                elif saved_phone != phone:
                    error = OTPError(
                        "This OTP was issued for a different mobile number. Request a new code.",
                        400,
                        "PHONE_MISMATCH",
                    )
                elif int(attempts) >= OTP_MAX_ATTEMPTS:
                    cursor.execute("DELETE FROM fp_otp_challenges WHERE email = %s", [email])
                    error = OTPError(
                        "Too many incorrect verification attempts. Please request a new code.",
                        400,
                        "OTP_ATTEMPTS_EXCEEDED",
                    )
                elif not hmac.compare_digest(expected_hash, _code_hash(email, phone, submitted_code)):
                    next_attempts = int(attempts) + 1
                    if next_attempts >= OTP_MAX_ATTEMPTS:
                        cursor.execute("DELETE FROM fp_otp_challenges WHERE email = %s", [email])
                        error = OTPError(
                            "Too many incorrect verification attempts. Please request a new code.",
                            400,
                            "OTP_ATTEMPTS_EXCEEDED",
                        )
                    else:
                        cursor.execute(
                            "UPDATE fp_otp_challenges SET attempts = %s WHERE email = %s",
                            [next_attempts, email],
                        )
                        error = OTPError(
                            "Incorrect verification code. Please check and try again. {} attempts remaining.".format(
                                OTP_MAX_ATTEMPTS - next_attempts
                            ),
                            400,
                            "INVALID_OTP",
                        )
                else:
                    cursor.execute("DELETE FROM fp_otp_challenges WHERE email = %s", [email])
                    cursor.execute(
                        "SELECT id, public_id, email, name, phone, method, created_at "
                        "FROM fp_registered_clients WHERE email = %s",
                        [email],
                    )
                    existing = cursor.fetchone()
                    now_utc = datetime.now(timezone.utc)
                    if existing:
                        cursor.execute(
                            """
                            UPDATE fp_registered_clients
                            SET name = %s, phone = %s, method = 'otp', last_login_at = %s
                            WHERE email = %s
                            RETURNING id, public_id, email, name, phone, method, created_at
                            """,
                            [name or existing[3], phone, now_utc, email],
                        )
                    else:
                        public_id = _new_public_id(cursor, email)
                        cursor.execute(
                            """
                            INSERT INTO fp_registered_clients
                                (public_id, email, name, phone, method, created_at, last_login_at)
                            VALUES (%s, %s, %s, %s, 'otp', %s, %s)
                            RETURNING id, public_id, email, name, phone, method, created_at
                            """,
                            [public_id, email, name or "Client", phone, now_utc, now_utc],
                        )
                    user = cursor.fetchone()

    if error:
        raise error
    return {
        "success": True,
        "message": "OTP verified successfully.",
        "user": {
            "id": user[0],
            "public_id": user[1],
            "email": user[2],
            "name": user[3],
            "phone": user[4],
            "method": user[5],
            "created_at": user[6].isoformat(),
            "last_login_at": now_utc.isoformat(),
        },
    }
