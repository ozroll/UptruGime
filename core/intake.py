"""Client intake + quotation for UpTru 2.0.

When a business owner says YES, they fill the intake form (console GROW
panel or POST /api/intake). The request is validated, stored locally in
data/intake_requests.json (gitignored — client data never leaves this
machine), and mapped to a tier + quote. Pure logic; the file path is
injectable so tests never touch the real store.
"""

import json
import os
import time

from core.lead_verifier import normalize_email, normalize_phone

INTAKE_PATH = "data/intake_requests.json"

KNOWN_SERVICES = ("website", "ads", "whatsapp", "booking", "seo",
                  "logo", "maps-fix")

# (tier key, label, price ZAR, minimum budget that implies it)
TIERS = (
    ("tier_1_website_only", "Website Only", 1500),
    ("tier_2_website_and_ads", "Website + Meta Ads", 3500),
    ("tier_3_full_enterprise_loop", "Full Loop", 6500),
)

# Services that force a tier floor regardless of budget.
SERVICE_FLOOR = {"ads": 1, "whatsapp": 2, "booking": 2, "seo": 1}


def recommend_tier(budget_zar, services):
    """Return (tier_key, label, price_zar) for a budget + service list."""
    try:
        budget = float(budget_zar or 0)
    except (TypeError, ValueError):
        budget = 0.0
    level = 0
    if budget >= 6500:
        level = 2
    elif budget >= 3500:
        level = 1
    for service in services or []:
        floor = SERVICE_FLOOR.get(str(service).strip().lower())
        if floor is not None and floor > level:
            level = floor
    key, label, price = TIERS[level]
    return key, label, price


def validate_intake_request(body):
    """Validate an intake form. Returns (record, errors)."""
    errors = []
    body = body if isinstance(body, dict) else {}
    business = str(body.get("business_name", "")).strip()
    contact = str(body.get("contact_name", "")).strip()
    phone = str(body.get("phone", "")).strip()
    email = str(body.get("email", "")).strip()
    services = body.get("services", ["website"])
    if isinstance(services, str):
        services = [services]
    services = [str(s).strip().lower() for s in services if str(s).strip()]
    notes = str(body.get("notes", "")).strip()[:2000]
    website_type = str(body.get("website_type", "business")).strip()[:60]

    if not business:
        errors.append("business_name is required")
    if not contact:
        errors.append("contact_name is required")
    _, phone_valid = normalize_phone(phone)
    _, email_valid = normalize_email(email)
    if phone and not phone_valid:
        errors.append("phone is not a valid number")
    if email and not email_valid:
        errors.append("email is not a valid address")
    if not phone_valid and not email_valid:
        errors.append("a valid phone or email is required")
    unknown = [s for s in services if s not in KNOWN_SERVICES]
    if unknown:
        errors.append("unknown services: %s" % ", ".join(sorted(unknown)))
    try:
        budget = float(body.get("budget_zar", 0) or 0)
    except (TypeError, ValueError):
        errors.append("budget_zar must be a number")
        budget = 0.0
    if budget < 0:
        errors.append("budget_zar cannot be negative")
    if errors:
        return {}, errors

    tier_key, tier_label, price = recommend_tier(budget, services)
    record = {
        "business_name": business,
        "contact_name": contact,
        "phone": phone,
        "email": email,
        "services": services or ["website"],
        "website_type": website_type or "business",
        "budget_zar": budget,
        "notes": notes,
        "tier": tier_key,
        "quote_zar": price,
        "status": "quoted",
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    return record, []


def save_intake(record, path=INTAKE_PATH):
    """Append a record to the local intake store (atomic write)."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    try:
        with open(path, "r", encoding="utf-8") as f:
            stored = json.load(f)
        if not isinstance(stored, list):
            stored = []
    except (OSError, ValueError):
        stored = []
    stored.append(record)
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(stored, f, indent=2)
    os.replace(tmp_path, path)
    return record


def build_quote(record):
    """Return the client-facing quotation for a stored intake record."""
    tier_labels = {key: label for key, label, _ in TIERS}
    return {
        "reference": "INT-%s" % record.get("created_at", "").replace(
            "-", "").replace(":", "").replace("T", "-"),
        "business_name": record.get("business_name", ""),
        "tier": record.get("tier", TIERS[0][0]),
        "tier_label": tier_labels.get(record.get("tier"), TIERS[0][1]),
        "quote_zar": record.get("quote_zar", TIERS[0][2]),
        "services": record.get("services", ["website"]),
        "status": record.get("status", "quoted"),
        "eta": "Website live within 24 hours of payment confirmation.",
        "includes": [
            "Mobile-friendly website + Google Maps fix",
            "WhatsApp quote button with your working number",
            "SEO basics so customers find you by name",
            "Meta (Facebook/Instagram) ad setup on Tier 2 and above",
            "WhatsApp auto-replies + booking flow on Tier 3",
        ],
        "next_steps": [
            "Confirm this quote (reply YES with your business name).",
            "Pay via the booking link — sandbox demo, no live money.",
            "We deploy within 24 hours and hand over everything.",
        ],
    }
