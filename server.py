"""UpTru 2.0 — ASGI entry point serving the discovery dashboard API.

Runs on Starlette (stdlib-friendly, no extra install beyond the project
venv). Serves the same contract as the FastAPI spec:

  GET  /             -> Growth Console HTML
  GET  /dashboard    -> Video Match Dashboard (wired to the same API)
  GET  /generated_sites/<slug>/ -> deployed client preview (watermarked demo)
  GET  /api/health   -> {"status": "ok", ...}
  GET  /api/leads    -> verified lead store
  POST /api/leads    -> add a lead to the store
  POST /api/discover -> discovery action plan JSON
  POST /api/radar    -> filtered + verified lead search (store + OSM)
  POST /api/lead-pipeline -> full pitch pack for one lead
  POST /api/pitch-pdf -> pitch pack rendered as PDF download
  POST /api/voice-memo -> transcribe + summarize a voice memo (base64 JSON)
  GET  /api/voice/sample -> bundled offline voice-to-lead sample (never fails)
  POST /api/voice/transcribe -> voice memo -> transcript + extracted lead
  POST /api/voice/tts -> TTS outreach audio draft for a business owner
  POST /api/booking -> Tier booking + PayFast/Yoco payment link (offline)
  POST /api/intake -> client intake form + tier quote (stored locally)
  POST /api/wa-reply -> WhatsApp auto-reply for an incoming customer message
  POST /api/review-link -> review-collection message + click-to-chat link
  POST /api/judge -> winning response to a skeptical judge question
  POST /api/trust-audit -> fused UpTru + Penthera trust report JSON

Start with:  .venv/Scripts/python.exe server.py
Then open:   http://127.0.0.1:8000
"""

import json
import os

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from core.orchestrator import LocalBusinessDiscoveryOrchestrator
from core.trust_engine import UpTruTrustEngine
from core.scraper import LeadDiscoveryEngine
from core.business_auditor import AIBusinessAuditor
from core.ad_generator import MetaAdCampaignEngine
from core.deployer import SiteDeployer
from core.validator import HTMLValidator
from core.whatsapp_dispatcher import WhatsAppDispatcher
from core.meta_client import MetaClient
from core.voice_bot import VoiceBot, VoiceMemoProcessor
from core.payments_dispatch import BookingDispatcher
from core.whatsapp_bot import WhatsAppBot
from core.contact_script import build_contact_script
from core.intake import build_quote, save_intake, validate_intake_request
from core import judge_defense
from core.lead_verifier import (
    match_lead,
    project_reach,
    verify_lead,
)
from core import osm_adapter
from core import netlify_adapter
from core.pdf_report import build_pitch_pdf
from core.site_builder import build_website

orchestrator = LocalBusinessDiscoveryOrchestrator()
orchestrator_routing = LocalBusinessDiscoveryOrchestrator(ai_enabled=False)
trust_engine = UpTruTrustEngine()
trust_engine_static = UpTruTrustEngine(ai_enabled=False)
lead_store = LeadDiscoveryEngine()
media_client = None  # lazy MetaClient for Muse image generation


def _media():
    """Shared image client, created on first use.

    Wrapped in ResilientClient so live Meta calls get retries with
    backoff; offline mode never reaches the network (guarded by
    is_configured checks at every call site).
    """
    global media_client
    if media_client is None:
        from core.meta_client import MetaClient
        from core.resilience import ResilientClient

        media_client = ResilientClient(MetaClient())
    return media_client


IMAGE_SCENES = {
    "health": "welcoming local clinic reception with a friendly nurse",
    "automotive": "clean township auto workshop, mechanic at work",
    "food": "fresh baked goods and local dishes on display, appetizing",
    "fitness": "bright local gym interior with modern equipment",
    "beauty": "stylish salon interior with chairs, mirrors and braids on display",
    "home": "trusted handyman fixing a modern home interior, toolbox nearby",
}


def _scene_for(category):
    text = (category or "").lower()
    # Fitness before health: "Fitness & Health" gyms must not get clinic art.
    for key in ("fitness", "health", "automotive", "food", "beauty", "home"):
        markers = {"health": ("health", "clinic", "medic", "doctor"),
                   "automotive": ("auto", "repair", "panel", "car", "motor"),
                   "food": ("food", "bakery", "restaurant", "eat", "cafe"),
                   "fitness": ("fit", "gym", "sport"),
                   "beauty": ("beauty", "hair", "barber", "salon"),
                   "home": ("home", "plumb", "electric", "service")}[key]
        if any(m in text for m in markers):
            return IMAGE_SCENES[key]
    return "friendly small business storefront with happy customers"


