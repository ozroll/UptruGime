"""Meta ad campaign engine for UpTru 2.0.

Builds localized, ZAR-budgeted Click-to-WhatsApp campaign strategies.
Deterministic local templates always run; when the shared Meta client
(muse-spark-1.3) is configured, AI-localized ad creative is attached too.
"""

import json
import re

try:
    from core.meta_client import MetaClient
    from core.site_builder import pick_theme
except ImportError:
    try:
        from .meta_client import MetaClient
        from .site_builder import pick_theme
    except ImportError:
        from meta_client import MetaClient
        from site_builder import pick_theme


class MetaAdCampaignEngine:
    def __init__(self, client=None):
        self.client = client if client is not None else MetaClient()

    def generate_campaign_strategy(self, lead_data, monthly_budget_zar=500):
        """Build a campaign plan. Baseline keys always present; AI keys additive."""
        result = self._local_strategy(lead_data, monthly_budget_zar)
        result["ai_model"] = self.client.model
        result["ai_powered"] = False
        result["ai_creative"] = None
        if self.client.is_configured:
            try:
                raw = self.client.generate_text(
                    self._build_prompt(lead_data, monthly_budget_zar)
                )
                result["ai_creative"] = self._parse_creative(raw)
                result["ai_powered"] = True
            except Exception:
                pass
        return result

    def _build_prompt(self, lead_data, monthly_budget_zar):
        business_name = lead_data.get("name", "Local Business")
        category = lead_data.get("category", "Services")
        location = lead_data.get("location", "Gauteng")
        services = ", ".join(
            title for title, _ in pick_theme(category)["services"])
        return (
            "Write localized ad creative for a Meta Click-to-WhatsApp campaign.\n"
            "Business: %s\nCategory: %s\nLocation: %s\n"
            "Services offered: %s\n"
            "Monthly budget: R %s ZAR\n\n"
            "Name at least one specific service from the list above so the ad "
            "is relevant to what this business actually does. Use a warm South "
            "African township tone with one greeting word (e.g. Sawubona), "
            "keep the headline under 60 characters, and end the primary text "
            "with a WhatsApp chat call-to-action.\n"
            "Reply with JSON only: {\"headline\": ..., \"primary_text\": ...}."
            % (business_name, category, location, services,
               monthly_budget_zar)
        )

    def _parse_creative(self, raw):
        data = None
        try:
            data = json.loads(raw)
        except Exception:
            match = re.search(r"\{.*\}", raw or "", re.DOTALL)
            if match:
                try:
                    data = json.loads(match.group(0))
                except Exception:
                    data = None
        if isinstance(data, dict) and data.get("headline") and data.get("primary_text"):
            return {"headline": data["headline"], "primary_text": data["primary_text"]}
        return {"raw": raw}

    def _local_strategy(self, lead_data, monthly_budget_zar):
        business_name = lead_data.get("name", "Local Business")
        category = lead_data.get("category", "Services")
        location = lead_data.get("location", "Gauteng")
        phone = lead_data.get("phone", "+27000000000")

        clean_phone = ''.join(filter(str.isdigit, phone))
        if not clean_phone.startswith("27"):
            clean_phone = "27" + clean_phone.lstrip("0")

        daily_budget = round(monthly_budget_zar / 30, 2)
        theme = pick_theme(category)
        offered = [title for title, _ in theme["services"]]
        primary, secondary = offered[0], offered[1]
        emoji = (theme.get("icons") or ["⭐"])[0]

        headline = "%s: %s in %s %s" % (
            business_name, primary, location, emoji)
        if len(headline) > 60:
            headline = headline[:57] + "..."
        primary_text = (
            "Looking for %s in %s? %s also offers %s. "
            "Message us on WhatsApp for a fast quote today!"
            % (primary.lower(), location, business_name, secondary.lower())
        )

        return {
            "campaign_name": f"UpTru_Growth_{business_name.replace(' ', '_')}",
            "objective": "OUTCOME_LEADS (Click-to-WhatsApp)",
            "targeting": {
                "geo_location": f"15km radius around {location}",
                "age": "18 - 55+",
                "placement": "Facebook Feeds, Instagram Feeds, WhatsApp Click-to-WhatsApp"
            },
            "budget": {
                "currency": "ZAR",
                "monthly_budget": f"R {monthly_budget_zar}",
                "estimated_daily_spend": f"R {daily_budget} / day"
            },
            "ad_creative": {
                "headline": headline,
                "primary_text": primary_text,
                "call_to_action": "SEND_WHATSAPP_MESSAGE",
                "whatsapp_destination": f"https://wa.me/{clean_phone}"
            }
        }
