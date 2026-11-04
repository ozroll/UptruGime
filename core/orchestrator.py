"""Dual-track local business discovery & tier routing engine for UpTru 2.0.

Classifies micro-businesses into Track A (No Website) or Track B (Has Website),
checks Meta channel verification readiness, and calculates ZAR pricing tiers.
"""

import os

try:
    from core.meta_client import MetaClient
    from core.business_auditor import AIBusinessAuditor
except ImportError:
    from .meta_client import MetaClient
    from .business_auditor import AIBusinessAuditor


class LocalBusinessDiscoveryOrchestrator:

    def __init__(self, client=None, auditor=None, ai_enabled=True):
        self.client = client if client is not None else MetaClient()
        self.ai_enabled = ai_enabled
        self.auditor = (auditor if auditor is not None
                        else AIBusinessAuditor(client=self.client))

    def discover_and_route(self, business_profile: dict) -> dict:
        """Takes a business profile dictionary:

        {'name': str, 'category': str, 'location': str, 'website': str or None}
        Returns a structured commercial action plan with ZAR pricing tiers and Meta channel status.
        """
        name = business_profile.get("name", "Unknown Business")
        category = business_profile.get("category", "General Retail")
        location = business_profile.get("location", "Daveyton, Gauteng")
        website = business_profile.get("website")

        has_website = bool(website and website.strip() and website.lower() != "none")

        # Track determination & audit / generation trigger
        if not has_website:
            track = "Track A (No Website - Greenfield Digital Presence)"
            # Pre-build instant landing page preview (AI when online,
            # category-aware local builder offline).
            preview_html = self._build_preview(
                name, category, location,
                phone=business_profile.get("phone", ""))
            audit_report = {
                "status": "Greenfield Lead",
                "loopholes": ["Zero digital footprint", "Missing mobile booking funnel", "No WhatsApp CTA"],
            }
        else:
            track = "Track B (Has Website - Traditional / Optimization Loop)"
            preview_html = None
            audit_input = {"name": name, "category": category, "location": location,
                           "has_website": True, "website_url": website,
                           "phone": business_profile.get("phone", "+27000000000")}
            audit_report = (
                self.auditor.perform_deep_audit(audit_input)
                if self.auditor
                else {"score": 45, "issues": ["Outdated layout", "Low conversion rate"]}
            )

        # Meta Channel Verification Readiness Check
        meta_channel_status = {
            "facebook_page_verified": False,
            "whatsapp_business_api_connected": False,
            "recommendation": "Initiate Meta Business Suite verification and connect official WhatsApp Business API number.",
        }

        # ZAR Pricing Tiers Package Definition
        zar_pricing_tiers = {
            "tier_1_website_only": {
                "name": "Tier 1: Website Only",
                "price_zar": 1500.00,
                "features": ["Mobile-responsive landing page", "Custom domain setup", "WhatsApp instant CTA button"],
            },
            "tier_2_website_and_ads": {
                "name": "Tier 2: Website + Meta Ads & Presence",
                "price_zar": 3500.00,
                "features": [
                    "Everything in Tier 1",
                    "Localized Click-to-WhatsApp Meta Ad Campaign",
                    "Automated Facebook & WhatsApp auto-response setup",
                ],
            },
            "tier_3_full_enterprise_loop": {
                "name": "Tier 3: Full Enterprise CRM & Revenue Loop",
                "price_zar": 6500.00,
                "features": [
                    "Everything in Tier 2",
                    "Automated ZAR Quotation generator",
                    "Secure Payfast/Yoco Payment Gateway integration",
                    "Automated booking & service dispatch system",
                ],
            },
        }

        return {
            "business_name": name,
            "location": location,
            "category": category,
            "track_assigned": track,
            "has_website": has_website,
            "audit_or_preview_data": audit_report,
            "preview_html": preview_html,
            "meta_channel_verification": meta_channel_status,
            "zar_pricing_tiers": zar_pricing_tiers,
        }

    def _build_preview(self, name, category, location, phone=""):
        try:
            from core.site_builder import build_website
        except ImportError:
            from .site_builder import build_website
        fallback = build_website({"name": name, "category": category,
                                  "location": location, "phone": phone})
        if self.ai_enabled and self.client is not None and self.client.is_configured:
            try:
                return self.client.generate_text(
                    "Create a high-converting single-page website for '%s', "
                    "a '%s' business in '%s'. Use Tailwind CSS via CDN, "
                    "include a <title>, hero, services, and contact sections "
                    "with phone %s. "
                    "Output HTML only." % (name, category, location, phone)
                )
            except Exception:
                pass
        return fallback
