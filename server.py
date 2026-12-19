#!/usr/bin/env python3
"""
FinProp Management Pvt. Ltd. - Integrated Web & Real Email Delivery Server
- Serves static website files (HTML, CSS, JS, images)
- Handles real transactional email delivery via Gmail SMTP (finprop.support@gmail.com)
- Handles OTP generation, dispatch, and verification
- Provides fallback test mode when SMTP credentials are not yet entered
"""

import os
import sys
import json
import time
import random
import socket
import smtplib
import email.utils
import re
import threading
import urllib.request
import urllib.error
from urllib.parse import urlencode
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

import database as db

# Ensure immediate unbuffered console output
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(line_buffering=True)
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(line_buffering=True)

# ── Configuration ──
PORT = 5500
HOST = "127.0.0.1"
DEFAULT_SENDER = "finprop.support@gmail.com"
SENDER_NAME = "FinProp Support"
ADMIN_FIXED_EMAIL = "admin.finprop@gmail.com"

# SQLite database lives in data/finprop.db (see database.py)

def load_env():
    """Load environment variables from .env file whenever called."""
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if os.path.exists(env_path):
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        k = k.strip()
                        v = v.strip().strip('"').strip("'")
                        if k:
                            os.environ[k] = v
        except Exception as e:
            print(f"[Warning] Error reading .env file: {e}")

load_env()

GEOCODE_CACHE = {}
GEOCODE_LOCK = threading.Lock()
COORD_AT = re.compile(r"@(-?\d{1,2}\.\d+)\s*,\s*(-?\d{1,3}\.\d+)")
COORD_BANG = re.compile(r"!3d(-?\d{1,2}\.\d+)!4d(-?\d{1,3}\.\d+)")
COORD_QUERY = re.compile(r"[?&](?:q|query|ll)=(-?\d{1,2}\.\d+)[+,/%20 ]+(-?\d{1,3}\.\d+)", re.I)
COORD_PAIR = re.compile(r"(-?\d{1,2}\.\d+)\s*[, ]\s*(-?\d{1,3}\.\d+)")


def parse_lat_lng(text):
    s = str(text or "").strip()
    if not s:
        return None
    match = COORD_AT.search(s) or COORD_BANG.search(s) or COORD_QUERY.search(s)
    if match:
        lat, lng = float(match.group(1)), float(match.group(2))
        if abs(lat) <= 90 and abs(lng) <= 180:
            return {"lat": lat, "lng": lng}
    match = COORD_PAIR.search(s)
    if match:
        lat, lng = float(match.group(1)), float(match.group(2))
        if abs(lat) <= 90 and abs(lng) <= 180:
            return {"lat": lat, "lng": lng}
    return None


def resolve_maps_query(query):
    q = (query or "").strip()[:400]
    if not q:
        return None
    key = q.lower()
    with GEOCODE_LOCK:
        if key in GEOCODE_CACHE:
            return GEOCODE_CACHE[key]
    found = parse_lat_lng(q)
    if not found and q.lower().startswith("http"):
        try:
            req = urllib.request.Request(
                q,
                headers={
                    "User-Agent": "Mozilla/5.0 FinPropMaps/1.0",
                    "Accept": "text/html",
                },
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                final_url = resp.geturl()
                snippet = resp.read(6000).decode("utf-8", "ignore")
            found = parse_lat_lng(final_url) or parse_lat_lng(snippet)
        except Exception as exc:
            print(f"[Maps] URL resolve failed: {exc}", flush=True)
    if not found:
        if re.search(
            r"\b(india|maharashtra|mumbai|pune|delhi|noida|gurgaon|gurugram|"
            r"bangalore|bengaluru|hyderabad|chennai|kolkata|ahmedabad|"
            r"nashik|nagpur|thane|indore|jaipur|goa)\b",
            q,
            re.I,
        ):
            search = q
        else:
            search = q + ", India"
        try:
            url = "https://nominatim.openstreetmap.org/search?" + urlencode({
                "q": search,
                "format": "json",
                "limit": "1",
                "countrycodes": "in",
            })
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "FinProp/1.0 (finprop.support@gmail.com)"},
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if data:
                found = {"lat": float(data[0]["lat"]), "lng": float(data[0]["lon"])}
        except Exception as exc:
            print(f"[Maps] Nominatim failed: {exc}", flush=True)
    with GEOCODE_LOCK:
        GEOCODE_CACHE[key] = found
    return found


def listing_address_query(details, location=""):
    details = details if isinstance(details, dict) else {}
    maps = str(details.get("maps") or "").strip()
    specific = [
        details.get("projectName"),
        details.get("address"),
        details.get("locality"),
        details.get("landmark"),
        details.get("pincode"),
    ]
    if maps and not maps.lower().startswith("http") and not parse_lat_lng(maps):
        specific.insert(0, maps)
    bits = [str(value).strip() for value in specific if value and str(value).strip()]
    if not bits and maps.lower().startswith("http"):
        return ""
    if not bits and location:
        bits.append(str(location).strip())
    if bits:
        bits.extend([
            str(details.get("city") or "Pune").strip(),
            str(details.get("state") or "Maharashtra").strip(),
        ])
    else:
        bits = [details.get("city") or "Pune", details.get("state") or "Maharashtra"]
    return ", ".join(str(b).strip() for b in bits if b and str(b).strip())