def _generate_image(prompt):
    try:
        client = _media()
        if not client.is_configured:
            return None
        return client.generate_image(prompt)
    except Exception:
        return None
auditor = AIBusinessAuditor()
ad_engine = MetaAdCampaignEngine()
deployer = SiteDeployer()
html_validator = HTMLValidator()
dispatcher = WhatsAppDispatcher()
voice_processor = VoiceMemoProcessor()
booking_dispatcher = BookingDispatcher()

VOICE_EXTENSIONS = (".mp3", ".wav", ".m4a", ".ogg", ".webm", ".mp4",
                    ".aac", ".flac")
VOICE_MAX_B64 = 12_000_000  # ~9 MB of audio
TEMPLATES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")


def _render_index() -> str:
    with open(os.path.join(TEMPLATES_DIR, "index.html"), "r", encoding="utf-8") as f:
        return f.read()


def _render_dashboard() -> str:
    path = os.path.join(TEMPLATES_DIR, "video_match_dashboard.html")
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


GENERATED_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "generated_sites")


def generated_site_path(slug, filename="index.html"):
    """Safe path for a deployed preview file. None when unsafe/missing."""
    base = os.path.abspath(GENERATED_DIR)
    candidate = os.path.abspath(os.path.join(base, slug or "", filename or ""))
    if not candidate.startswith(base + os.sep):
        return None
    return candidate if os.path.isfile(candidate) else None


async def read_root(request: Request):
    return HTMLResponse(_render_index())


async def read_dashboard(request: Request):
    return HTMLResponse(_render_dashboard())


def _health_payload():
    try:
        configured = bool(_media().is_configured)
    except Exception:
        configured = False
    return {"status": "ok", "service": "uptru-2.0",
            "meta_configured": configured}


async def api_health(request: Request):
    return JSONResponse(_health_payload())


def validate_profile(profile):
    """Sync validation shared by both runners. Returns (ok, payload, status).

    On success: (True, action_plan_dict, 200).
    On failure: (False, {"detail": ...}, 4xx).
    """
    if not isinstance(profile, dict):
        return False, {"detail": "Body must be a JSON object"}, 400
    for field in ("name", "category", "location"):
        if not profile.get(field):
            return False, {"detail": "Missing required field: %s" % field}, 422
    return True, orchestrator.discover_and_route(profile), 200


async def api_discover(request: Request):
    try:
        profile = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JSONResponse({"detail": "Invalid JSON body"}, status_code=400)
    ok, payload, status = validate_profile(profile)
    return JSONResponse(payload, status_code=status)


def _leads_payload(check_websites=False):
    leads = [verify_lead(l, check_site=check_websites)
             for l in lead_store.load_leads()]
    return {
        "leads": leads,
        "counts": {
            "total": len(leads),
            "track_a": sum(1 for l in leads if l["track"] == "A"),
            "track_b": sum(1 for l in leads if l["track"] == "B"),
            "high_priority": sum(1 for l in leads if l["priority"] == "high"),
            "phone_valid": sum(1 for l in leads if l["phone_valid"]),
        },
    }


async def api_leads(request: Request):
    check = request.query_params.get("check_websites", "0") == "1"
    return JSONResponse(_leads_payload(check_websites=check))


def validate_add_lead(body):
    """Validate POST /api/leads. Returns (ok, payload, status)."""
    if not isinstance(body, dict):
        return False, {"detail": "Body must be a JSON object"}, 400
    for field in ("name", "category", "location"):
        if not (body.get(field) or "").strip():
            return False, {"detail": "Missing required field: %s" % field}, 422
    lead = {
        "name": body["name"].strip(),
        "category": body["category"].strip(),
        "location": body["location"].strip(),
        "has_website": bool(body.get("website_url")),
        "website_url": (body.get("website_url") or "").strip() or None,
        "phone": (body.get("phone") or "").strip(),
    }
    stored = lead_store.load_leads()
    stored.append(lead)
    with open(lead_store.data_file, "w", encoding="utf-8") as f:
        json.dump(stored, f, indent=4)
    return True, verify_lead(lead), 201


async def api_add_lead(request: Request):
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JSONResponse({"detail": "Invalid JSON body"}, status_code=400)
    ok, payload, status = validate_add_lead(body)
    return JSONResponse(payload, status_code=status)


