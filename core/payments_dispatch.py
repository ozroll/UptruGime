"""ZAR payments and booking dispatch hooks for UpTru 2.0.

Sandbox-first builders for PayFast and Yoco plus local booking records.
Builders are pure (no network); only YocoHook.create_checkout performs
a request, so it stays easy to mock.
"""

import hashlib
import os
import re
import urllib.parse
import uuid
from datetime import datetime, timezone

import requests

try:
    from core.meta_client import MetaClient
except ImportError:
    try:
        from .meta_client import MetaClient
    except ImportError:
        from meta_client import MetaClient

try:
    from core.whatsapp_bot import render_template, whatsapp_link
except ImportError:
    try:
        from .whatsapp_bot import render_template, whatsapp_link
    except ImportError:
        from whatsapp_bot import render_template, whatsapp_link

PAYFAST_SANDBOX_URL = "https://sandbox.payfast.co.za/eng/process"
PAYFAST_LIVE_URL = "https://www.payfast.co.za/eng/process"
YOCO_CHECKOUT_URL = "https://payments.yoco.com/api/checkouts"


def _require_positive_zar(amount_zar):
    try:
        amount = float(amount_zar)
    except (TypeError, ValueError):
        raise ValueError("amount_zar must be a number")
    if amount <= 0:
        raise ValueError("amount_zar must be positive")
    return round(amount, 2)


def _utcnow():
    return datetime.now(timezone.utc).isoformat()


class PayfastHook:
    """PayFast payment-URL builder (sandbox by default)."""

    def __init__(self, merchant_id=None, merchant_key=None, passphrase="", sandbox=True):
        self.merchant_id = merchant_id or os.getenv("PAYFAST_MERCHANT_ID", "")
        self.merchant_key = merchant_key or os.getenv("PAYFAST_MERCHANT_KEY", "")
        self.passphrase = passphrase or os.getenv("PAYFAST_PASSPHRASE", "")
        self.sandbox = sandbox

    @property
    def base_url(self):
        return PAYFAST_SANDBOX_URL if self.sandbox else PAYFAST_LIVE_URL

    @property
    def is_configured(self):
        return bool(self.merchant_id and self.merchant_key)

    def sign(self, params):
        """MD5 signature over the urlencoded param string plus passphrase."""
        parts = []
        for key in ("merchant_id", "merchant_key", "return_url", "cancel_url",
                    "notify_url", "amount", "item_name"):
            value = params.get(key, "")
            if value == "":
                continue
            parts.append("%s=%s" % (key, urllib.parse.quote_plus(str(value))))
        if self.passphrase:
            parts.append("passphrase=%s" % urllib.parse.quote_plus(self.passphrase))
        return hashlib.md5("&".join(parts).encode("utf-8")).hexdigest()

    def build_payment_url(self, amount_zar, item_name, return_url,
                          cancel_url="", notify_url=""):
        """Build a complete PayFast payment URL (pure, no network)."""
        amount = _require_positive_zar(amount_zar)
        params = {
            "merchant_id": self.merchant_id,
            "merchant_key": self.merchant_key,
            "return_url": return_url,
            "cancel_url": cancel_url,
            "notify_url": notify_url,
            "amount": "%.2f" % amount,
            "item_name": item_name,
        }
        params["signature"] = self.sign(params)
        query = "&".join("%s=%s" % (k, urllib.parse.quote_plus(str(v)))
                         for k, v in params.items() if v != "")
        return self.base_url + "?" + query


