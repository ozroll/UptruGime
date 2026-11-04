"""Per-lead outreach scripts for UpTru 2.0.

Picks the working channel for a verified lead and drafts exactly what to
say: WhatsApp message for mobiles, call script for landlines, email for
email-only leads — in English and isiZulu, plus talking points. Pure
functions, fully offline.
"""

from core.lead_verifier import (
    is_mobile_e164,
    normalize_email,
    normalize_phone,
)


def pick_channel(lead):
    """Return whatsapp | call | email | none for a lead dict."""
    digits, phone_valid = normalize_phone(lead.get("phone", ""))
    _, email_valid = normalize_email(lead.get("email", ""))
    if phone_valid and is_mobile_e164(digits):
        return "whatsapp"
    if phone_valid:
        return "call"
    if email_valid:
        return "email"
    return "none"


TALKING_POINTS = [
    "Lead with the FREE audit and website preview — never the price.",
    "Name their exact problem (no website, dead site, old address).",
    "Offer the preview link in the first 30 seconds.",
    "Close with the 24-hour setup promise after payment.",
    "If they hesitate: ask for the owner's WhatsApp number and send the preview.",
]


def build_contact_script(lead):
    """Return {channel, target, script_en, script_zu, talking_points}."""
    name = (lead.get("name") or "Local Business").strip()
    location = (lead.get("location") or "your area").strip()
    digits, _ = normalize_phone(lead.get("phone", ""))
    email = (lead.get("email") or "").strip()
    channel = pick_channel(lead)
    target = ("wa.me/%s" % digits if channel == "whatsapp"
              else ("tel:+%s" % digits if channel == "call"
                    else email))

    if channel == "whatsapp":
        script_en = (
            "Hi %s! I'm from Uptrugime in Daveyton — we help township "
            "businesses get found online. I checked %s and customers "
            "searching Google Maps can't reach you properly. Good news: "
            "I prepared a FREE growth audit plus a website preview for "
            "you. Reply YES and I'll send it here, and we can have you "
            "live within 24 hours." % (name, name))
        script_zu = (
            "Sawubona %s! Ngingowe-Uptrugime eDaveyton — sisiza "
            "amabhizinisi ase-lokishini ukuthi atholakale ku-internet. "
            "Ngibone ukuthi amakhasimende awakwazi ukunithola kahle ku-Google "
            "Maps. Izindaba ezinhle: nginilungisele i-audit YAMAHHALA "
            "ne-website preview. Phendula YES ngikuthumele khona lapha, "
            "futhi ningaba bukhoma kungakapheli amahora angama-24."
            % name)
    elif channel == "call":
        script_en = (
            "Hello — may I speak to the owner, please? ... Hi, I'm calling "
            "from Uptrugime in Daveyton. We map local businesses in %s, and "
            "I looked at %s: right now customers who search for you online "
            "can't find you or contact you. I've already prepared a free "
            "growth audit and a website preview — can I send it to your "
            "WhatsApp or email? It takes two minutes, and if you like it "
            "we can have everything live within 24 hours." % (location, name))
        script_zu = (
            "Sawubona — ngicela ukukhuluma nomnikazi? ... Ngingowe-Uptrugime "
            "eDaveyton. Sibheka amabhizinisi endawo, futhi ngibone ukuthi "
            "%s ayitholakali kahle ku-internet. Sengikulungisele i-audit "
            "yamahhala ne-website preview — ngikuthumele ku-WhatsApp noma "
            "ku-email? Kuthatha imizuzu emibili." % name)
    elif channel == "email":
        script_en = (
            "Subject: Free growth audit for %s\n\nHi there — I'm from "
            "Uptrugime in Daveyton. We help township businesses get found "
            "online, and I prepared a FREE audit for %s plus a website "
            "preview. Reply to this email and I'll send both over; setup "
            "takes 24 hours once you approve." % (name, name))
        script_zu = (
            "Isihloko: I-audit yamahhala ye-%s\n\nSawubona — ngingowe-"
            "Uptrugime eDaveyton. Ngikulungisele i-audit YAMAHHALA "
            "ne-website preview. Phendula le-email ngikuthumele kokubili."
            % name)
    else:
        script_en = ("No working contact line for %s — verify a phone "
                     "number or email before outreach." % name)
        script_zu = ("Ayikho indlela yokuxhumana ye-%s — qinisekisa "
                     "inombolo yocingo noma i-email kuqala." % name)

    return {
        "channel": channel,
        "target": target,
        "script_en": script_en,
        "script_zu": script_zu,
        "talking_points": list(TALKING_POINTS),
    }