def validate_radar(body):
    """Validate POST /api/radar. Returns (ok, payload, status)."""
    if not isinstance(body, dict):
        return False, {"detail": "Body must be a JSON object"}, 400
    location = (body.get("location") or "").strip()
    category = (body.get("category") or "All").strip() or "All"
    try:
        radius_km = max(1, min(100, int(body.get("radius_km", 15))))
    except (TypeError, ValueError):
        radius_km = 15
    website_filter = body.get("website_filter", "all")
    if website_filter not in ("all", "no_website", "has_website"):
        website_filter = "all"
    source = (body.get("source") or "store").strip().lower()
    if source == "both":  # legacy alias kept for old clients
        source = "all"
    if source not in ("store", "osm", "all"):
        source = "store"
    check = bool(body.get("check_websites", False))
    want_store = source in ("store", "all")
    want_osm = source in ("osm", "all")
    store_leads = []
    osm_block = {"available": False, "count": 0, "error": ""}
    if want_store:
        store_leads = [verify_lead(dict(l, source="store"), check_site=check)
                       for l in lead_store.load_leads()
                       if match_lead(l, location, category, website_filter)]
    osm_leads = []
    if want_osm:
        free = osm_adapter.search_nearby(location, category, radius_km)
        osm_block = {"available": free["available"], "count": 0,
                     "error": free["error"], "center": free["center"],
                     "cached": free.get("cached", False)}
        if free["available"]:
            osm_leads = [verify_lead(l, check_site=check)
                         for l in free["leads"]
                         if match_lead(l, "", "All", website_filter)]
            osm_block["count"] = len(osm_leads)
    matched, seen = [], set()
    hidden, hidden_chains, hidden_institutions = 0, 0, 0
    for lead in store_leads + osm_leads:
        if lead.get("is_chain"):
            hidden_chains += 1  # franchise: centrally marketed, unpitchable
            continue
        if lead.get("is_institution"):
            hidden_institutions += 1  # public body: not a business lead
            continue
        if not lead.get("reachable"):
            hidden += 1  # no phone, site, or email: never shown
            continue
        key = (lead["name"].lower(),
               str(lead.get("location", ""))[:25].lower())
        if key in seen:
            continue
        seen.add(key)
        matched.append(lead)
    matched.sort(key=lambda l: -l["priority_score"])
    geo = "%dkm radius around %s" % (radius_km, location or "store footprint")
    return True, {
        "location": location,
        "category": category,
        "radius_km": radius_km,
        "website_filter": website_filter,
        "source": source,
        "osm": osm_block,
        "targeting_geo": geo,
        "matched": len(matched),
        "hidden_unreachable": hidden,
        "hidden_chains": hidden_chains,
        "hidden_institutions": hidden_institutions,
        "leads": matched,
    }, 200


async def api_radar(request: Request):
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JSONResponse({"detail": "Invalid JSON body"}, status_code=400)
    ok, payload, status = validate_radar(body)
    return JSONResponse(payload, status_code=status)


def _email_draft(lead, site_label, campaign):
    import urllib.parse

    business = lead.get("name", "Local Business")
    subject = "Your free UpTru website preview for %s" % business
    body = (
        "Hi %s team,\n\nUpTru (AI growth agency) built a free mobile website "
        "preview for your business: %s\n\nWe also drafted a Meta ad campaign "
        "(%s) targeting customers near %s — headline: \"%s\".\n\n"
        "Want us to activate it this week? Reply to this email or WhatsApp us "
        "and we will launch it for you.\n\n— UpTru 2.0"
        % (business, site_label, campaign["campaign_name"],
           lead.get("location", "your area"),
           campaign["ad_creative"]["headline"])
    )
    return {
        "subject": subject,
        "body": body,
        "mailto": "mailto:?subject=%s&body=%s" % (
            urllib.parse.quote(subject), urllib.parse.quote(body)),
    }


