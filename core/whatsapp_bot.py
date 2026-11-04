"""WhatsApp service bot for UpTru 2.0.

Automated customer-service replies from message templates plus review
collection triggers for local social proof. Falls back to templates
whenever the shared Meta client is offline.
"""

import re
import urllib.parse
from collections import defaultdict

try:
    from core.meta_client import MetaClient
except ImportError:
    try:
        from .meta_client import MetaClient
    except ImportError:
        from meta_client import MetaClient

try:
    from core.lead_verifier import is_mobile_e164
except ImportError:
    try:
        from .lead_verifier import is_mobile_e164
    except ImportError:
        from lead_verifier import is_mobile_e164

TEMPLATES = {
    "greeting": (
        "Sawubona! 👋 Thanks for messaging {business}. "
        "Reply PRICES, HOURS, or BOOK and we'll help right away."
    ),
    "pricing": (
        "Here are our current prices at {business}:\n{price_list}\n"
        "Reply BOOK to reserve your slot. 🛎️"
    ),
    "hours": "We're open {hours} at {location}. 📍 Need anything else?",
    "booking": (
        "To book with {business}, reply with your name, service, and "
        "preferred day/time — we'll confirm within the hour. ✅"
    ),
    "booking_confirmed": (
        "Confirmed! ✅ {business} has booked {service} for you. "
        "Reference: {reference}. Need changes? Just reply here."
    ),
    "payment_reminder": (
        "Friendly reminder from {business}: R {amount} for {service} is "
        "still outstanding. Pay here: {payment_url} 🙏"
    ),
    "review_request": (
        "Enjoyed {business}? ⭐ Please tap to leave us a quick review — "
        "it helps our local business grow: {review_url}"
    ),
    "follow_up": (
        "Hi from {business}! 👋 Just checking in — how was your recent "
        "visit? Reply REVIEW to share feedback."
    ),
    "fallback": (
        "Thanks for your message! 🙏 A team member at {business} will "
        "reply shortly. For instant help reply PRICES, HOURS, or BOOK."
    ),
}

KEYWORDS = (
    ("pricing", re.compile(r"(price|cost|how much|quote|rate)")),
    ("hours", re.compile(r"\b(hour|open|close|when|where|location|address)\b")),
    ("booking", re.compile(r"\b(book|booking|appointment|reserve|slot)\b")),
    ("review_request", re.compile(r"\b(review|rating|stars?|feedback)\b")),
    ("greeting", re.compile(r"\b(hi|hello|hey|sawubona|morning|afternoon|evening)\b")),
)

REVIEWABLE_STATUSES = ("confirmed", "dispatched", "delivered", "completed")


def render_template(name, **fields):
    """Render a template. Unknown names fall back; missing fields stay blank."""
    template = TEMPLATES.get(name, TEMPLATES["fallback"])
    return template.format_map(defaultdict(str, fields))


def whatsapp_link(phone, message):
    """Build a wa.me click-to-chat link. None without a mobile number."""
    digits = re.sub(r"\D", "", phone or "")
    if not digits:
        return None
    if not digits.startswith("27"):
        digits = "27" + digits.lstrip("0")
    if not is_mobile_e164(digits):
        return None  # landlines cannot receive WhatsApp chats
    return "https://wa.me/%s?text=%s" % (digits, urllib.parse.quote(message))


class WhatsAppBot:
    def __init__(self, client=None):
        self.client = client if client is not None else MetaClient()

    def auto_reply(self, incoming_text, business_name="Local Business", **fields):
        """Route an incoming message to a template, or draft one via AI."""
        text = (incoming_text or "").lower()
        for name, pattern in KEYWORDS:
            if pattern.search(text):
                return render_template(name, business=business_name, **fields)
        if self.client.is_configured:
            try:
                return self.client.generate_text(
                    "Draft a short friendly WhatsApp reply from %s to this "
                    "customer message: %s" % (business_name, incoming_text)
                )
            except Exception:
                pass
        return render_template("fallback", business=business_name)

    def review_request(self, lead, review_url=""):
        """Build a review-collection message plus click-to-chat link."""
        business = lead.get("name", "Local Business")
        message = render_template("review_request", business=business,
                                  review_url=review_url)
        return {
            "business_name": business,
            "target_phone": re.sub(r"\D", "", lead.get("phone", "")),
            "message": message,
            "whatsapp_url": whatsapp_link(lead.get("phone", ""), message),
        }

    def should_request_review(self, booking):
        """True once a booking is fulfilled and no review was requested yet."""
        return (booking.get("status") in REVIEWABLE_STATUSES
                and not booking.get("review_requested", False))


if __name__ == "__main__":
    bot = WhatsAppBot()
    print(bot.auto_reply("Sawubona!", business_name="Demo Shop"))
    print(bot.auto_reply("How much for a wash?", business_name="Demo Shop"))
