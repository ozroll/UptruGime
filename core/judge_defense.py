"""Winning responses to the 3 judge traps for UpTru 2.0.

Structured data module: each trap pairs the skeptical question with a
winning response, talking points, and proof. tailor_response() can
adapt a response to a specific judge via the shared Meta client.
"""

try:
    from core.meta_client import MetaClient
except ImportError:
    try:
        from .meta_client import MetaClient
    except ImportError:
        from meta_client import MetaClient

JUDGE_TRAPS = (
    {
        "id": "low_cac",
        "title": "Low CAC via product-led viral previews",
        "trap": "Customer acquisition in township markets will be too expensive.",
        "response": (
            "Our previews ARE the acquisition channel. Before asking for a "
            "cent, UpTru delivers a finished, branded website preview for the "
            "merchant's own business over WhatsApp — something they immediately "
            "forward to family, staff, and other shop owners. Every preview is "
            "a viral sales asset carrying our branding, so merchants recruit "
            "merchants at near-zero marginal cost: compute per preview is "
            "cents, distribution is free forwarding, and we only spend human "
            "effort on warm leads who already love the product."
        ),
        "talking_points": (
            "Free personalized preview delivered before any sales conversation.",
            "WhatsApp-forwardable demos turn each merchant into a distributor.",
            "Land with a free preview, expand into ads, bookings, and payments.",
        ),
        "proof": "Track preview-to-pilot conversion and cost-per-preview compute; both beat paid acquisition by an order of magnitude.",
    },
    {
        "id": "copycat_moat",
        "title": "Local vertical integration moat against copycats",
        "trap": "Anyone can copy this with a single API call.",
        "response": (
            "A copycat can clone one step, not the loop. UpTru's moat is "
            "vertical integration across the whole local funnel: lead "
            "discovery, deployed sites, Meta ads, WhatsApp conversations, "
            "reviews, and payments feeding each other in one system. Each "
            "deployment deepens merchant relationships and local performance "
            "data that an API wrapper cannot replicate — and our POPIA-clean "
            "reputation with real township businesses is earned one delivered "
            "site at a time."
        ),
        "talking_points": (
            "One integrated loop: discover, deploy, advertise, chat, review, collect.",
            "Local performance data compounds with every deployment.",
            "Merchant trust and relationships are not clonable via API.",
        ),
        "proof": "Retention and expansion revenue per merchant cohort; copycats would restart at zero trust and zero data.",
    },
    {
        "id": "audit_accuracy",
        "title": "Human-in-the-loop validation for AI audit accuracy",
        "trap": "AI audits hallucinate and will embarrass you in front of clients.",
        "response": (
            "The AI never works unsupervised. Every audit starts from a "
            "deterministic rule-based baseline that always runs, the model "
            "only adds additive insights on top, and a human approves the "
            "final brief before any merchant sees it. Audits cite observable "
            "facts from public directory data — never invented metrics — and "
            "our POPIA-compliant prospecting keeps every claim defensible."
        ),
        "talking_points": (
            "Deterministic baseline always runs; AI output is strictly additive.",
            "Human approval gates every merchant-facing brief.",
            "Claims cite observable public data, never invented metrics.",
        ),
        "proof": "Baseline-vs-AI diff logs plus approval records make every audit reproducible and auditable.",
    },
)


def list_traps():
    """Return the trap ids in presentation order."""
    return [trap["id"] for trap in JUDGE_TRAPS]


def get_trap(trap_id):
    """Return the structured record for a trap. Raises KeyError when unknown."""
    for trap in JUDGE_TRAPS:
        if trap["id"] == trap_id:
            return trap
    raise KeyError("Unknown judge trap: %s (see list_traps())" % trap_id)


def get_response(trap_id):
    """Return the canonical winning response for a trap."""
    return get_trap(trap_id)["response"]


def tailor_response(trap_id, context="", client=None):
    """Adapt a response to a judge/context via the model; else canonical text."""
    trap = get_trap(trap_id)
    client = client if client is not None else MetaClient()
    if client.is_configured:
        try:
            return client.generate_text(
                "Adapt this hackathon judge defense to the context below. "
                "Keep it under 120 words, confident and specific.\n"
                "Defense (%s): %s\nContext: %s"
                % (trap["title"], trap["response"], context)
            )
        except Exception:
            pass
    return trap["response"]


if __name__ == "__main__":
    for trap_id in list_traps():
        trap = get_trap(trap_id)
        print("=== %s ===" % trap["title"])
        print("Trap: %s" % trap["trap"])
        print(trap["response"])
        print()