def validate_lead_pipeline(body):
    """Validate POST /api/lead-pipeline. Returns (ok, payload, status)."""
    if not isinstance(body, dict) or not isinstance(body.get("lead"), dict):
        return False, {"detail": "Body must be {lead: {...}}"}, 400
    lead = body["lead"]
    for field in ("name", "category", "location"):
        if not (lead.get(field) or "").strip():
            return False, {"detail": "lead.%s is required" % field}, 422
    try:
        budget = max(0, float(body.get("monthly_budget_zar", 500)))
    except (TypeError, ValueError):
        budget = 500.0
    output_dir = body.get("output_dir", "generated_sites")

    verified = verify_lead(lead, check_site=bool(body.get("check_websites", False)))
    profile = {"name": lead["name"], "category": lead["category"],
               "location": lead["location"],
               "website": lead.get("website_url"),
               "phone": lead.get("phone", "")}
    audit_lead = {"name": lead["name"], "category": lead["category"],
                  "location": lead["location"],
                  "has_website": bool(lead.get("website_url")),
                  "website_url": lead.get("website_url"),
                  "phone": lead.get("phone", "")}
    # Independent AI stages run concurrently so one slow model round-trip
    # does not serialize pack latency. Each stage already falls back to
    # offline baselines when its own AI call fails.
    from concurrent.futures import ThreadPoolExecutor

    scene = _scene_for(lead.get("category", ""))
    hero_prompt = ("Photorealistic landscape photo, no text, no logos: %s. "
                   "Warm natural light, authentic South African township "
                   "business." % scene)
    ad_prompt = ("Square social media ad photo, no text, no logos, vibrant "
                 "and eye-catching: %s. Photorealistic." % scene)
    with ThreadPoolExecutor(max_workers=5) as pool:
        fut_routing = pool.submit(orchestrator_routing.discover_and_route,
                                  profile)
        fut_audit = pool.submit(auditor.perform_deep_audit, audit_lead)
        fut_campaign = pool.submit(ad_engine.generate_campaign_strategy,
                                   audit_lead, budget)
        fut_hero = pool.submit(_generate_image, hero_prompt)
        fut_ad = pool.submit(_generate_image, ad_prompt)
        routing = fut_routing.result()
        audit = fut_audit.result()
        campaign = fut_campaign.result()
        hero_url = fut_hero.result()
        ad_url = fut_ad.result()
    campaign["creative_image_url"] = ad_url
    reach = project_reach(budget)
    ladder_budgets = []
    for candidate in (max(100, int(budget // 2)), int(budget), int(budget * 2)):
        if candidate not in ladder_budgets:
            ladder_budgets.append(candidate)
    reach["ladder"] = [dict(project_reach(b), budget=b) for b in ladder_budgets]

    preview_html = build_website(audit_lead, hero_url=hero_url)
    valid, validation_msg = html_validator.validate_html(preview_html)
    deployed_path, public_url, netlify = None, "", {"available": False,
                                                    "error": ""}
    if preview_html:
        try:
            local_deployer = (deployer if output_dir == deployer.output_dir
                              else SiteDeployer(output_dir=output_dir))
            deployed_path = local_deployer.deploy_site(lead["name"], preview_html)
        except Exception:
            deployed_path = None
        if deployed_path and netlify_adapter.is_configured():
            netlify = netlify_adapter.deploy_folder(output_dir)
            if netlify["available"]:
                public_url = netlify_adapter.public_url_for(
                    netlify["site_url"],
                    local_deployer.slugify(lead["name"]))
    site_label = public_url or deployed_path or "instant preview (see Pitch Deck)"
    outreach = dispatcher.generate_outreach_payload(audit_lead, site_label)
    # Static trust scan only: the pipeline shows score/findings, and the two
    # trust AI calls would double pack latency for text the pack barely uses.
    # Full AI trust review stays available via POST /api/trust-audit.
    trust = trust_engine_static.audit_html(
        preview_html or "<html><body></body></html>",
        business_name=lead["name"], source="pipeline")

    return True, {
        "lead": verified,
        "routing": {
            "track_assigned": routing["track_assigned"],
            "has_website": routing["has_website"],
            "meta_channel_verification": routing["meta_channel_verification"],
            "zar_pricing_tiers": routing["zar_pricing_tiers"],
        },
        "audit": audit,
        "campaign": campaign,
        "reach": reach,
        "website": {
            "preview_html": preview_html,
            "deployed_path": deployed_path,
            "public_url": public_url,
            "netlify": {"available": netlify["available"],
                        "error": netlify.get("error", "")},
            "valid": valid,
            "validation": validation_msg,
        },
        "outreach": {
            "whatsapp_message": outreach["outreach_message"],
            "whatsapp_url": outreach["whatsapp_click_url"],
            "whatsapp_available": outreach["whatsapp_available"],
            "target_phone": outreach["target_phone"],
            "tel_link": "tel:+%s" % verified["phone_e164"] if verified["phone_e164"] else "",
            "email": _email_draft(audit_lead, site_label, campaign),
            "contact_script": build_contact_script(verified),
        },
        "trust": {
            "trust_score": trust["trust_score"],
            "risk_level": trust["risk_level"],
            "findings": trust["findings"],
            "recommendations": trust["recommendations"][:4],
            "ai_powered": trust["ai_powered"],
            "ai_analysis": trust["ai_analysis"],
        },
    }, 200


async def api_lead_pipeline(request: Request):
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JSONResponse({"detail": "Invalid JSON body"}, status_code=400)
    ok, payload, status = validate_lead_pipeline(body)
    return JSONResponse(payload, status_code=status)


def validate_pitch_pdf(body):
    """Validate POST /api/pitch-pdf. Body is a pipeline pack.

    Returns (ok, result, status); result holds filename + pdf_bytes.
    """
    if not isinstance(body, dict) or not isinstance(body.get("lead"), dict):
        return False, {"detail": "Body must be a pitch pack {lead: {...}}"}, 400
    name = body["lead"].get("name", "pitch")
    filename = "pitch-%s.pdf" % deployer.slugify(name)
    try:
        pdf = build_pitch_pdf(body)
    except Exception as exc:
        return False, {"detail": "PDF build failed: %s" % exc}, 500
    return True, {"filename": filename, "pdf_bytes": pdf}, 200


async def api_pitch_pdf(request: Request):
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JSONResponse({"detail": "Invalid JSON body"}, status_code=400)
    ok, payload, status = validate_pitch_pdf(body)
    if not ok:
        return JSONResponse(payload, status_code=status)
    return Response(
        payload["pdf_bytes"], media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="%s"'
                 % payload["filename"]})


def validate_voice_memo(body):
    """Validate POST /api/voice-memo. Returns (ok, payload, status).

    Body: {filename, audio_b64, language?}. Audio travels as base64 JSON so
    both the Starlette and stdlib runners accept it without multipart code.
    """
    import base64
    import tempfile

    if not isinstance(body, dict):
        return False, {"detail": "Body must be a JSON object"}, 400
    b64 = body.get("audio_b64") or ""
    filename = (body.get("filename") or "memo.mp3").strip()
    if not b64:
        return False, {"detail": "audio_b64 is required"}, 400
    if len(b64) > VOICE_MAX_B64:
        return False, {"detail": "Audio too large (9 MB max)"}, 413
    if not filename.lower().endswith(VOICE_EXTENSIONS):
        return False, {"detail": "Unsupported audio type (mp3/wav/m4a/ogg/webm/mp4/aac/flac)"}, 400
    try:
        raw = base64.b64decode(b64)
    except Exception:
        return False, {"detail": "audio_b64 is not valid base64"}, 400
    suffix = os.path.splitext(filename)[1].lower() or ".mp3"
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(raw)
            tmp_path = tmp.name
        try:
            transcript = voice_processor.transcribe(
                tmp_path, language=(body.get("language") or None))
        except RuntimeError as exc:
            return False, {"detail": "%s (needs MODEL_API_KEY)" % exc}, 503
        except Exception as exc:
            return False, {"detail": "Transcription failed: %s" % str(exc)[:200]}, 502
        return True, {
            "filename": filename,
            "model": voice_processor.transcribe_model,
            "transcript": transcript,
            "summary": voice_processor.summarize_memo(transcript),
        }, 200
    finally:
        try:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass


async def api_voice_memo(request: Request):
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JSONResponse({"detail": "Invalid JSON body"}, status_code=400)
    ok, payload, status = validate_voice_memo(body)
    return JSONResponse(payload, status_code=status)


async def api_voice_sample(request: Request):
    return JSONResponse(VoiceBot().transcribe())


def validate_voice_transcribe(body):
    """Validate POST /api/voice/transcribe. Returns (ok, payload, status).

    Body: {audio_base64?}. Empty body serves the offline sample.
    """
    import base64

    if not isinstance(body, dict):
        return False, {"detail": "Body must be a JSON object"}, 400
    audio_bytes = None
    b64 = (body.get("audio_base64") or "").strip()
    if b64:
        if len(b64) > VOICE_MAX_B64:
            return False, {"detail": "Audio too large (9 MB max)"}, 413
        try:
            audio_bytes = base64.b64decode(b64)
        except Exception:
            return False, {"detail": "audio_base64 is not valid base64"}, 400
    bot = VoiceBot(meta_client=MetaClient())
    return True, bot.transcribe(audio_bytes=audio_bytes), 200


async def api_voice_transcribe(request: Request):
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JSONResponse({"detail": "Invalid JSON body"}, status_code=400)
    ok, payload, status = validate_voice_transcribe(body)
    return JSONResponse(payload, status_code=status)


def validate_voice_tts(body):
    """Validate POST /api/voice/tts. Returns (ok, payload, status)."""
    if not isinstance(body, dict):
        return False, {"detail": "Body must be a JSON object"}, 400
    text = body.get("text") or (
        "Your business has no website, you're losing R15k per month")
    bot = VoiceBot(meta_client=MetaClient())
    return True, bot.text_to_speech(text), 200


async def api_voice_tts(request: Request):
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JSONResponse({"detail": "Invalid JSON body"}, status_code=400)
    ok, payload, status = validate_voice_tts(body)
    return JSONResponse(payload, status_code=status)


def validate_booking(body):
    """Validate POST /api/booking. Returns (ok, payload, status).

    Body: {lead: {name, phone}, service?, amount_zar?, gateway?,
    confirm?} to create (and optionally confirm), or {booking_id} to
    confirm a pending booking. Pure offline build (PayFast URL / Yoco
    payload, no network).
    """
    if not isinstance(body, dict):
        return False, {"detail": "Body must be a JSON object"}, 400
    if body.get("booking_id") and not body.get("lead"):
        try:
            return True, booking_dispatcher.confirm_booking(
                body["booking_id"]), 200
        except KeyError as exc:
            return False, {"detail": str(exc)}, 404
    if not isinstance(body.get("lead"), dict):
        return False, {"detail": "Body must be {lead: {name, phone}, ...}"}, 400
    lead = body["lead"]
    service = ((body.get("service") or "Tier 1: Website Only").strip()
               or "Tier 1: Website Only")
    gateway = (body.get("gateway") or "payfast").strip().lower()
    if gateway == "payfast" and not booking_dispatcher.payfast.is_configured:
        return False, {"detail": (
            "PayFast sandbox credentials not configured. Set "
            "PAYFAST_MERCHANT_ID and PAYFAST_MERCHANT_KEY (free sandbox "
            "pair from payfast.co.za) — the demo only uses the PayFast "
            "sandbox, never live money.")}, 422
    try:
        amount = float(body.get("amount_zar", 1500.00))
    except (TypeError, ValueError):
        return False, {"detail": "amount_zar must be a number"}, 422
    try:
        booking = booking_dispatcher.create_booking(
            {"name": lead.get("name", "Local Business"),
             "phone": lead.get("phone", "")},
            service, amount, gateway=gateway,
            return_url=body.get(
                "return_url", "https://demo.uptru.co.za/booking-confirmed"),
            cancel_url=body.get(
                "cancel_url", "https://demo.uptru.co.za/booking-cancelled"))
    except ValueError as exc:
        return False, {"detail": str(exc)}, 422
    if body.get("confirm"):
        booking = booking_dispatcher.confirm_booking(booking["id"])
    return True, booking, 200


async def api_booking(request: Request):
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JSONResponse({"detail": "Invalid JSON body"}, status_code=400)
    ok, payload, status = validate_booking(body)
    return JSONResponse(payload, status_code=status)


def validate_intake(body):
    """Validate POST /api/intake. Returns (ok, payload, status)."""
    if not isinstance(body, dict):
        return False, {"detail": "Body must be a JSON object"}, 400
    record, errors = validate_intake_request(body)
    if errors:
        return False, {"detail": "; ".join(errors)}, 422
    try:
        save_intake(record)
    except OSError as exc:
        return False, {"detail": "Could not store intake: %s" % exc}, 500
    return True, build_quote(record), 200


async def api_intake(request: Request):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"detail": "Invalid JSON body"}, status_code=400)
    ok, payload, status = validate_intake(body)
    return JSONResponse(payload, status_code=status)


