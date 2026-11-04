"""Main CLI entry point for UpTru 2.0.

Runs the full pipeline for a sample business: discovery & routing, pitch
pack (audit, ads, website, outreach, trust), and a PDF report. Works offline
with local baselines; Meta AI enriches every stage when MODEL_API_KEY is set.
"""

import os

from core.meta_client import MetaClient
from core.orchestrator import LocalBusinessDiscoveryOrchestrator


def run_cli():
    print("==================================================")
    print("   UPTRU 2.0 — Autonomous B2B Commercial OS")
    print("==================================================")

    client = MetaClient()
    print("Meta AI: %s" % ("online (%s)" % client.model if client.is_configured
                            else "offline — local baselines"))
    orchestrator = LocalBusinessDiscoveryOrchestrator(client=client)

    # Sample test business profile (Daveyton, Gauteng)
    sample_business = {
        "name": "Kasi Touch Auto Repairs",
        "category": "Automotive & Panel Beating",
        "location": "Daveyton, Gauteng, South Africa",
        "website": None,  # Track A: No website (Greenfield)
        "phone": "+27 82 555 0117",
    }

    print("\n[+] Discovery & routing for: %s..." % sample_business["name"])
    try:
        result = orchestrator.discover_and_route(sample_business)
    except Exception as exc:
        print("    [!] Discovery failed: %s" % exc)
        return
    print("    - Track Assigned: %s" % result["track_assigned"])
    print("    - Has Website: %s" % result["has_website"])
    print("    - ZAR Tiers: %s" % ", ".join(result["zar_pricing_tiers"]))

    print("\n[+] Full pitch pack (audit, ads, website, outreach, trust)...")
    try:
        from server import validate_lead_pipeline, validate_pitch_pdf

        ok, pack, status = validate_lead_pipeline({
            "lead": {"name": sample_business["name"],
                     "category": sample_business["category"],
                     "location": sample_business["location"],
                     "phone": sample_business["phone"]},
            "monthly_budget_zar": 600,
        })
        if not ok:
            print("    [!] Pack failed (%s): %s" % (status, pack))
            return
        site = pack["website"]["deployed_path"] or pack["website"]["public_url"]
        print("    - Trust: %s/100 (%s)" % (pack["trust"]["trust_score"],
                                            pack["trust"]["risk_level"]))
        print("    - Reach: %s-%s people, %s-%s chats" % (
            pack["reach"]["reach_low"], pack["reach"]["reach_high"],
            pack["reach"]["whatsapp_chats_low"],
            pack["reach"]["whatsapp_chats_high"]))
        print("    - Website: %s" % site)
        ok, pdf, _ = validate_pitch_pdf(pack)
        if ok and site:
            pdf_path = os.path.join(os.path.dirname(site), pdf["filename"])
            with open(pdf_path, "wb") as f:
                f.write(pdf["pdf_bytes"])
            print("    - PDF: %s (%d bytes)" % (pdf_path, len(pdf["pdf_bytes"])))
    except Exception as exc:
        print("    [!] Pack stage skipped: %s" % exc)
        return
    print("\n[+] Pipeline execution verified successfully.")


if __name__ == "__main__":
    run_cli()