def listing_map_query(details, location=""):
    details = details if isinstance(details, dict) else {}
    maps = str(details.get("maps") or "").strip()
    address = listing_address_query(details, location)
    if parse_lat_lng(maps):
        return maps
    if maps.lower().startswith("http"):
        return maps
    return address or maps or str(location or "").strip()


def attach_listing_coords(payload):
    """Resolve and store lat/lng so the public Live Availability map can pin the exact area."""
    if not isinstance(payload, dict):
        return payload
    if (payload.get("page") or "") != "real-estate":
        return payload
    details = payload.get("details")
    if not isinstance(details, dict):
        details = {}
    maps = str(details.get("maps") or "").strip()
    address_query = listing_address_query(details, payload.get("location") or "")
    query = address_query or listing_map_query(details, payload.get("location") or "")
    found = parse_lat_lng(maps)
    if not found and maps.lower().startswith("http"):
        found = resolve_maps_query(maps)
    if not found:
        if query and query != maps:
            found = resolve_maps_query(query)
    if found:
        details["lat"] = found["lat"]
        details["lng"] = found["lng"]
        details["locationCoordinatesSource"] = "admin"
        payload["details"] = details
        if not str(payload.get("location") or "").strip():
            payload["location"] = details.get("locality") or details.get("address") or query
    else:
        details.pop("lat", None)
        details.pop("lng", None)
        details.pop("locationCoordinatesSource", None)
        payload["details"] = details
    return payload

AREA_INTEL = [
    ("hinjewadi phase 1", {
        "locality": "Hinjewadi Phase 1", "pincode": "411057", "maps": "18.5912, 73.7389",
        "landmark": "Near Infotech Park",
        "nearby": "Hinjewadi IT Park, Xion Mall, D-Mart, schools, clinics, and Metro Line 3 access.",
        "invest": "Phase 1 stays in demand for the shortest IT commute and steady tech-driven rentals.",
    }),
    ("hinjewadi phase 2", {
        "locality": "Hinjewadi Phase 2", "pincode": "411057", "maps": "18.5790, 73.7080",
        "landmark": "Near Phase 2 IT campuses",
        "nearby": "IT campuses, daily retail, schools, and improving internal roads toward Wakad.",
        "invest": "More space per rupee than Phase 1, with growing occupancy from expanding IT parks.",
    }),
    ("hinjewadi", {
        "locality": "Hinjewadi", "pincode": "411057", "maps": "18.5916, 73.7380",
        "landmark": "Near Hinjewadi IT Park",
        "nearby": "Infotech Park, Xion Mall, schools, hospitals, and the metro corridor.",
        "invest": "West Pune’s core employment hub — strong rental yield and long-term appreciation.",
    }),
    ("wakad", {
        "locality": "Wakad", "pincode": "411057", "maps": "18.5995, 73.7629",
        "landmark": "Near Wakad Bridge / Dange Chowk",
        "nearby": "Schools, hospitals, Xion Mall, restaurants, and easy links to Hinjewadi and Baner.",
        "invest": "High family demand, ready social infrastructure, and healthy rental occupancy.",
    }),
    ("baner", {
        "locality": "Baner", "pincode": "411045", "maps": "18.5590, 73.7868",
        "landmark": "Near Baner-Pashan Link Road",
        "nearby": "Aundh-Baner retail, schools, hospitals, cafes, and the metro corridor.",
        "invest": "Premium west-Pune address with lifestyle value and resilient resale interest.",
    }),
    ("balewadi", {
        "locality": "Balewadi", "pincode": "411045", "maps": "18.5764, 73.7734",
        "landmark": "Near Balewadi High Street / Sports Complex",
        "nearby": "High Street dining, sports complex, schools, and Baner-Hinjewadi connectivity.",
        "invest": "Lifestyle micro-market with strong weekend retail and mid-premium housing demand.",
    }),
    ("tathawade", {
        "locality": "Tathawade", "pincode": "411033", "maps": "18.6276, 73.7455",
        "landmark": "Near Punawale / Hinjewadi Phase 3",
        "nearby": "Colleges, retail, and growing residential townships toward Hinjewadi Phase 3.",
        "invest": "Entry-ticket growth corridor for first-time buyers serving the IT workforce.",
    }),
    ("pimple saudagar", {
        "locality": "Pimple Saudagar", "pincode": "411027", "maps": "18.5987, 73.7980",
        "landmark": "Near Kunal Icon / Nashik Phata",
        "nearby": "Established schools, hospitals, markets, and Aundh-Hinjewadi road links.",
        "invest": "Mature residential pocket with end-user demand and limited new supply.",
    }),
]


def _blob(*parts):
    return " ".join(str(p or "") for p in parts).strip()


def _match_area(text):
    n = (text or "").lower()
    for key, info in AREA_INTEL:
        if key in n:
            return info
    return {
        "locality": "", "pincode": "", "maps": "18.5204, 73.8567",
        "landmark": "Pune, Maharashtra",
        "nearby": "Schools, hospitals, retail, and city connectivity across Pune.",
        "invest": "Pune west and IT-linked micro-markets continue to show resilient end-user demand.",
    }