def validate_wa_reply(body):
    """Validate POST /api/wa-reply. Returns (ok, payload, status)."""
    if not isinstance(body, dict):
        return False, {"detail": "Body must be a JSON object"}, 400
    business = body.get("business") or "Local Business"
    return True, {
        "reply": WhatsAppBot().auto_reply(
            body.get("text", ""), business_name=business),
        "business": business,
    }, 200


async def api_wa_reply(request: Request):
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JSONResponse({"detail": "Invalid JSON body"}, status_code=400)
    ok, payload, status = validate_wa_reply(body)
    return JSONResponse(payload, status_code=status)


def validate_review_link(body):
    """Validate POST /api/review-link. Returns (ok, payload, status)."""
    if not isinstance(body, dict) or not isinstance(body.get("lead"), dict):
        return False, {"Detail": "Body must be {lead: {name, phone}}"}, 400
    return True, WhatsAppBot().review_request(
        body["lead"], review_url=body.get("review_url", "")), 200


async def api_review_link(request: Request):
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JSONResponse({"detail": "Invalid JSON body"}, status_code=400)
    ok, payload, status = validate_review_link(body)
    return JSONResponse(payload, status_code=status)


def validate_judge(body):
    """Validate POST /api/judge. Returns (ok, payload, status).

    Body: {trap_id?} for an exact trap, or {question?} for keyword match.
    """
    if not isinstance(body, dict):
        return False, {"detail": "Body must be a JSON object"}, 400
    trap_id = (body.get("trap_id") or "").strip()
    if trap_id:
        try:
            trap = judge_defense.get_trap(trap_id)
        except KeyError:
            return False, {"detail": "Unknown trap_id; one of %s" % ", ".join(
                judge_defense.list_traps())}, 404
        return True, {"match": "exact", "trap": trap}, 200
    words = [w for w in (body.get("question") or "").lower().split()
             if len(w) > 3]
    scored = []
    for trap in judge_defense.JUDGE_TRAPS:
        hay = (trap["trap"] + " " + trap["title"] + " " + trap["id"]).lower()
        scored.append((sum(1 for w in words if w in hay), trap))
    scored.sort(key=lambda s: -s[0])
    if not scored or scored[0][0] <= 0:
        return True, {
            "match": "none",
            "traps": judge_defense.list_traps(),
            "hint": ("Ask about acquisition cost, copycats, or audit "
                     "accuracy — or pass trap_id."),
        }, 200
    return True, {"match": "keyword", "trap": scored[0][1],
                  "alternatives": [t["id"] for _, t in scored[1:]]}, 200


