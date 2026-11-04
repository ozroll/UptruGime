"""Reflex Full-Stack Dashboard for UpTru 2.0.

Provides an enterprise-grade web interface featuring dual-track discovery,
tiered ZAR pricing packages, Meta channel verification, and AI audit controls.
"""

import os

import reflex as rx
from core.orchestrator import LocalBusinessDiscoveryOrchestrator
from core.meta_client import MetaClient
from core.deployer import SiteDeployer

class UpTruState(rx.State):
    """Application state for UpTru 2.0 dashboard."""
    business_name: str = "Kasi Touch Auto Repairs"
    category: str = "Automotive & Panel Beating"
    location: str = "Daveyton, Gauteng"
    website_input: str = ""
    
    # Results state
    output_track: str = "Awaiting discovery run..."
    output_has_website: bool = False
    audit_summary: str = "Run discovery to generate AI business audit."
    tier_1_info: str = "Tier 1: Website Only — R1,500 ZAR"
    tier_2_info: str = "Tier 2: Website + Meta Ads — R3,500 ZAR"
    tier_3_info: str = "Tier 3: Full Enterprise CRM Loop — R6,500 ZAR"
    meta_status: str = "Meta Channel Status: Pending Verification"
    is_loading: bool = False
    pdf_status: str = "No PDF generated yet."
    live_demo_url: str = "/generated_sites/kasi_touch_auto_repairs/index.html"
    demo_badge_text: str = "Sample offline - Local preview"

    def set_business_name(self, value: str):
        self.business_name = value

    def set_category(self, value: str):
        self.category = value

    def set_location(self, value: str):
        self.location = value

    def set_website_input(self, value: str):
        self.website_input = value

    def run_discovery(self):
        """Executes the dual-track discovery and routing orchestrator."""
        self.is_loading = True
        try:
            client = MetaClient()
            orchestrator = LocalBusinessDiscoveryOrchestrator(client=client)
            
            profile = {
                "name": self.business_name,
                "category": self.category,
                "location": self.location,
                "website": self.website_input if self.website_input.strip() else None
            }
            
            result = orchestrator.discover_and_route(profile)
            
            self.output_track = result["track_assigned"]
            self.output_has_website = result["has_website"]
            self.audit_summary = str(result["audit_or_preview_data"])
            
            tiers = result["zar_pricing_tiers"]
            self.tier_1_info = f"{tiers['tier_1_website_only']['name']} — R{tiers['tier_1_website_only']['price_zar']:,.2f} ZAR • Get Found: Website + presence fix → Est. +20 customers/mo"
            self.tier_2_info = f"{tiers['tier_2_website_and_ads']['name']} — R{tiers['tier_2_website_and_ads']['price_zar']:,.2f} ZAR • Get Customers: + Instagram/FB ads → Est. R8k extra revenue"
            self.tier_3_info = f"{tiers['tier_3_full_enterprise_loop']['name']} — R{tiers['tier_3_full_enterprise_loop']['price_zar']:,.2f} ZAR • Full CRM + WhatsApp auto → Est. R18k/mo"
            slug = SiteDeployer().slugify(self.business_name)
            if os.path.isfile(os.path.join("generated_sites", slug, "index.html")):
                self.live_demo_url = f"/generated_sites/{slug}/index.html"
                self.demo_badge_text = "Sample offline - Local preview"
            
            meta_rec = result["meta_channel_verification"]["recommendation"]
            self.meta_status = f"Meta Verification: {meta_rec}"
        except Exception as e:
            self.output_track = f"Error executing pipeline: {str(e)}"
        finally:
            self.is_loading = False

    def generate_pdf(self):
        """Builds the full pitch pack and saves it as a PDF report."""
        try:
            from server import validate_lead_pipeline, validate_pitch_pdf

            lead = {"name": self.business_name, "category": self.category,
                    "location": self.location, "phone": "",
                    "website_url": self.website_input.strip() or None}
            ok, pack, _ = validate_lead_pipeline(
                {"lead": lead, "monthly_budget_zar": 600})
            if not ok:
                self.pdf_status = "PDF failed: %s" % pack.get("detail", "?")
                return
            ok, pdf, _ = validate_pitch_pdf(pack)
            if not ok:
                self.pdf_status = "PDF failed (Sample offline)"
                return
            path = os.path.join("generated_sites", pdf["filename"])
            with open(path, "wb") as f:
                f.write(pdf["pdf_bytes"])
            self.pdf_status = "PDF generated: %s (%d bytes)" % (
                path, len(pdf["pdf_bytes"]))
        except Exception as e:
            self.pdf_status = "PDF unavailable (Sample offline): %s" % str(e)[:100]


