"""OpenStreetMap live source for UpTru 2.0 (free, no key).

Uses Nominatim for place-name geocoding and the Overpass API for business
nodes around a center point. Free forever under OSM's fair-use policies:
one lightweight query per radar scan, with an identifying User-Agent.

Honest limits: OSM township coverage varies — some areas list dozens of
shops, others few. Results carry real names/addresses; phone numbers and
websites exist only where mappers recorded them. Data (c) OpenStreetMap
contributors, ODbL.
"""

try:
    import requests
except ImportError:  # offline-minimal environments
    requests = None

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.nchc.org.tw/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
USER_AGENT = "UpTru/2.0 (hackathon demo; contact: local lead console)"
GEO_TIMEOUT = 8
OVERPASS_TIMEOUT = 12
SMALL_RADIUS_M = 3000
MAX_RESULTS = 40
CACHE_TTL_SECONDS = 24 * 3600
OSM_CACHE_FILE = "data/osm_cache.json"

# UpTru category -> accepted OSM tag values (shop / amenity / leisure / craft).
CATEGORY_TAGS = {
    "automotive repair": {"car_repair", "car", "car_parts", "tyres"},
    "food & bakery": {"bakery", "confectionery", "deli", "pastry"},
    "food & restaurant": {"restaurant", "fast_food", "cafe", "bar", "pub",
                          "food_court", "ice_cream"},
    "fitness & health": {"gym", "fitness_centre", "fitness_station", "yoga"},
    "beauty & hair": {"hairdresser", "beauty", "cosmetics", "barber"},
    "health services": {"clinic", "doctors", "hospital", "pharmacy", "dentist"},
    "home services": {"plumber", "electrician", "carpenter", "painter",
                      "handicraft", "hvac", "hardware", "paint",
                      "doityourself", "trade"},
}


def is_configured():
    return requests is not None


def _friendly_error(raw):
    low = (raw or "").lower()
    if "timed out" in low or "timeout" in low or "504" in low:
        return ("Overpass servers are busy right now — try again in a minute, "
                "or use the Store meanwhile.")
    if "429" in low or "rate" in low or "too many" in low:
        return "Overpass rate-limited us (HTTP 429) — wait a minute and retry."
    return "Overpass error: %s" % (raw or "unknown")[:200]


def _cache_key(location_text, category, radius_km):
    return "%s||%s||%s" % ((location_text or "").strip().lower(),
                            (category or "All").strip().lower(), radius_km)


def _read_cache(key):
    import json
    import os
    import time

    try:
        with open(OSM_CACHE_FILE, "r", encoding="utf-8") as f:
            store = json.load(f)
        entry = store.get(key)
        if entry and time.time() - entry.get("saved_at", 0) < CACHE_TTL_SECONDS:
            return entry
    except Exception:
        pass
    return None