async def api_judge(request: Request):
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JSONResponse({"detail": "Invalid JSON body"}, status_code=400)
    ok, payload, status = validate_judge(body)
    return JSONResponse(payload, status_code=status)


def validate_trust_audit(body):
    """Validate POST /api/trust-audit. Returns (ok, payload, status)."""
    if not isinstance(body, dict):
        return False, {"detail": "Body must be a JSON object"}, 400
    if body.get("html_content"):
        report = trust_engine.audit_html(
            body["html_content"],
            business_name=body.get("business_name", "Local Business"),
            source=body.get("source", "api"),
        )
        return True, report, 200
    site_slug = (body.get("site_slug") or "").strip()
    if not site_slug:
        return False, {"detail": "Provide html_content or site_slug"}, 422
    try:
        report = trust_engine.audit_deployed_site(
            site_slug,
            output_dir=body.get("output_dir", "generated_sites"),
            business_name=body.get("business_name"),
        )
    except FileNotFoundError as exc:
        return False, {"detail": str(exc)}, 404
    return True, report, 200


async def api_trust_audit(request: Request):
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JSONResponse({"detail": "Invalid JSON body"}, status_code=400)
    ok, payload, status = validate_trust_audit(body)
    return JSONResponse(payload, status_code=status)


app = Starlette(
    routes=[
        Route("/", read_root, methods=["GET"]),
        Route("/dashboard", read_dashboard, methods=["GET"]),
        Mount("/generated_sites", StaticFiles(directory=GENERATED_DIR,
                                              html=True),
              name="generated_sites"),
        Route("/api/health", api_health, methods=["GET"]),
        Route("/api/leads", api_leads, methods=["GET"]),
        Route("/api/leads", api_add_lead, methods=["POST"]),
        Route("/api/discover", api_discover, methods=["POST"]),
        Route("/api/radar", api_radar, methods=["POST"]),
        Route("/api/lead-pipeline", api_lead_pipeline, methods=["POST"]),
        Route("/api/pitch-pdf", api_pitch_pdf, methods=["POST"]),
        Route("/api/voice-memo", api_voice_memo, methods=["POST"]),
        Route("/api/voice/sample", api_voice_sample, methods=["GET"]),
        Route("/api/voice/transcribe", api_voice_transcribe,
              methods=["POST"]),
        Route("/api/voice/tts", api_voice_tts, methods=["POST"]),
        Route("/api/booking", api_booking, methods=["POST"]),
        Route("/api/intake", api_intake, methods=["POST"]),
        Route("/api/wa-reply", api_wa_reply, methods=["POST"]),
        Route("/api/review-link", api_review_link, methods=["POST"]),
        Route("/api/judge", api_judge, methods=["POST"]),
        Route("/api/trust-audit", api_trust_audit, methods=["POST"]),
    ]
)


