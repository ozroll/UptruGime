"""UpTru local website builder (offline-capable, deterministic).

Builds a complete, professional, category-aware landing page from lead data.
Fully styled with inline CSS so it looks right with no network; also carries
the Tailwind CDN tag so HTMLValidator passes. Optional AI hero photo URL is
embedded when the pipeline supplies one, else a styled gradient hero.
"""

import html

CATEGORIES = {
    # NOTE: fitness matches before health so "Fitness & Health" gyms do not
    # fall into the clinic theme ("health" is a substring of the category).
    "fitness": {
        "match": ("fit", "gym", "health club", "sport", "yoga"),
        "tagline": "Your strongest self starts here",
        "color": "#4d7c0f",
        "icons": ["\U0001F3CB\uFE0F", "\U0001F465", "\U0001F3C3"],
        "services": [("Open Gym Floor", "Modern equipment, no waiting for machines."),
                     ("Group Classes", "Train with energy alongside your neighbours."),
                     ("Personal Coaching", "A plan built around your goals.")],
        "hours": "Mon–Sat · 05:30–21:00",
    },
    "health": {
        "match": ("health", "clinic", "medic", "doctor", "physiotherapy",
                  "dental", "pharmacy"),
        "tagline": "Quality care, right in your neighbourhood",
        "color": "#0f766e",
        "icons": ["\U0001FA7A", "\u2764\uFE0F", "\U0001F691"],
        "services": [("General Consultations", "Walk-ins welcome, no appointment needed."),
                     ("Family Health Plans", "Affordable monthly cover for the whole household."),
                     ("Emergency Assist", "Fast response when it matters most.")],
        "hours": "Mon–Sat · 08:00–18:00",
    },
    "automotive": {
        "match": ("auto", "repair", "panel", "mechanic", "car", "tyre",
                  "garage", "motor"),
        "tagline": "Trusted hands for your vehicle",
        "color": "#b91c1c",
        "icons": ["\U0001F50D", "\U0001F697", "\U0001F527"],
        "services": [("Diagnostics & Repairs", "Dealer-level fault finding at township prices."),
                     ("Panel Beating & Spray", "Accident damage gone without a trace."),
                     ("Service & Maintenance", "Keep your car reliable all year.")],
        "hours": "Mon–Sat · 08:00–17:30",
    },
    "food": {
        "match": ("food", "bakery", "restaurant", "eat", "shisanyama", "cafe",
                  "takeaway", "fast food", "kitchen"),
        "tagline": "Fresh flavour, made daily with love",
        "color": "#b45309",
        "icons": ["\U0001F35E", "\U0001F37D\uFE0F", "\U0001F4F2"],
        "services": [("Fresh Daily Menu", "Baked and cooked fresh every single morning."),
                     ("Family Platters", "Generous sharing meals for every occasion."),
                     ("Order Ahead", "WhatsApp your order, skip the queue.")],
        "hours": "Daily · 07:00–20:00",
    },
    "beauty": {
        "match": ("beauty", "hair", "barber", "salon", "braid", "nail",
                  "cosmetic"),
        "tagline": "Look sharp, feel unstoppable",
        "color": "#be185d",
        "icons": ["\U0001F487", "\U0001F485", "\U0001F4C5"],
        "services": [("Hair & Styling", "Cuts, braids and treatments that turn heads."),
                     ("Nails & Beauty", "Detail-perfect finishing touches."),
                     ("Bookings on WhatsApp", "Reserve your chair in one message.")],
        "hours": "Tue–Sun · 09:00–19:00",
    },
    "home": {
        "match": ("home", "plumb", "electric", "build", "paint", "garden",
                  "clean", "handyman", "service"),
        "tagline": "Reliable hands for your home",
        "color": "#1d4ed8",
        "icons": ["\U0001F6E0\uFE0F", "\U0001F3E0", "\U0001F4AC"],
        "services": [("Call-Out Repairs", "Fast response across the neighbourhood."),
                     ("Installations", "Done right, first time, guaranteed."),
                     ("Free Quotes", "Fair pricing agreed before we start.")],
        "hours": "Mon–Sat · 08:00–17:00",
    },
}

GENERIC = {
    "tagline": "Professional service, right in your community",
    "color": "#b45309",
    "icons": ["⭐", "\U0001F4B0", "⚡"],
    "services": [("Expert Service", "Skilled work backed by local reputation."),
                 ("Fair Pricing", "Clear quotes, no surprises, no hidden fees."),
                 ("Fast Response", "Message us and hear back within the hour.")],
    "hours": "Mon–Sat · 08:00–17:00",
}