class YocoHook:
    """Yoco online-checkout helper (amounts in ZAR cents)."""

    def __init__(self, secret_key=None):
        self.secret_key = secret_key or os.getenv("YOCO_SECRET_KEY", "")

    def build_checkout_payload(self, amount_zar, cancel_url,
                               success_url="", metadata=None):
        """Build a Yoco checkout payload (pure, no network)."""
        amount = _require_positive_zar(amount_zar)
        payload = {
            "amount": int(round(amount * 100)),
            "currency": "ZAR",
            "cancelUrl": cancel_url,
        }
        if success_url:
            payload["successUrl"] = success_url
        if metadata:
            payload["metadata"] = metadata
        return payload

    def create_checkout(self, amount_zar, cancel_url, success_url="",
                        metadata=None, timeout=30):
        """Create a Yoco checkout via the API. Returns the decoded payload."""
        if not self.secret_key:
            raise RuntimeError("YOCO_SECRET_KEY is not configured.")
        payload = self.build_checkout_payload(amount_zar, cancel_url,
                                              success_url, metadata)
        response = requests.post(
            YOCO_CHECKOUT_URL, json=payload,
            headers={"Authorization": "Bearer %s" % self.secret_key},
            timeout=timeout,
        )
        response.raise_for_status()
        return response.json()


class BookingDispatcher:
    """Local booking records with payment links and WhatsApp dispatch."""

    def __init__(self, client=None, payfast=None, yoco=None):
        self.client = client if client is not None else MetaClient()
        self.payfast = payfast or PayfastHook()
        self.yoco = yoco or YocoHook()
        self.bookings = {}

    def create_booking(self, lead, service, amount_zar, gateway="payfast",
                       return_url="", cancel_url=""):
        """Create a pending booking with a payment link or Yoco payload."""
        amount = _require_positive_zar(amount_zar)
        gateway = (gateway or "payfast").lower()
        booking = {
            "id": uuid.uuid4().hex[:8],
            "business": lead.get("name", "Local Business"),
            "phone": lead.get("phone", ""),
            "service": service,
            "amount_zar": amount,
            "currency": "ZAR",
            "gateway": gateway,
            "status": "pending_payment",
            "created_at": _utcnow(),
            "payment_url": None,
            "yoco_payload": None,
            "review_requested": False,
        }
        if gateway == "payfast":
            booking["payment_url"] = self.payfast.build_payment_url(
                amount, service, return_url, cancel_url)
        elif gateway == "yoco":
            booking["yoco_payload"] = self.yoco.build_checkout_payload(
                amount, cancel_url)
        else:
            raise ValueError("Unknown gateway: %s (use payfast or yoco)" % gateway)
        self.bookings[booking["id"]] = booking
        return booking

    def confirm_booking(self, booking_id, reference=None):
        """Mark a booking confirmed and attach WhatsApp dispatch details."""
        booking = self._get(booking_id)
        booking["status"] = "confirmed"
        booking["reference"] = reference or ("UPT-%s" % booking["id"].upper())
        message = render_template(
            "booking_confirmed", business=booking["business"],
            service=booking["service"], reference=booking["reference"])
        booking["confirmation_message"] = message
        booking["whatsapp_url"] = whatsapp_link(booking["phone"], message)
        return booking

    def mark_dispatched(self, booking_id, note=""):
        """Mark a confirmed booking as dispatched to the fulfiller."""
        booking = self._get(booking_id)
        booking["status"] = "dispatched"
        if note:
            booking["dispatch_note"] = note
        booking["dispatched_at"] = _utcnow()
        return booking

    def payment_reminder(self, booking):
        """Draft a payment reminder via the model when online, else template."""
        if self.client.is_configured:
            try:
                return self.client.generate_text(
                    "Draft a short polite WhatsApp payment reminder from "
                    "%s for R %.2f (%s). Payment link: %s."
                    % (booking.get("business"), booking.get("amount_zar", 0),
                       booking.get("service"), booking.get("payment_url") or "on file"))
            except Exception:
                pass
        return render_template(
            "payment_reminder", business=booking.get("business", ""),
            service=booking.get("service", ""),
            amount="%.2f" % booking.get("amount_zar", 0),
            payment_url=booking.get("payment_url") or "")

    def _get(self, booking_id):
        try:
            return self.bookings[booking_id]
        except KeyError:
            raise KeyError("Unknown booking: %s" % booking_id)
