"""Lead verification and radar matching for UpTru 2.0.

Every check here is real and offline-safe: phone format validation is local,
website liveness is a best-effort HTTP probe with a short timeout that degrades
to "unknown" without network, and radar matching filters the local lead store
(data/raw_leads.json) by location text, category, and website status.

Quality gate: chains/franchises and public institutions are flagged as
unpitchable, and only reachable leads (valid phone, usable site, or valid
email) are ever shown. Fewer, verified leads over falsified volume.
"""

import re

try:
    import requests
except ImportError:  # offline-minimal environments
    requests = None

WEBSITE_TIMEOUT = 4

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# National chains and franchises are never pitchable SMB leads: their
# marketing is controlled centrally, so selling them a website is a
# wasted (and embarrassing) pitch. Matched as whole words against the
# normalized "name + category" blob. Deliberately excludes ambiguous
# words that collide with real township SMB names (Jet, Game, Legit,
# Midas, Total, Boxer Gym-style compounds stay reachable).
CHAIN_NAMES = (
    "pick n pay", "picknpay", "pnp", "p n p", "shoprite", "checkers",
    "usave", "woolworths", "woolies", "spar", "kwikspar", "topspar",
    "superspar", "food lover", "foodlover", "boxer", "makro",
    "game store", "game stores", "builders warehouse", "builders express",
    "builders superstore", "build it", "cashbuild", "timbercity",
    "chamberlain", "mica", "pep", "pep stores", "ackermans",
    "jet stores", "jet mart", "mr price", "mrprice", "sheet street",
    "power fashion", "tekkie town", "dunns", "truworths", "foschini",
    "markham", "sportscene", "totalsports", "cape union mart",
    "old khaki", "miladys", "edgars", "clicks", "dis chem", "dischem",
    "exact", "cotton on", "h m", "zara", "levi", "studio 88",
    "relay jeans", "factorie", "supre", "ok foods", "ok furniture",
    "ok minimark", "saverite", "cambridge food", "7 eleven",
    "seven eleven", "circle k", "freshstop", "sasol delight",
    "bp express", "engen quickshop", "ultra city", "tops at spar",
    "liquor city", "crazy plastics", "outdoor warehouse", "takealot",
    "cash crusaders", "cash converters", "roots butchery", "obc",
    "kfc", "mcdonald", "burger king", "hungry lion", "nando",
    "pizza hut", "domino", "debonairs", "fishaways", "ocean basket",
    "wimpy", "rocomamas", "steers", "spur", "panarottis", "mugg",
    "bootlegger", "starbucks", "chicken licken", "john dory",
    "subway", "taco bell", "popeyes", "dunkin", "krispy kreme",
    "legends barber", "legends barbershop", "engen", "shell", "bp",
    "totalenergies",
    "sasol", "caltex", "supa quick", "supaquick", "auto zone",
    "autozone", "goldwagen", "toyota", "volkswagen", "ford", "nissan",
    "hyundai", "kia", "renault", "suzuki", "isuzu", "bmw", "mercedes",
    "audi", "volvo", "land rover", "jeep", "opel", "peugeot",
    "citroen", "fiat", "alfa romeo", "porsche", "lexus", "motus",
    "smg", "cmh", "goodyear", "dunlop", "bridgestone", "firestone",
    "michelin", "continental tyre", "continental tire", "bosch",
    "fnb", "first national bank", "standard bank", "absa", "nedbank",
    "capitec", "tymebank", "african bank", "bidvest", "barloworld",
    "vodacom", "mtn", "telkom", "cell c", "sanlam", "old mutual",
    "hollard", "outsurance", "king price", "dialdirect",
    "budget insurance", "discovery bank", "discovery health",
    "momentum metropolitan", "momentum insure", "liberty life",
    "liberty group", "intercape", "greyhound", "translux", "dhl",
    "fedex", "aramex", "courier guy", "postnet", "toys r us",
    "baby city", "leroy merlin", "incredible connection", "hifi corp",
    "hi fi corp", "bradlows", "russells", "computicket", "ticketpro",
    "ster kinekor", "nu metro", "specsavers", "spec savers", "torga",
    "execuspecs", "sorbet", "planet fitness", "virgin active",
    "zone fitness", "body20", "adidas", "nike", "puma", "reebok",
    "new balance", "under armour", "asics", "converse", "avis",
    "budget rent", "budget car", "europcar", "tempest car",
    "woodford car", "first car rental", "sixt", "hirsch",
)

# Public institutions are not businesses: no pitch, ever. Private
# clinics, dentists, and driving schools are deliberately NOT listed —
# they are real pitchable SMBs.
INSTITUTION_NAMES = (
    "university", "technikon", "tvet", "tvet college", "fet college",
    "campus", "varsity", "primary school", "high school",
    "secondary school", "public school", "municipality", "municipal",
    "government", "govt", "sars", "home affairs", "department of",
    "police", "saps", "magistrate", "magistrates court", "high court",
    "post office", "library", "museum", "art gallery", "church",
    "mosque", "temple", "cathedral", "chapel", "parish", "diocese",
    "kingdom hall", "church of", "hospital", "embassy", "consulate",
    "stadium", "civic centre", "civic center", "community hall",
    "town hall", "fire station", "service station", "railway station",
    "train station", "taxi rank", "bus rank", "bus station",
    "cemetery", "graveyard", "prison", "correctional",
    "nature reserve", "national park", "border post",
)


def _normalize_name(text):
    cleaned = re.sub(r"[^a-z0-9]+", " ",
                     (text or "").lower().replace("&", "and"))
    return re.sub(r"\s+", " ", cleaned).strip()


def _matches_any(text, patterns):
    haystack = " %s " % _normalize_name(text)
    return any(" %s " % p in haystack for p in patterns)