def _parse_listing_notes(notes, fields):
    fields = fields if isinstance(fields, dict) else {}
    blob = _blob(notes, fields.get("title"), fields.get("locality"), fields.get("address"),
                 fields.get("bhk"), fields.get("price"), fields.get("propertyType"),
                 fields.get("projectName"), fields.get("badge"))
    low = blob.lower()
    area = _match_area(blob)

    bhk = (fields.get("bhk") or "").strip()
    if not bhk:
        m = re.search(r"(\d)\s*bhk", low)
        bhk = (m.group(1) + " BHK") if m else "2 BHK"

    ptype = (fields.get("propertyType") or "").strip()
    if not ptype:
        if "villa" in low:
            ptype = "Villa"
        elif "plot" in low or "land" in low:
            ptype = "Plot / Land"
        elif "office" in low:
            ptype = "Office"
        elif "shop" in low:
            ptype = "Shop"
        elif "commercial" in low:
            ptype = "Commercial Property"
        elif "independent" in low:
            ptype = "Independent House"
        else:
            ptype = "Apartment / Flat"

    purpose = (fields.get("purpose") or "").strip() or ("Sell" if "sell" in low else "Buy")
    ready = bool(re.search(r"ready(\s*to\s*move)?", low))
    under = "under construction" in low or "uc " in low or "possession" in low
    badge = (fields.get("badge") or "").strip()
    if not badge:
        badge = "Ready to Move" if ready else ("Under Construction" if under else "Prime Pune Locality")

    furnish = (fields.get("furnishing") or "").strip()
    if not furnish:
        if "fully furnish" in low:
            furnish = "Fully furnished"
        elif "semi" in low:
            furnish = "Semi-furnished"
        else:
            furnish = "Unfurnished"

    price = (fields.get("price") or "").strip()
    if not price:
        m = re.search(r"(?:₹\s*)?([\d]+(?:\.\d+)?)\s*(cr|crore|lakh|lac|l)\b", low)
        if m:
            num, unit = m.group(1), m.group(2).lower()
            price = "₹" + num + (" Cr" if unit.startswith("cr") else " Lakh")

    locality = (fields.get("locality") or "").strip() or area.get("locality") or "Pune"
    city = (fields.get("city") or "").strip() or "Pune"
    state = (fields.get("state") or "").strip() or "Maharashtra"
    pincode = (fields.get("pincode") or "").strip() or area.get("pincode") or ""
    maps = (fields.get("maps") or "").strip() or area.get("maps") or ""
    landmark = (fields.get("landmark") or "").strip() or area.get("landmark") or ""
    project = (fields.get("projectName") or "").strip()
    if not project:
        m = re.search(r"(?:project|society|building)\s*[:\-]?\s*([A-Za-z0-9 .&'-]{3,40})", blob, re.I)
        if m:
            project = m.group(1).strip()

    facing = (fields.get("facing") or "").strip()
    if not facing:
        m = re.search(r"(east|west|north|south)(?:[\s-]?facing)?", low)
        if m:
            facing = m.group(1).title() + " facing"

    carpet = (fields.get("carpetArea") or "").strip()
    if not carpet:
        m = re.search(r"([\d,]{3,5})\s*(?:sq\.?\s*ft|sqft)", low)
        if m:
            carpet = m.group(1).replace(",", "") + " sq.ft"
        else:
            n = re.search(r"(\d)", bhk)
            carpet = {1: "480 sq.ft", 2: "720 sq.ft", 3: "980 sq.ft", 4: "1280 sq.ft"}.get(int(n.group(1)) if n else 2, "720 sq.ft")

    amenities = fields.get("amenities") if isinstance(fields.get("amenities"), list) else []
    if not amenities:
        amenities = ["Parking", "Lift", "Security", "Power Backup", "CCTV", "Water Supply"]
        if "gym" in low:
            amenities.append("Gym")
        if "pool" in low:
            amenities.append("Swimming Pool")
        if "club" in low:
            amenities.append("Clubhouse")
        if "garden" in low or "park" in low:
            amenities.append("Garden")
        if "play" in low or "kids" in low:
            amenities.append("Children's Play Area")
        amenities = list(dict.fromkeys(amenities))

    title = (fields.get("title") or "").strip()
    if not title:
        title = f"{bhk} {ptype} in {locality}".replace("Apartment / Flat", "Apartment")

    subtitle = (fields.get("subtitle") or "").strip()
    if not subtitle:
        bits = [bhk, locality, price, badge]
        subtitle = " · ".join([b for b in bits if b])

    why = (fields.get("whyBuy") or "").strip()
    if not why:
        why = (
            f"{title} is a strong {purpose.lower()} option in {locality}, {city}. "
            f"{area.get('invest', '')} "
            f"{'Ready inventory means faster possession and rental start.' if ready else 'Buyers can lock current pricing ahead of further corridor growth.'}"
        ).strip()

    nearby = (fields.get("nearbyFacilities") or "").strip() or area.get("nearby")
    features = (fields.get("specialFeatures") or "").strip()
    if not features:
        features = ", ".join([x for x in [facing, badge, furnish, "covered parking", "gated community"] if x])
    invest = (fields.get("investmentPotential") or "").strip() or area.get("invest")
    price_note = (fields.get("priceNote") or "").strip() or ("Negotiable for serious buyers" if price else "")

    return {
        "title": title,
        "subtitle": subtitle,
        "whyBuy": why,
        "nearbyFacilities": nearby,
        "specialFeatures": features,
        "facing": facing or "East facing",
        "investmentPotential": invest,
        "propertyType": ptype,
        "purpose": purpose,
        "projectName": project,
        "address": (fields.get("address") or "").strip() or f"{locality}, {city}",
        "locality": locality,
        "city": city,
        "state": state,
        "pincode": pincode,
        "maps": maps,
        "landmark": landmark,
        "carpetArea": carpet,
        "builtUpArea": (fields.get("builtUpArea") or "").strip(),
        "plotArea": (fields.get("plotArea") or "").strip(),
        "bhk": bhk,
        "floorNumber": (fields.get("floorNumber") or "").strip(),
        "propertyAge": (fields.get("propertyAge") or "").strip() or ("New" if ready or "new" in low else ""),
        "furnishing": furnish,
        "price": price,
        "priceNote": price_note,
        "amenities": amenities,
        "badge": badge,
    }


