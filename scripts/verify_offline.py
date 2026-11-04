"""Offline end-to-end proof: radar -> pack -> PDF with no .env and no keys.

Runs the exact validate_* handlers server.py exposes, plus template renders
and route registration. Exit 0 only if every stage succeeds.
Run: .venv/Scripts/python.exe scripts/verify_offline.py
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import server  # noqa: E402

FAILURES = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name
          + (" (%s)" % detail if detail else ""))
    if not cond:
        FAILURES.append(name)


def main():
    check("no .env file present", not os.path.exists(".env"))
    check("no live key configured",
          not server._media().is_configured, "offline mode")

    ok, radar, status = server.validate_radar(
        {"location": "Daveyton", "category": "All", "radius_km": 15,
         "website_filter": "all", "source": "all"})
    check("radar scan ok", ok and status == 200,
          "matched=%s osm=%s" % (radar.get("matched"),
                                 (radar.get("osm") or {}).get("available")))
    check("radar leads non-empty", len(radar.get("leads", [])) > 0)

    lead = radar["leads"][0]
    # Pack into a temp dir: the proof must not redeploy demo sites.
    with tempfile.TemporaryDirectory() as tmp:
        ok, pack, status = server.validate_lead_pipeline(
            {"lead": {"name": lead["name"], "category": lead["category"],
                      "location": lead["location"],
                      "phone": lead.get("phone", ""),
                      "website_url": lead.get("website_url")},
             "monthly_budget_zar": 600, "output_dir": tmp})
    check("pitch pack ok", ok and status == 200,
          "track=%s" % pack["lead"].get("track"))
    for section in ("website", "campaign", "reach", "outreach", "trust",
                    "audit", "routing"):
        check("pack has " + section, section in pack)
    check("pack has zar tiers",
          "zar_pricing_tiers" in pack.get("routing", {}))

    ok, pdf, status = server.validate_pitch_pdf(pack)
    blob = pdf.get("pdf_bytes", b"") if ok else b""
    check("pdf ok", ok and status == 200 and blob.startswith(b"%PDF"),
          "%d bytes" % len(blob))

    check("console renders", "LEAD RADAR" in server._render_index())
    check("dashboard renders", "root" in server._render_dashboard())
    paths = [getattr(r, "path", "") for r in server.app.routes]
    for route in ("/", "/dashboard", "/api/radar", "/api/lead-pipeline",
                  "/api/pitch-pdf"):
        check("route " + route, route in paths)

    ok, voice, status = server.validate_voice_memo(
        {"filename": "demo.mp3", "audio_b64": "QUJDRA=="})
    check("voice degrades honestly (503, no crash)",
          (not ok) and status == 503
          and "MODEL_API_KEY" in voice.get("detail", ""))

    print("FAILURES: %d" % len(FAILURES))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