def _write_cache(key, center, leads):
    import json
    import os
    import time

    try:
        os.makedirs(os.path.dirname(OSM_CACHE_FILE) or ".", exist_ok=True)
        try:
            with open(OSM_CACHE_FILE, "r", encoding="utf-8") as f:
                store = json.load(f)
        except Exception:
            store = {}
        store[key] = {"saved_at": time.time(), "center": center, "leads": leads}
        with open(OSM_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(store, f)
    except Exception:
        pass


def _fetch_overpass(headers, lat, lng, radius_m):
    """Race every mirror at once; first success wins.

    Returns (elements|None, error). Parallelism bounds one round to a
    single timeout instead of one per mirror.
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    around = "around:%d,%f,%f" % (radius_m, lat, lng)
    # Explicit tag filters use Overpass indexes; key-regex scans time out.
    query = ("[out:json][timeout:25];("
             "node(%s)[shop];node(%s)[amenity];"
             "node(%s)[craft];node(%s)[office];"
             "way(%s)[shop];way(%s)[amenity];"
             "way(%s)[craft];way(%s)[office];"
             ");out center %d;"
             % ((around,) * 8 + (MAX_RESULTS,)))

    def attempt(url):
        try:
            response = requests.post(url, data={"data": query},
                                     headers=headers, timeout=OVERPASS_TIMEOUT)
        except Exception as exc:
            return None, str(exc)[:200]
        if response.status_code == 200:
            try:
                return response.json().get("elements", []), ""
            except Exception:
                return None, "Overpass returned unreadable data"
        return None, "HTTP %s" % response.status_code

    errors = []
    with ThreadPoolExecutor(max_workers=len(OVERPASS_URLS)) as pool:
        futs = [pool.submit(attempt, url) for url in OVERPASS_URLS]
        for fut in as_completed(futs):
            elements, error = fut.result()
            if elements is not None:
                for other in futs:
                    other.cancel()
                return elements, ""
            errors.append(error)
    return None, errors[-1] if errors else ""


def _address(tags):
    parts = [tags.get("addr:housenumber", ""), tags.get("addr:street", "")]
    street = " ".join(p for p in parts if p).strip()
    area = (tags.get("addr:suburb") or tags.get("addr:neighbourhood")
            or tags.get("addr:city") or tags.get("addr:town") or "")
    return ", ".join(p for p in (street, area) if p) or area or "location withheld"


def _accepts(tags, category):
    wanted = CATEGORY_TAGS.get((category or "").strip().lower())
    if not wanted:
        return True  # "All" or unmapped: accept any named business
    values = {tags.get("shop", ""), tags.get("amenity", ""),
              tags.get("leisure", ""), tags.get("craft", ""),
              tags.get("office", "")}
    return bool(values & wanted)


def _to_lead(el, fallback_category):
    tags = el.get("tags", {})
    kind = (tags.get("shop") or tags.get("amenity") or tags.get("craft")
            or tags.get("leisure") or tags.get("office") or "business")
    category = fallback_category
    if not category or category == "All":
        category = kind.replace("_", " ").title()
    phone = tags.get("phone") or tags.get("contact:phone") or ""
    website = tags.get("website") or tags.get("contact:website")
    email = tags.get("email") or tags.get("contact:email") or ""
    return {
        "name": tags.get("name", "Unnamed business"),
        "category": category,
        "location": _address(tags),
        "has_website": bool(website),
        "website_url": website,
        "phone": phone,
        "email": email,
        "source": "osm",
        "osm_id": "%s/%s" % (el.get("type"), el.get("id")),
        "osm_kind": kind,
    }


def search_nearby(location_text, category="All", radius_km=15):
    """Live OSM business search. Never raises for API/tool errors.

    Returns {"available", "leads", "error", "center", "cached"}. On total
    Overpass failure, serves the 24h disk cache when one exists for the same
    search (cached=True) so a flaky upstream never blanks the radar.
    """
    if requests is None:
        return {"available": False, "leads": [],
                "error": "HTTP client unavailable in this environment",
                "center": None, "cached": False}
    if not (location_text or "").strip():
        return {"available": False, "leads": [],
                "error": "enter a location to search OpenStreetMap",
                "center": None, "cached": False}
    headers = {"User-Agent": USER_AGENT}
    try:
        geo = requests.get(NOMINATIM_URL, params={
            "q": location_text, "format": "json", "limit": 1,
        }, headers=headers, timeout=GEO_TIMEOUT)
        hits = geo.json()
        if geo.status_code != 200 or not hits:
            return {"available": False, "leads": [],
                    "error": "Could not locate '%s' on OpenStreetMap."
                             % location_text, "center": None, "cached": False}
        lat, lng = float(hits[0]["lat"]), float(hits[0]["lon"])
        label = hits[0].get("display_name", location_text)[:120]
    except Exception as exc:
        return {"available": False, "leads": [],
                "error": "Geocoding failed: %s" % str(exc)[:200],
                "center": None, "cached": False}
    radius_m = max(100, min(20000, int(radius_km * 1000)))
    center = {"lat": lat, "lng": lng, "label": label}
    elements, error = _fetch_overpass(headers, lat, lng, radius_m)
    if elements is None and radius_m > SMALL_RADIUS_M:
        # Wide-area queries are the first to time out on loaded instances;
        # a small-radius retry usually answers in seconds.
        elements, small_error = _fetch_overpass(headers, lat, lng,
                                                SMALL_RADIUS_M)
        if elements is None:
            error = small_error or error
    if elements is None:
        cached = _read_cache(_cache_key(location_text, category, radius_km))
        if cached:
            return {"available": True, "leads": cached["leads"],
                    "error": "", "center": cached["center"], "cached": True}
        return {"available": False, "leads": [],
                "error": _friendly_error(error), "center": center,
                "cached": False}
    leads = [_to_lead(el, category) for el in elements
             if el.get("tags", {}).get("name")
             and _accepts(el.get("tags", {}), category)][:MAX_RESULTS]
    _write_cache(_cache_key(location_text, category, radius_km), center, leads)
    return {"available": True, "leads": leads, "error": "",
            "center": center, "cached": False}