def index() -> rx.Component:
    return rx.container(
        rx.vstack(
            # Header
            rx.heading("UPTRU 2.0 — Autonomous B2B Commercial OS", size="8", color="rgb(30, 41, 59)"),
            rx.text("AI-powered local business discovery, instant landing pages, ZAR pricing tiers, and Meta CRM migration.", color="rgb(100, 116, 139)"),
            rx.hstack(
                rx.badge("Meta Muse Spark 1.3 • Reasoning/Copy", background_color="rgba(139,92,246,0.1)"),
                rx.badge("Meta Muse Image 1.0 • Creative", background_color="rgba(0,212,255,0.1)"),
                width="100%",
            ),

            rx.divider(),
            
            # Input Form Grid
            rx.hstack(
                rx.vstack(
                    rx.text("Business Name", weight="bold"),
                    rx.input(value=UpTruState.business_name, on_change=UpTruState.set_business_name, width="100%"),
                ),
                rx.vstack(
                    rx.text("Category", weight="bold"),
                    rx.input(value=UpTruState.category, on_change=UpTruState.set_category, width="100%"),
                ),
                width="100%",
            ),
            rx.hstack(
                rx.vstack(
                    rx.text("Location", weight="bold"),
                    rx.input(value=UpTruState.location, on_change=UpTruState.set_location, width="100%"),
                ),
                rx.vstack(
                    rx.text("Existing Website (Leave blank if none)", weight="bold"),
                    rx.input(placeholder="e.g. https://mybusiness.co.za", value=UpTruState.website_input, on_change=UpTruState.set_website_input, width="100%"),
                ),
                width="100%",
            ),
            
            rx.button(
                "Run Discovery & Audit Pipeline",
                on_click=UpTruState.run_discovery,
                background_color="rgb(37, 99, 235)",
                color="white",
                size="3",
                width="100%",
                margin_top="10px",
            ),
            
            rx.divider(),
            
            # Output Results Section
            rx.heading("Execution Results & Commercial Action Plan", size="6"),
            rx.box(
                rx.vstack(
                    rx.text(f"Track Assigned: {UpTruState.output_track}", weight="bold", color="rgb(15, 23, 42)"),
                    rx.text(f"Audit / Preview Data: {UpTruState.audit_summary}"),
                    rx.text(UpTruState.meta_status, color="rgb(217, 119, 6)"),
                ),
                padding="20px",
                border_radius="8px",
                background_color="rgb(241, 245, 249)",
                width="100%",
            ),
            
            # ZAR Pricing Tiers Cards
            rx.heading("Tiered ZAR Commercial Packages", size="4"),
            rx.hstack(
                rx.box(rx.text(UpTruState.tier_1_info, weight="bold"), padding="15px", background_color="white", border="1px solid rgb(226, 232, 240)", border_radius="6px", width="33%"),
                rx.box(rx.text(UpTruState.tier_2_info, weight="bold"), padding="15px", background_color="white", border="1px solid rgb(226, 232, 240)", border_radius="6px", width="33%"),
                rx.box(rx.text(UpTruState.tier_3_info, weight="bold"), padding="15px", background_color="white", border="1px solid rgb(226, 232, 240)", border_radius="6px", width="33%"),
                width="100%",
            ),

            rx.button(
                "Download PDF Report",
                on_click=UpTruState.generate_pdf,
                background_color="#10B981",
                color="white",
                size="3",
                width="100%",
                margin_top="10px",
            ),
            rx.text(UpTruState.pdf_status, color="rgb(100, 116, 139)"),

            rx.hstack(
                rx.link("View Live Demo Site ↗", href=UpTruState.live_demo_url, is_external=True, color="#00D4FF"),
                rx.badge(UpTruState.demo_badge_text, color_scheme="amber"),
            ),

            rx.box(
                rx.heading("WhatsApp Outreach Draft", size="4"),
                rx.text("Hi Kasi Touch Auto Repairs, I noticed no website... Free audit: {link} Reply YES", size="2"),
                rx.hstack(
                    rx.badge("Sample offline - Demo", color_scheme="amber")
                ),
                padding="12px", border="1px solid rgba(16,185,129,0.2)", border_radius="8px"
            ),

            rx.box(
                rx.text("POPIA: Public business info only • Audit for owner's benefit • No scraping • Official APIs only", color="#94A3B8", size="1"),
                rx.text("AI-generated imagery is labeled in-console • Trust score from core/trust_engine", color="#94A3B8", size="1"),
                padding="12px", border_top="1px solid rgba(255,255,255,0.1)", width="100%"
            ),
            rx.text("© OpenStreetMap contributors, ODbL • Lead sources: docs/lead-sources.md • UpTru 2.0 • MIT • Uptrugime (Uptrugime.co.za) by Ntokozo Osborne Ntshingila", color="#64748B", size="1", align="center"),
            
            spacing="5",
            padding="40px",
            max_width="1000px",
            margin="0 auto",
        ),
    )

app = rx.App()
app.add_page(index, title="UpTru 2.0 - Autonomous B2B Commercial OS")