def _try_llm_listing(notes, fields):
    load_env()
    key = (os.environ.get("OPENAI_API_KEY") or os.environ.get("GROQ_API_KEY") or "").strip()
    if not key:
        return None
    base = (os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("OPENAI_MODEL") or os.environ.get("GROQ_MODEL") or "gpt-4o-mini"
    if "groq" in base or os.environ.get("GROQ_API_KEY"):
        if "openai.com" in base:
            base = "https://api.groq.com/openai/v1"
        if not os.environ.get("OPENAI_MODEL") and not os.environ.get("GROQ_MODEL"):
            model = "llama-3.1-8b-instant"
    prompt = (
        "You are a Pune real-estate listing assistant for FinProp Management Pvt. Ltd. "
        "Return ONLY compact JSON with keys: title, subtitle, whyBuy, nearbyFacilities, "
        "specialFeatures, facing, investmentPotential, propertyType, purpose, projectName, "
        "address, locality, city, state, pincode, maps, landmark, carpetArea, builtUpArea, "
        "plotArea, bhk, floorNumber, propertyAge, furnishing, price, priceNote, amenities, badge. "
        "city default Pune, state Maharashtra. amenities is an array of short labels. "
        "maps should be lat,lng if known for the locality. Keep copy professional and factual.\n\n"
        "Admin notes:\n" + str(notes or "") + "\n\nExisting fields:\n" + json.dumps(fields or {}, ensure_ascii=False)
    )
    body = json.dumps({
        "model": model,
        "temperature": 0.4,
        "messages": [
            {"role": "system", "content": "Return valid JSON only."},
            {"role": "user", "content": prompt},
        ],
    }).encode("utf-8")
    req = urllib.request.Request(
        base + "/chat/completions",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + key,
            "User-Agent": "FinProp/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=14) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    text = (((raw.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
    text = re.sub(r"^```(?:json)?", "", text).strip()
    text = re.sub(r"```$", "", text).strip()
    data = json.loads(text)
    return data if isinstance(data, dict) else None


def recommend_listing(notes, fields):
    local = _parse_listing_notes(notes, fields)
    try:
        llm = _try_llm_listing(notes, fields)
    except Exception as exc:
        print(f"[Listing AI] LLM skipped: {exc}", flush=True)
        llm = None
    if not llm:
        return local
    merged = dict(local)
    for key, value in llm.items():
        if value in (None, "", [], {}):
            continue
        merged[key] = value
    if not isinstance(merged.get("amenities"), list):
        merged["amenities"] = local.get("amenities") or []
    merged.setdefault("city", "Pune")
    merged.setdefault("state", "Maharashtra")
    return merged

def phone_digits(value):
    return "".join(ch for ch in str(value or "") if ch.isdigit())

def get_smtp_config():
    """Retrieve sender email and Google App Password (re-reads .env dynamically)."""
    load_env()
    sender = os.environ.get("GMAIL_USER", DEFAULT_SENDER).strip()
    # Normalize app password (remove any spaces or dashes user might paste)
    app_pwd = os.environ.get("GMAIL_APP_PASSWORD", "").replace(" ", "").replace("-", "").strip()
    return sender, app_pwd

def send_real_email(recipient_email, subject, html_content, text_content=None):
    """
    Sends a real email through Google SMTP (smtp.gmail.com:587) with TLS.
    Requires a valid 16-character Google App Password.
    Optimized for Primary Inbox deliverability (clean headers, authentic DKIM alignment).
    """
    sender_email, app_password = get_smtp_config()

    if not app_password:
        return {
            "success": False,
            "error_code": "NO_APP_PASSWORD",
            "message": (
                "Google App Password not configured. To send real emails to client inboxes "
                f"from {sender_email}, add GMAIL_APP_PASSWORD to your .env file."
            )
        }

    try:
        msg = MIMEMultipart("alternative")
        msg["From"] = f"{SENDER_NAME} <{sender_email}>"
        msg["To"] = recipient_email
        msg["Subject"] = subject
        msg["Reply-To"] = f"{SENDER_NAME} <{sender_email}>"
        msg["Date"] = email.utils.formatdate(localtime=True)
        msg["Auto-Submitted"] = "auto-generated"

        if text_content:
            msg.attach(MIMEText(text_content, "plain", "utf-8"))
        msg.attach(MIMEText(html_content, "html", "utf-8"))

        ts = time.strftime("%H:%M:%S")
        print(f"[{ts}] [SMTP] Connecting to smtp.gmail.com:587 for recipient: {recipient_email}...", flush=True)
        server = smtplib.SMTP("smtp.gmail.com", 587, timeout=15)
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(sender_email, app_password)
        server.sendmail(sender_email, [recipient_email], msg.as_string())
        server.quit()
        print(f"[{ts}] [SMTP] Successfully delivered email to {recipient_email}!", flush=True)
        return {"success": True, "message": f"Email delivered to {recipient_email}"}

    except smtplib.SMTPAuthenticationError as e:
        err_msg = (
            "Gmail SMTP authentication failed. Please verify that your 16-character Google App Password "
            f"for {sender_email} is correct. Error: {e}"
        )
        print(f"[SMTP Error] {err_msg}", flush=True)
        return {"success": False, "error_code": "AUTH_FAILED", "message": err_msg}
    except Exception as e:
        err_msg = f"Failed to send email to {recipient_email}: {str(e)}"
        print(f"[SMTP Error] {err_msg}", flush=True)
        return {"success": False, "error_code": "SEND_ERROR", "message": err_msg}

def build_otp_html(name, otp_code, recipient_email):
    """Generate clean, high-reputation transactional HTML email for verification code."""
    sender_email, _ = get_smtp_config()
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{otp_code} is your FinProp verification code</title>
</head>
<body style="margin:0; padding:24px 12px; background-color:#f6f8fa; font-family:-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; color:#24292f;">
  <table role="presentation" cellpadding="0" cellspacing="0" style="max-width:540px; margin:0 auto; background-color:#ffffff; border:1px solid #d0d7de; border-radius:12px; width:100%; border-collapse:separate; box-shadow:0 3px 12px rgba(0,0,0,0.04);">
    <tr>
      <td style="padding:28px 32px 20px; text-align:center; border-bottom:1px solid #eaeef2;">
        <span style="font-size:11px; font-weight:700; letter-spacing:0.16em; color:#b48a3c; text-transform:uppercase;">FinProp Management</span>
        <h1 style="margin:8px 0 0; font-size:20px; font-weight:700; color:#1f2328; line-height:1.3;">Email Verification Code</h1>
      </td>
    </tr>
    <tr>
      <td style="padding:28px 32px 24px;">
        <p style="margin:0 0 16px; font-size:15px; line-height:1.5; color:#24292f;">Hello <strong>{name}</strong>,</p>
        <p style="margin:0 0 20px; font-size:15px; line-height:1.5; color:#57606a;">Please use the following single-use verification code to complete your client registration on FinProp:</p>
        
        <div style="background-color:#fcfaf5; border:1px solid #e2c485; border-radius:8px; padding:20px; text-align:center; margin:22px 0;">
          <span style="font-family:'SF Mono', Consolas, 'Courier New', monospace; font-size:36px; font-weight:800; letter-spacing:10px; color:#1f2328;">{otp_code}</span>
        </div>

        <p style="margin:0 0 8px; font-size:13px; color:#57606a; text-align:center;">Valid for 10 minutes &middot; Never share this code with anyone</p>
        <p style="margin:24px 0 0; font-size:13px; line-height:1.5; color:#6e7781;">If you did not request this verification code, please ignore this email or reach our support desk at <a href="mailto:{sender_email}" style="color:#b48a3c; text-decoration:none;">{sender_email}</a>.</p>
      </td>
    </tr>
    <tr>
      <td style="padding:20px 32px; background-color:#f6f8fa; border-top:1px solid #eaeef2; border-bottom-left-radius:12px; border-bottom-right-radius:12px; text-align:center; font-size:12px; color:#8c959f; line-height:1.5;">
        &copy; FinProp Management Pvt. Ltd. &middot; Pune, Maharashtra, India<br>
        Direct Support Desk: <a href="mailto:{sender_email}" style="color:#b48a3c; text-decoration:none;">{sender_email}</a>
      </td>
    </tr>
  </table>
</body>
</html>"""

def build_notification_html(name, subject, message, details=None):
    """Generate clean, high-reputation transactional HTML email for bookings & notices."""
    sender_email, _ = get_smtp_config()
    table_rows = ""
    if details and isinstance(details, dict):
        for k, v in details.items():
            table_rows += f"""
            <tr>
              <td style="padding: 10px 14px; color: #57606a; border-bottom: 1px solid #eaeef2; font-size: 13px; width: 38%;">{k}</td>
              <td style="padding: 10px 14px; color: #1f2328; font-weight: 600; border-bottom: 1px solid #eaeef2; font-size: 13px;">{v}</td>
            </tr>
            """

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{subject}</title>
</head>
<body style="margin:0; padding:24px 12px; background-color:#f6f8fa; font-family:-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; color:#24292f;">
  <table role="presentation" cellpadding="0" cellspacing="0" style="max-width:560px; margin:0 auto; background-color:#ffffff; border:1px solid #d0d7de; border-radius:12px; width:100%; border-collapse:separate; box-shadow:0 3px 12px rgba(0,0,0,0.04);">
    <tr>
      <td style="padding:28px 32px 20px; text-align:center; border-bottom:1px solid #eaeef2;">
        <span style="font-size:11px; font-weight:700; letter-spacing:0.16em; color:#b48a3c; text-transform:uppercase;">FinProp Management</span>
        <h1 style="margin:8px 0 0; font-size:20px; font-weight:700; color:#1f2328; line-height:1.3;">{subject}</h1>
      </td>
    </tr>
    <tr>
      <td style="padding:28px 32px 24px;">
        <p style="margin:0 0 16px; font-size:15px; line-height:1.5; color:#24292f;">Dear <strong>{name}</strong>,</p>
        <p style="margin:0 0 20px; font-size:15px; line-height:1.6; color:#4a5568;">{message}</p>
        
        {f'<table role="presentation" style="width:100%; border-collapse:collapse; margin:20px 0; background-color:#fbfcfd; border:1px solid #e1e4e8; border-radius:8px; overflow:hidden;"><tbody>{table_rows}</tbody></table>' if table_rows else ''}
        
        <p style="margin:20px 0 0; font-size:13px; line-height:1.5; color:#6e7781;">For modifications or priority assistance, our senior advisory desk is at your service at <a href="mailto:{sender_email}" style="color:#b48a3c; text-decoration:none;">{sender_email}</a>.</p>
      </td>
    </tr>
    <tr>
      <td style="padding:20px 32px; background-color:#f6f8fa; border-top:1px solid #eaeef2; border-bottom-left-radius:12px; border-bottom-right-radius:12px; text-align:center; font-size:12px; color:#8c959f; line-height:1.5;">
        &copy; FinProp Management Pvt. Ltd. &middot; Pune, Maharashtra, India<br>
        Direct Support Desk: <a href="mailto:{sender_email}" style="color:#b48a3c; text-decoration:none;">{sender_email}</a>
      </td>
    </tr>
  </table>
</body>
</html>"""


ADMIN_CHAT_HELP = (
    "I am the FinProp admin desk assistant. I can:\n"
    "• Guide you around this portal\n"
    "• Show the next new client after you review a form\n"
    "• Show pending reminder status for scheduled visits\n"
    "• Open a short summary of any submitted form\n"
    "• Send a reply email to a client\n\n"
    "Try:\n"
    "next — next new client\n"
    "reminders — pending reminder status\n"
    "summary FP-XXXX or summary SUB-YYYY — form summary\n"
    "send mail to FP-XXXX: your message\n"
    "help portal — how the admin screens work"
)

ADMIN_PORTAL_GUIDE = (
    "Admin portal map:\n"
    "1. Dashboard Overview — latest inquiries.\n"
    "2. Page Control (Finance, Real Estate, Architecture, Interior, Main) — "
    "one tab for leads, one tab for published listings. Only one panel shows at a time.\n"
    "3. Client Directory — unique Client ID, name, email, phone, all forms, Email/Call/WhatsApp.\n"
    "4. Master Inquiries — every form with search by Client ID.\n"
    "Click a Client ID or View to open the form summary. After you open a client, "
    "this chat shows the next waiting client and any pending reminders."
)


def desk_payload(after_id=None):
    queue = db.next_in_queue(after_id)
    reminders = db.list_pending_schedules()
    pending = [r for r in reminders if r.get("has_pending_reminder")]
    current = queue.get("current")
    nxt = queue.get("next")

    def brief(rec):
        if not rec:
            return None
        return {
            "id": rec.get("id"),
            "user_public_id": rec.get("user_public_id"),
            "name": rec.get("name"),
            "email": rec.get("email"),
            "phone": rec.get("phone"),
            "service": rec.get("service"),
            "slot": rec.get("scheduled_label") or rec.get("slot"),
            "status": rec.get("status"),
            "summary": db.summarize_submission(rec),
            "reminder_status": db.reminder_status_for(rec)
        }

    return {
        "remaining": queue.get("remaining") or 0,
        "current": brief(current),
        "next": brief(nxt),
        "pending_reminder_count": len(pending),
        "reminders": [
            {
                "id": r.get("id"),
                "user_public_id": r.get("user_public_id"),
                "name": r.get("name"),
                "service": r.get("service"),
                "slot": r.get("scheduled_label") or r.get("slot"),
                "reminder_status": r.get("reminder_status")
            }
            for r in pending[:12]
        ]
    }


def send_admin_client_mail(client_id="", to_email="", name="", subject="", message="", form_id=""):
    target = None
    if client_id:
        target = db.get_client_profile(client_id.strip().upper())
    if not target and to_email:
        target = db.get_user(to_email) or {
            "email": to_email,
            "name": name or "Client",
            "public_id": "",
            "phone": ""
        }
    if not target and form_id:
        form = db.get_submission(form_id)
        if form:
            target = {
                "email": form.get("email"),
                "name": form.get("name"),
                "public_id": form.get("user_public_id"),
                "phone": form.get("phone")
            }
    recipient = ((target or {}).get("email") or to_email or "").strip()
    if not recipient or "@" not in recipient or recipient.endswith("@finprop.local"):
        return {"success": False, "message": "No valid client email to send to."}
    display_name = (target or {}).get("name") or name or "Client"
    cid = (target or {}).get("public_id") or client_id
    subj = subject or ("Update from FinProp · " + (cid or "Client"))
    body = (message or "").strip() or (
        "Thank you for your FinProp enquiry. Our team will contact you shortly."
    )
    details = {
        "Client ID": cid or "—",
        "Client Name": display_name,
        "Form": form_id or "—"
    }
    html = build_notification_html(display_name, subj, body, details)
    text = f"Dear {display_name},\n\n{body}\n\nClient ID: {cid}\nFinProp Management Pvt. Ltd."
    result = send_real_email(recipient, subj, html, text)
    db.log_email(recipient, subj, "admin-reply", result.get("success"), result.get("error_code", ""))
    result["to"] = recipient
    result["client_id"] = cid
    return result


def handle_admin_chat(message, after_id=None):
    text = (message or "").strip()
    low = text.lower()
    desk = desk_payload(after_id)
    actions = []

    def done(reply, extra_actions=None):
        return {
            "success": True,
            "reply": reply,
            "actions": (extra_actions or []) + actions,
            "desk": desk
        }

    if not text or low in ("help", "hi", "hello", "hey"):
        return done(ADMIN_CHAT_HELP)

    if "portal" in low or "guide" in low or "how do" in low or low in ("help portal", "how"):
        return done(ADMIN_PORTAL_GUIDE)

    if low in ("next", "next client", "next user", "next form") or "next client" in low or "next user" in low:
        target = desk.get("next") if after_id else desk.get("current")
        following = None
        if after_id and target:
            follow = db.next_in_queue(target.get("id"))
            following = follow.get("next")
        elif desk.get("next"):
            following = desk.get("next")
        if not target:
            return done("No new or in-review forms are waiting.")
        actions.append({"type": "open_form", "id": target.get("id")})
        reply = "Opening this client:\n" + target.get("summary", "")
        if following:
            reply += "\n\nNext in queue after this:\n" + (following.get("name") or "Client") + " · " + (following.get("user_public_id") or "") + " · " + (following.get("service") or "")
        else:
            reply += "\n\nNo further new clients after this form."
        return done(reply)

    if "remind" in low or "pending" in low:
        rows = desk.get("reminders") or []
        if not rows:
            return done("No pending timed reminders right now. Reminders run for bookings with a real date and time (24h, 2h, and at the slot).")
        lines = [f"{desk.get('pending_reminder_count') or len(rows)} pending reminder(s):"]
        for r in rows:
            st = (r.get("reminder_status") or {}).get("label") or ""
            lines.append(
                f"• {r.get('name') or 'Client'} ({r.get('user_public_id') or '—'}) — {r.get('slot') or 'slot'} — {st}"
            )
            if r.get("id"):
                actions.append({"type": "open_form", "id": r.get("id")})
        return done("\n".join(lines))

    mail_match = re.search(
        r"(?:send\s+(?:a\s+)?(?:mail|email)|email|reply)\s+(?:to\s+)?(\S+)\s*[:\-]\s*(.+)",
        text,
        re.I | re.S
    )
    if mail_match:
        who = mail_match.group(1).strip().rstrip(".,")
        body = mail_match.group(2).strip()
        found = db.find_client_or_form(who)
        client = found.get("client")
        form = found.get("form")
        result = send_admin_client_mail(
            client_id=(client or {}).get("public_id") or (who.upper() if who.upper().startswith("FP-") else ""),
            to_email=(client or {}).get("email") or (form or {}).get("email") or "",
            name=(client or {}).get("name") or (form or {}).get("name") or "",
            message=body,
            form_id=(form or {}).get("id") or ""
        )
        if result.get("success"):
            return done("Mail sent to " + result.get("to") + " (Client ID " + (result.get("client_id") or who) + ").")
        return done("Could not send mail: " + (result.get("message") or "check SMTP settings."))

    if low.startswith("send mail") or low.startswith("send email") or low == "mail":
        return done("To send mail, type:\nsend mail to FP-XXXX: your message\nor\nsend mail to client@email.com: your message")

    summary_match = re.search(r"(?:summary|summarise|summarize|view|open|show|form)\s+(\S+)", low)
    lookup = None
    if summary_match:
        lookup = summary_match.group(1)
    elif re.search(r"FP-[A-Z0-9]+", text, re.I) or re.search(r"SUB-\d+", text, re.I):
        m = re.search(r"(FP-[A-Z0-9]+|SUB-[\w-]+)", text, re.I)
        lookup = m.group(1) if m else None
    elif "summary" in low or "form" in low:
        if desk.get("current"):
            lookup = desk["current"].get("id")

    if lookup:
        found = db.find_client_or_form(lookup)
        form = found.get("form")
        client = found.get("client")
        if not form and client and client.get("submissions"):
            form = client["submissions"][0]
        if form:
            actions.append({"type": "open_form", "id": form.get("id")})
            extra = ""
            nxt = desk.get("next") if after_id == form.get("id") else None
            follow = db.next_in_queue(form.get("id"))
            follow_next = follow.get("next")
            if follow_next and follow_next.get("id") != form.get("id"):
                extra = (
                    "\n\nNext client in queue: "
                    + (follow_next.get("name") or "Client")
                    + " · "
                    + (follow_next.get("user_public_id") or "")
                    + " · "
                    + (follow_next.get("service") or "")
                )
                actions.append({"type": "queue_next", "id": follow_next.get("id")})
            rstat = db.reminder_status_for(form)
            extra += "\nReminder status: " + rstat.get("label", "")
            return done(db.summarize_submission(form) + extra)
        if client:
            actions.append({"type": "open_client", "id": client.get("public_id")})
            return done(
                "Client " + (client.get("public_id") or "") + "\n"
                + (client.get("name") or "") + "\n"
                + (client.get("email") or "") + " · " + (client.get("phone") or "") + "\n"
                + str(client.get("form_count") or 0) + " submitted form(s)."
            )
        return done("I could not find that client or form. Try a Client ID (FP-XXXX) or form ID (SUB-...).")

    return done(
        "I can help with mail, the next client, reminder status, form summaries, and portal guidance. Type help."
    )


def reminder_copy(kind, rec):
    slot_label = rec.get("scheduled_label") or rec.get("slot") or "your booked slot"
    client_id = rec.get("user_public_id") or "Pending"
    service = rec.get("service") or "site visit"
    if kind == "24h":
        return (
            f"Reminder: your FinProp visit is tomorrow — {slot_label}",
            f"This is a reminder that your {service} is scheduled for {slot_label}. "
            f"Please keep this time free. We will email you again 2 hours before the visit, and once more at the scheduled time. "
            f"Quote Client ID {client_id} if you call us."
        )
    if kind == "2h":
        return (
            f"Your FinProp visit is in 2 hours — {slot_label}",
            f"Your {service} starts in about 2 hours ({slot_label}). Please plan to arrive on time. "
            f"We will email you again at the scheduled time. Client ID: {client_id}."
        )
    return (
        f"Your FinProp visit is now — {slot_label}",
        f"Your scheduled {service} is starting now ({slot_label}). Please join or arrive as planned. Client ID: {client_id}."
    )


def dispatch_schedule_reminders():
    due = db.collect_due_reminders()
    if not due:
        return
    for rec in due:
        kind = rec.get("reminder_kind")
        subject, message = reminder_copy(kind, rec)
        details = {
            "Client ID": rec.get("user_public_id") or "",
            "Client Name": rec.get("name") or "",
            "Client Email": rec.get("email") or "",
            "Client Phone": rec.get("phone") or "",
            "Service": rec.get("service") or "",
            "Visit Date & Time": rec.get("scheduled_label") or rec.get("slot") or "",
            "Form Reference": rec.get("id") or ""
        }
        html = build_notification_html(rec.get("name") or "Client", subject, message, details)
        text = f"Dear {rec.get('name') or 'Client'},\n\n{message}\n\nFinProp Management Pvt. Ltd."
        recipient = (rec.get("email") or "").strip()
        client_ok = False
        if recipient and "@" in recipient and not recipient.lower().endswith("@finprop.local"):
            result = send_real_email(recipient, subject, html, text)
            db.log_email(recipient, subject, "reminder-" + kind, result.get("success"), result.get("error_code", ""))
            client_ok = bool(result.get("success"))
            if client_ok:
                print(f"[Reminders] {kind} email delivered to {recipient} for {slot_label(rec)}", flush=True)
            else:
                print(f"[Reminders] {kind} email FAILED for {recipient}: {result.get('message')}", flush=True)
        else:
            print(f"[Reminders] No valid client email for {rec.get('id')}; will still notify admin.", flush=True)

        admin_subject = "[Admin reminder] " + subject
        admin_html = build_notification_html(
            "Administrator",
            admin_subject,
            f"Automatic visit reminder for Client ID {rec.get('user_public_id') or 'N/A'}. "
            f"Contact {rec.get('name') or 'the client'} at {rec.get('phone') or rec.get('email') or 'no contact'}.",
            details
        )
        admin_result = send_real_email(ADMIN_FIXED_EMAIL, admin_subject, admin_html, message)
        db.log_email(ADMIN_FIXED_EMAIL, admin_subject, "reminder-admin-" + kind, admin_result.get("success"), admin_result.get("error_code", ""))

        # Only mark sent if the client's reminder went out (or there is no client inbox to retry).
        if client_ok or not recipient or recipient.lower().endswith("@finprop.local"):
            db.mark_reminder_sent(rec.get("id"), kind)
            print(f"[Reminders] Marked {kind} sent for {rec.get('id')} / {rec.get('user_public_id')}", flush=True)
        else:
            print(f"[Reminders] Will retry {kind} for {rec.get('id')} on the next cycle.", flush=True)


def slot_label(rec):
    return rec.get("scheduled_label") or rec.get("slot") or rec.get("id")


def reminder_loop():
    time.sleep(8)
    while True:
        try:
            dispatch_schedule_reminders()
        except Exception as e:
            print(f"[Reminders] Error: {e}", flush=True)
        time.sleep(60)


def run_server(port=PORT):
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    db.init_db()
    stats = db.db_stats()
    sender, app_pwd = get_smtp_config()

    print("=" * 65)
    print("  FinProp Management Pvt. Ltd. - Django Backend")
    print("=" * 65)
    print(f"  * Web URL: http://{HOST}:{port}/")
    print(f"  * SQLite: {stats['users']} users, {stats['submissions']} enquiries, {stats['listings']} content items")
    if app_pwd:
        print(f"  * Transactional email configured: {sender}")
    else:
        print("  * Add GMAIL_APP_PASSWORD to .env to enable transactional email.")
    print("=" * 65)

    reminder_thread = threading.Thread(target=reminder_loop, name="finprop-reminders", daemon=True)
    reminder_thread.start()
    print("  * Schedule reminders: ACTIVE (24h, 2h, and at booked time)", flush=True)
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from django.core.management import execute_from_command_line

    execute_from_command_line([
        "manage.py", "runserver", f"{HOST}:{port}", "--noreload"
    ])

if __name__ == "__main__":
    port_arg = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else PORT
    run_server(port_arg)