def is_chain_lead(lead):
    """True when the lead is a chain/franchise outlet, not an SMB."""
    blob = "%s %s" % (lead.get("name", ""), lead.get("category", ""))
    return _matches_any(blob, CHAIN_NAMES)


def is_institution_lead(lead):
    """True when the lead is a public institution, not a business."""
    blob = "%s %s" % (lead.get("name", ""), lead.get("category", ""))
    return _matches_any(blob, INSTITUTION_NAMES)


def normalize_email(email):
    """Return (address, is_valid) for a contact email address."""
    addr = (email or "").strip()
    if EMAIL_RE.match(addr):
        return addr, True
    return "", False


# SA mobile ranges (2 digits after 27): WhatsApp-capable numbers. Every
# other valid range is geographic (011, 021, ...), toll-free/premium
# (080, 086, 089, 09x), or VoIP (087) — callable, but no WhatsApp chat.
SA_MOBILE_PREFIXES = frozenset({
    "60", "61", "62", "63", "64", "65", "66", "67", "68", "69",
    "71", "72", "73", "74", "76", "78", "79",
    "81", "82", "83", "84",
})


def is_mobile_e164(digits):
    """True when normalized 27-digits are a mobile (WhatsApp) range."""
    d = re.sub(r"\D", "", digits or "")
    return (d.startswith("27") and len(d) in (11, 12)
            and d[2:4] in SA_MOBILE_PREFIXES)


def normalize_phone(phone):
    """Return (digits_e164, is_valid). SA numbers become 27XXXXXXXXX."""
    digits = re.sub(r"\D", "", phone or "")
    if not digits:
        return "", False
    if not digits.startswith("27"):
        digits = "27" + digits.lstrip("0")
    return digits, len(digits) in (11, 12)


def check_website(url, timeout=WEBSITE_TIMEOUT):
    """Probe a website URL. Returns alive|dead|none|unknown. Never raises."""
    if not url or not str(url).strip():
        return "none"
    if requests is None:
        return "unknown"
    target = str(url).strip()
    if not target.startswith(("http://", "https://")):
        target = "https://" + target
    try:
        response = requests.head(target, timeout=timeout, allow_redirects=True)
        if response.status_code >= 500:
            return "dead"
        if response.status_code == 405:
            response = requests.get(target, timeout=timeout)
            return "alive" if response.status_code < 500 else "dead"
        return "alive" if response.status_code < 400 else "dead"
    except Exception:
        return "unknown"


def match_lead(lead, location="", category="All", website_filter="all"):
    """True when a lead matches radar filters (case-insensitive substrings)."""
    loc = (location or "").strip().lower()
    if loc and loc not in str(lead.get("location", "")).lower():
        return False
    if category and category != "All":
        if category.lower() not in str(lead.get("category", "")).lower():
            return False
    has_site = bool(lead.get("has_website") and lead.get("website_url"))
    if website_filter == "no_website" and has_site:
        return False
    if website_filter == "has_website" and not has_site:
        return False
    return True


def verify_lead(lead, check_site=False):
    """Attach verification fields to a lead dict. Returns a new dict.

    A lead is reachable when it offers at least one line of communication:
    a valid phone number (call/WhatsApp), a usable website URL, or a valid
    email address. Probing (check_site) can only downgrade a listed site to
    dead, never upgrade a missing one. Chains and institutions are flagged
    so callers can hide them: fewer, verified leads over falsified volume.
    """
    phone_e164, phone_valid = normalize_phone(lead.get("phone", ""))
    email_valid = normalize_email(lead.get("email", ""))[1]
    has_site = bool(lead.get("has_website") and lead.get("website_url"))
    if check_site and has_site:
        website_status = check_website(lead.get("website_url"))
    else:
        website_status = "none" if not has_site else "unprobed"
    site_usable = has_site and website_status != "dead"
    reachable = bool(phone_valid or site_usable or email_valid)

    if not has_site or website_status == "dead":
        track, priority, score = "A", "high", 90
        reason = "No working website — greenfield pitch."
    elif not phone_valid:
        track, priority, score = "B", "medium", 55
        reason = "Online but unreachable by phone — verify contact first."
    else:
        track, priority, score = "B", "medium", 70
        reason = "Online presence found — optimization pitch."

    verified = dict(lead)
    verified.update({
        "track": track,
        "priority": priority,
        "priority_score": score,
        "priority_reason": reason,
        "phone_valid": phone_valid,
        "phone_e164": phone_e164,
        "is_mobile": bool(phone_valid and is_mobile_e164(phone_e164)),
        "email_valid": email_valid,
        "website_status": website_status,
        "possibly_moved": bool(has_site and website_status == "dead"),
        "reachable": reachable,
        "is_chain": is_chain_lead(lead),
        "is_institution": is_institution_lead(lead),
    })
    return verified


def project_reach(monthly_budget_zar):
    """Deterministic budget-based reach model. Labeled estimate, not Meta data.

    Assumes township-geo CPM of roughly R35–R55 and a 1.2–2.0% chat rate.
    """
    try:
        budget = max(0, float(monthly_budget_zar or 0))
    except (TypeError, ValueError):
        budget = 0.0
    reach_low = int(budget * 1000 / 55)
    reach_high = int(budget * 1000 / 35)
    chats_low = int(reach_low * 0.012)
    chats_high = int(reach_high * 0.020)
    return {
        "model": "estimate",
        "note": "Projection from budget using R35–R55 CPM; not live Meta data.",
        "monthly_budget_zar": budget,
        "reach_low": reach_low,
        "reach_high": reach_high,
        "whatsapp_chats_low": chats_low,
        "whatsapp_chats_high": chats_high,
    }