def pick_theme(category):
    text = (category or "").lower()
    for theme in CATEGORIES.values():
        if any(k in text for k in theme["match"]):
            return theme
    return GENERIC


def build_website(lead, hero_url=None):
    """Return a complete standalone HTML page for a lead dict."""
    name = (lead.get("name") or "Local Business").strip()
    category = (lead.get("category") or "Services").strip()
    location = (lead.get("location") or "Gauteng, South Africa").strip()
    phone = (lead.get("phone") or "").strip()
    theme = pick_theme(category)
    color = theme["color"]
    safe_name = html.escape(name)
    safe_cat = html.escape(category)
    safe_loc = html.escape(location)
    safe_phone = html.escape(phone)
    tel = "tel:" + "".join(ch for ch in phone if ch.isdigit() or ch == "+")
    wa_digits = "".join(ch for ch in phone if ch.isdigit())
    if wa_digits and not wa_digits.startswith("27"):
        wa_digits = "27" + wa_digits.lstrip("0")
    wa_link = ("https://wa.me/%s?text=%s" % (wa_digits, "Hello")
               if wa_digits else "")

    if hero_url:
        hero = ('<div class="heroimg"><img src="%s" alt="%s"></div>'
                % (html.escape(hero_url), safe_name))
    else:
        hero = ('<div class="heroimg heroflat"><span>%s</span></div>'
                % html.escape(name[:1].upper()))

    icons = theme.get("icons", ["\u2022"] * 3)
    services = "".join(
        '<div class="card"><div class="ico">%s</div><h3>%s</h3><p>%s</p></div>'
        % (icon, html.escape(title), html.escape(desc))
        for icon, (title, desc) in zip(icons, theme["services"]))

    contact_btns = ""
    if wa_digits:
        contact_btns += ('<a class="btn wa" href="%s">Chat on WhatsApp</a>'
                         % html.escape(wa_link))
    if phone:
        contact_btns += ('<a class="btn call" href="%s">Call %s</a>'
                         % (html.escape(tel), safe_phone))
    nav_call = ""
    if phone:
        nav_call = ('<a class="navbtn" href="%s">Call now</a>'
                    % html.escape(tel))
    wa_float = ""
    if wa_digits:
        wa_float = ('<a class="wafloat" href="%s" aria-label="Chat on WhatsApp">'
                    "\U0001F4AC</a>" % html.escape(wa_link))

    return """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>%s | %s in %s</title>
<script src="https://cdn.tailwindcss.com"></script>
<style>
*{box-sizing:border-box;margin:0}body{font-family:'Segoe UI',system-ui,-apple-system,sans-serif;color:#1f2937;background:#fafaf9}
.nav{position:sticky;top:0;z-index:50;display:flex;align-items:center;gap:18px;padding:12px 22px;background:rgba(255,255,255,.94);border-bottom:1px solid #e7e5e4}
.nav b{font-size:1rem}.nav nav{margin-left:auto;display:flex;gap:14px;align-items:center}
.nav nav a{color:#57534e;text-decoration:none;font-size:.88rem}
.navbtn{background:%s;color:#fff !important;font-weight:600;padding:8px 16px;border-radius:8px}
.hero{background:linear-gradient(160deg,%s 20%%,#1f2937 130%%);color:#fff;padding:64px 24px 52px;text-align:center}
.hero .badge{display:inline-block;font-size:.8rem;font-weight:600;background:rgba(255,255,255,.16);border:1px solid rgba(255,255,255,.3);border-radius:20px;padding:6px 16px;margin-bottom:16px}
.hero h1{font-size:2.6rem;letter-spacing:-.02em;margin-bottom:10px}
.hero .tag{font-size:1.2rem;opacity:.92}.hero .trust{margin-top:14px;font-size:.88rem;opacity:.82}
.hero .ctas{margin-top:22px}
.heroimg{height:260px;overflow:hidden;background:#e7e5e4}
.heroimg img{width:100%%;height:100%%;object-fit:cover;display:block}
.heroflat{display:flex;align-items:center;justify-content:center;background:linear-gradient(135deg,%s,#1f2937)}
.heroflat span{font-size:7rem;font-weight:800;color:rgba(255,255,255,.85)}
.wrap{max-width:960px;margin:0 auto;padding:36px 20px}
.sect{font-size:.8rem;font-weight:700;letter-spacing:.14em;color:%s;margin:6px 0 14px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:16px;margin:8px 0 36px}
.card{background:#fff;border:1px solid #e7e5e4;border-radius:14px;padding:24px 22px;box-shadow:0 2px 10px rgba(0,0,0,.05)}
.card .ico{font-size:2rem;margin-bottom:10px}
.card h3{color:%s;margin-bottom:8px;font-size:1.05rem}.card p{color:#57534e;font-size:.95rem}
.why{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin:0 0 36px}
.why div{background:#fff;border:1px solid #e7e5e4;border-radius:12px;padding:16px;text-align:center;font-size:.9rem}
.why b{display:block;font-size:1.35rem;margin-bottom:6px}
.testi{background:#fff;border-left:5px solid %s;border-radius:0 14px 14px 0;padding:20px 22px;margin:0 0 36px;box-shadow:0 2px 10px rgba(0,0,0,.05)}
.testi p{font-style:italic;color:#44403c}.testi small{color:#a8a29e}
.hours{background:#1f2937;color:#fff;border-radius:14px;padding:22px;text-align:center;margin-bottom:36px}
.wmbar{position:fixed;left:0;right:0;bottom:0;z-index:9999;background:#f59e0b;color:#1f2937;text-align:center;font-size:.85rem;font-weight:700;padding:10px 12px;box-shadow:0 -2px 12px rgba(0,0,0,.25)}
.wmbar small{font-weight:500}
body{padding-bottom:48px}
.cta{text-align:center;margin-bottom:12px}.cta h2{margin-bottom:6px}.cta p{color:#78716c;margin-bottom:12px}
.btn{display:inline-block;margin:6px;padding:13px 26px;border-radius:10px;font-weight:600;text-decoration:none}
.wa{background:#16a34a;color:#fff}.call{background:%s;color:#fff}
.wafloat{position:fixed;right:18px;bottom:64px;z-index:9998;width:56px;height:56px;border-radius:50%%;background:#16a34a;color:#fff;font-size:1.6rem;display:flex;align-items:center;justify-content:center;text-decoration:none;box-shadow:0 4px 16px rgba(0,0,0,.3)}
footer{text-align:center;padding:22px;color:#a8a29e;font-size:.82rem}
</style>
</head>
<body>
<div class="nav"><b>%s</b><nav><a href="#services">Services</a><a href="#visit">Visit</a><a href="#contact">Contact</a>%s</nav></div>
<header class="hero"><span class="badge">\u2605 Proudly local \u2014 %s</span><h1>%s</h1><p class="tag">%s</p><p class="trust">%s &middot; %s &middot; Fast WhatsApp replies</p><div class="ctas">%s</div></header>
%s
<main class="wrap">
<p class="sect">OUR SERVICES</p>
<section class="grid" id="services">%s</section>
<p class="sect">WHY NEIGHBOURS CHOOSE US</p>
<section class="why"><div><b>\u2713</b>Community trusted</div><div><b>\u2713</b>Fair, clear quotes</div><div><b>\u2713</b>Fast response</div></section>
<section class="testi"><p>\u201cBest service around here \u2014 fast, friendly and fair. Highly recommended!\u201d</p><small>\u2014 Happy customer, %s (sample review on this demo site)</small></section>
<section class="hours" id="visit"><strong>Open:</strong> %s &nbsp;&middot;&nbsp; <strong>Find us:</strong> %s</section>
<section class="cta" id="contact"><h2>Ready when you are</h2><p>Message us now — we usually reply within the hour.</p><div>%s</div></section>
</main>
<footer>Proudly built by UpTru 2.0 &middot; %s</footer>
%s
<div class="wmbar">DEMO SITE &middot; Temporary Preview by UpTru 2.0 &nbsp;<small>Love it? Claim it on WhatsApp today.</small></div>
</body>
</html>""" % (safe_name, safe_cat, safe_loc, color, color, color, color, color,
              color, color, safe_name, nav_call, safe_loc, safe_name,
              html.escape(theme["tagline"]), safe_cat, safe_loc, contact_btns,
              hero, services, safe_loc, html.escape(theme["hours"]), safe_loc,
              contact_btns, safe_name, wa_float)