def _run_stdlib(host="127.0.0.1", port=8000):
    """Zero-dependency fallback: serve the same routes via http.server."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        server_version = "UpTru/2.0"

        def _send_json(self, obj, status=200):
            body = json.dumps(obj).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_html(self, html, status=200):
            body = html.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_pdf(self, pdf_bytes, filename):
            self.send_response(200)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Disposition",
                             'attachment; filename="%s"' % filename)
            self.send_header("Content-Length", str(len(pdf_bytes)))
            self.end_headers()
            self.wfile.write(pdf_bytes)

        def _send_static(self, url_path):
            parts = url_path.split("/")[2:]
            slug = parts[0] if parts else ""
            filename = "/".join(parts[1:]) or "index.html"
            if filename.endswith("/"):
                filename += "index.html"
            path = generated_site_path(
                slug, filename.replace("/", os.sep))
            if not path:
                self._send_json({"detail": "Preview not found"}, status=404)
                return
            with open(path, "rb") as f:
                body = f.read()
            ctype = "text/html; charset=utf-8"
            if path.endswith(".css"):
                ctype = "text/css"
            elif path.endswith(".js"):
                ctype = "application/javascript"
            elif path.endswith(".json"):
                ctype = "application/json"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):  # noqa: N802
            route = self.path.split("?")[0]
            if route == "/":
                self._send_html(_render_index())
            elif route == "/dashboard":
                self._send_html(_render_dashboard())
            elif route.startswith("/generated_sites/"):
                self._send_static(route)
            elif route == "/api/health":
                self._send_json(_health_payload())
            elif route == "/api/leads":
                check = "check_websites=1" in (self.path.split("?", 1) + [""])[1]
                self._send_json(_leads_payload(check_websites=check))
            elif route == "/api/voice/sample":
                self._send_json(VoiceBot().transcribe())
            else:
                self._send_json({"detail": "Not found"}, status=404)

        def do_POST(self):  # noqa: N802
            route = self.path.split("?")[0]
            if route not in ("/api/discover", "/api/trust-audit", "/api/leads",
                             "/api/radar", "/api/lead-pipeline",
                             "/api/pitch-pdf", "/api/voice-memo",
                             "/api/voice/transcribe", "/api/voice/tts",
                             "/api/booking", "/api/intake", "/api/wa-reply",
                             "/api/review-link", "/api/judge"):
                self._send_json({"detail": "Not found"}, status=404)
                return
            try:
                length = int(self.headers.get("Content-Length", 0) or 0)
                if length > 15 * 1024 * 1024:
                    self._send_json({"detail": "Body too large"}, status=413)
                    return
                body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            except (ValueError, UnicodeDecodeError):
                self._send_json({"detail": "Invalid JSON body"}, status=400)
                return
            if route == "/api/pitch-pdf":
                ok, payload, status = validate_pitch_pdf(body)
                if not ok:
                    self._send_json(payload, status=status)
                else:
                    self._send_pdf(payload["pdf_bytes"], payload["filename"])
                return
            if route == "/api/trust-audit":
                _, payload, status = validate_trust_audit(body)
            elif route == "/api/voice-memo":
                _, payload, status = validate_voice_memo(body)
            elif route == "/api/voice/transcribe":
                _, payload, status = validate_voice_transcribe(body)
            elif route == "/api/voice/tts":
                _, payload, status = validate_voice_tts(body)
            elif route == "/api/booking":
                _, payload, status = validate_booking(body)
            elif route == "/api/intake":
                _, payload, status = validate_intake(body)
            elif route == "/api/wa-reply":
                _, payload, status = validate_wa_reply(body)
            elif route == "/api/review-link":
                _, payload, status = validate_review_link(body)
            elif route == "/api/judge":
                _, payload, status = validate_judge(body)
            elif route == "/api/leads":
                _, payload, status = validate_add_lead(body)
            elif route == "/api/radar":
                _, payload, status = validate_radar(body)
            elif route == "/api/lead-pipeline":
                _, payload, status = validate_lead_pipeline(body)
            else:
                _, payload, status = validate_profile(body)
            self._send_json(payload, status=status)

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer((host, port), Handler)
    print("UpTru 2.0 serving (stdlib) on http://%s:%d" % (host, port))
    httpd.serve_forever()


if __name__ == "__main__":
    import sys

    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    # Prefer a full ASGI server; fall back to stdlib http.server.
    for _runner in ("granian", "uvicorn"):
        try:
            if _runner == "granian":
                from granian import Granian

                Granian(
                    "server:app", address="127.0.0.1", port=port,
                    interface="asgi",
                ).serve()
            else:
                import uvicorn

                uvicorn.run("server:app", host="127.0.0.1", port=port)
            break
        except Exception as exc:  # noqa: BLE001 - try next runner
            print("runner %s unavailable (%s), trying next" % (_runner, exc))
    else:
        _run_stdlib(port=port)
