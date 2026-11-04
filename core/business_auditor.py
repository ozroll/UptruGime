"""AI business auditor for UpTru 2.0.

Produces a digital-maturity audit with conversion loopholes for a lead.
Deterministic local heuristics always run; when the shared Meta client
(muse-spark-1.3) is configured, an LLM analysis is attached as well.
"""

try:
    from core.meta_client import MetaClient
except ImportError:
    try:
        from .meta_client import MetaClient
    except ImportError:
        from meta_client import MetaClient


class AIBusinessAuditor:
    def __init__(self, client=None):
        self.client = client if client is not None else MetaClient()

    def perform_deep_audit(self, lead_data):
        """Audit a lead. Baseline keys are always present; AI keys are additive."""
        result = self._local_audit(lead_data)
        result["ai_model"] = self.client.model
        result["ai_powered"] = False
        result["ai_analysis"] = None
        if self.client.is_configured:
            try:
                result["ai_analysis"] = self.client.generate_text(
                    self._build_prompt(lead_data)
                )
                result["ai_powered"] = True
            except Exception:
                pass
        return result

    def _build_prompt(self, lead_data):
        business_name = lead_data.get("name", "Target Business")
        category = lead_data.get("category", "Services")
        location = lead_data.get("location", "Gauteng, South Africa")
        has_website = lead_data.get("has_website", False)
        return (
            "Analyze the digital maturity, online presence, and conversion "
            "loopholes for this local business:\n"
            "Business: %s\nCategory: %s\nLocation: %s\nHas website: %s\n\n"
            "Provide 3 concrete conversion loopholes, an estimated monthly "
            "revenue leakage in ZAR, and a 30-day growth forecast."
            % (business_name, category, location, has_website)
        )

    def _local_audit(self, lead_data):
        business_name = lead_data.get("name", "Target Business")
        category = lead_data.get("category", "Services")
        has_website = lead_data.get("has_website", False)
        location = lead_data.get("location", "Gauteng, South Africa")

        loopholes = []
        recommendations = []
        automation_stack = []

        if has_website:
            loopholes.append("High mobile visitor drop-off due to lack of instant 24/7 WhatsApp messaging funnels.")
            loopholes.append("Reliance entirely on organic traffic; missing high-intent Meta Click-to-WhatsApp ad acquisition.")
            loopholes.append("No automated follow-up sequence for quote requests or booking inquiries.")
            recommendations.append("Launch targeted Meta (Facebook & Instagram) Click-to-WhatsApp Ads to capture active buyers.")
            recommendations.append("Embed an instant WhatsApp chat widget directly onto the website header.")
            automation_stack.append("Meta Ads Automated Lead Funnel")
            automation_stack.append("AI WhatsApp Booking & FAQ Responder")
            growth_forecast = "+40% increase in monthly inbound qualified leads within 30 days."
        else:
            loopholes.append("Zero digital footprint—100% of high-intent local search traffic is going directly to local competitors.")
            loopholes.append("No mobile-optimized portfolio or service showcase to build instant consumer trust.")
            recommendations.append("Deploy a lightning-fast, high-converting AI landing page immediately.")
            recommendations.append("Launch hyper-localized Meta geo-radius awareness ads targeting customers within a 15km radius.")
            automation_stack.append("Instant AI Landing Page Deployer")
            automation_stack.append("Meta Geo-Targeted Lead Gen Ads")
            growth_forecast = "Immediate online presence established; projected +50 new monthly client inquiries."

        return {
            "business_name": business_name,
            "category": category,
            "digital_status": "Website Active (Needs Conversion Optimization)" if has_website else "No Digital Footprint (Offline)",
            "loopholes_identified": loopholes,
            "strategic_recommendations": recommendations,
            "recommended_automations": automation_stack,
            "growth_prediction": growth_forecast,
            "compliance_notice": "Audited via public commercial directory data for B2B digital growth evaluation. POPIA compliant prospecting.",
            "pitch_hook": f"Sawubona! UpTru AI audited your digital presence in {location}. We identified {len(loopholes)} critical conversion bottlenecks losing you daily revenue."
        }
