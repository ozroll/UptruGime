"""UpTru trust engine (UpTru-owned).

Combines UpTru's first-party HTML audit (CyberDefenseAuditor) with optional
findings from the upstream Penthera CLI into one SMB-focused trust report.

Original UpTru contribution: score fusion, deduplication, plain-language
SMB recommendations, ZAR revenue-risk framing, POPIA/WhatsApp hardening
notes, and the Meta AI summary prompt. Penthera remains an attributed
upstream dependency; see THIRD_PARTY_NOTICES.md.
"""

import os

try:
    from core.cyber_defense import CyberDefenseAuditor, RECOMMENDATIONS
    from core.meta_client import MetaClient
    from core import penthera_adapter
except ImportError:
    from .cyber_defense import CyberDefenseAuditor, RECOMMENDATIONS
    from .meta_client import MetaClient
    from . import penthera_adapter

PENTHERA_RECOMMENDATIONS = {
    "secret": "Rotate any exposed secret/key immediately, remove it from the repo and generated site, and re-deploy.",
    "leak": "Rotate any exposed secret/key immediately, remove it from the repo and generated site, and re-deploy.",
    "injection": "Treat this input as untrusted: encode output, validate input server-side, and avoid inline handlers.",
    "xss": "Treat this input as untrusted: encode output, validate input server-side, and avoid inline handlers.",
    "header": "Enable standard security headers (HTTPS, HSTS, content-type checks) on the deployed site.",
    "https": "Serve the whole site over HTTPS and fix insecure references before sharing a quote link.",
    "depend": "Update the flagged dependency to a patched release and regenerate the client site.",
    "package": "Update the flagged dependency to a patched release and regenerate the client site.",
    "malware": "Quarantine this dependency: remove it, reinstall from a trusted source, and re-scan.",
}

SMB_HARDENING_NOTE = (
    "SMB next step: fix high-severity items before sending the payment link; "
    "share the trust score in the WhatsApp quote to justify Tier 1 pricing."
)


def _risk_level(score):
    if score >= 80:
        return "Low"
    if score >= 50:
        return "Medium"
    if score >= 20:
        return "High"
    return "Critical"


def _penthera_recommendation(code, detail):
    blob = ("%s %s" % (code, detail)).lower()
    for key, text in PENTHERA_RECOMMENDATIONS.items():
        if key in blob:
            return text
    return (
        "Review the flagged file:line evidence, fix or remove the pattern, "
        "and re-run the UpTru trust audit."
    )


class UpTruTrustEngine:
    """Fuse local + optional upstream findings into one trust report."""

    def __init__(self, client=None, auditor=None, penthera_enabled=None,
                 ai_enabled=True):
        self.client = client if client is not None else MetaClient()
        self.ai_enabled = ai_enabled
        self.auditor = (
            auditor if auditor is not None
            else CyberDefenseAuditor(client=self.client, ai_enabled=ai_enabled)
        )
        if penthera_enabled is None:
            self.penthera_enabled = penthera_adapter.is_enabled()
        else:
            self.penthera_enabled = bool(penthera_enabled)

    def audit_html(self, html_content, business_name="Local Business",
                   source="inline"):
        """Audit inline HTML with the first-party scanner (no Node needed)."""
        local = self.auditor.audit_asset(
            html_content, source=source, business_name=business_name
        )
        return self._fuse(local, [], business_name, penthera_status="skipped-inline")

    def audit_path(self, path, business_name="Local Business"):
        """Audit a file or deployed-site folder with local + Penthera scans."""
        if not os.path.exists(path):
            raise FileNotFoundError("No such asset to audit: %s" % path)
        if os.path.isdir(path):
            index = os.path.join(path, "index.html")
            if os.path.exists(index):
                local = self.auditor.audit_file(index, business_name=business_name)
            else:
                local = self.auditor.audit_asset(
                    "", source=path, business_name=business_name
                )
        else:
            local = self.auditor.audit_file(path, business_name=business_name)

        external = []
        status = "disabled"
        if self.penthera_enabled:
            try:
                report = penthera_adapter.scan_path(path)
            except FileNotFoundError:
                raise
            except Exception as exc:  # never fail the UpTru audit on tool errors
                report = {"available": False, "findings": [],
                          "error": str(exc)[:300]}
            external = report.get("findings", [])
            if report.get("available"):
                status = "ok:%d" % len(external)
            else:
                status = "unavailable:%s" % (report.get("error") or "unknown")[:200]
        return self._fuse(local, external, business_name, penthera_status=status)

    def audit_deployed_site(self, site_slug, output_dir="generated_sites",
                            business_name=None):
        name = business_name or site_slug.replace("_", " ").title()
        return self.audit_path(
            os.path.join(output_dir, site_slug), business_name=name
        )

    def _fuse(self, local, external, business_name, penthera_status):
        seen = set()
        findings = []
        for item in list(local.get("findings", [])) + list(external or []):
            key = (item.get("code"), item.get("detail"))
            if key in seen:
                continue
            seen.add(key)
            merged = dict(item)
            merged.setdefault("engine", "uptru")
            findings.append(merged)

        score = max(0, 100 - sum(int(f.get("deduction", 0)) for f in findings))
        recommendations = []
        for item in findings:
            if item.get("engine") == penthera_adapter.ENGINE_NAME:
                recommendations.append(_penthera_recommendation(
                    item.get("code", ""), item.get("detail", "")))
            else:
                recommendations.append(
                    RECOMMENDATIONS.get(item.get("code"),
                                        "Review and remediate this finding.")
                )
        if findings:
            recommendations.append(SMB_HARDENING_NOTE)

        result = {
            "business_name": business_name,
            "source": local.get("source"),
            "trust_score": score,
            "risk_level": _risk_level(score),
            "findings": findings,
            "recommendations": recommendations,
            "local_findings": len(local.get("findings", [])),
            "penthera_findings": len(external or []),
            "penthera_status": penthera_status,
            "engines": ["uptru-cyber-defense"] + (
                [penthera_adapter.ENGINE_NAME] if external else []
            ),
            "ai_model": self.client.model,
            "ai_powered": False,
            "ai_analysis": None,
        }
        if self.ai_enabled and self.client.is_configured:
            try:
                result["ai_analysis"] = self.client.generate_text(
                    self._build_prompt(business_name, findings, score)
                )
                result["ai_powered"] = True
            except Exception:
                pass
        return result

    def _build_prompt(self, business_name, findings, score):
        if findings:
            summary = "; ".join(
                "%s/%s" % (f.get("code"), f.get("severity")) for f in findings[:12]
            )
        else:
            summary = "no issues found"
        return (
            "You are UpTru's SMB trust advisor for South African micro-businesses. "
            "Business: %s. Trust score: %d/100. Findings: %s. "
            "Give a 2-sentence WhatsApp-ready verdict, then up to 3 concrete fixes "
            "ordered by revenue risk, mentioning POPIA-safe data handling and "
            "secure payment links where relevant."
            % (business_name, score, summary)
        )
