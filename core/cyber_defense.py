"""Cyber defense auditor for UpTru 2.0.

Scans deployed site assets (HTML) for phishing indicators and security
issues, producing a trust score plus an optional LLM review via the
shared Meta client (muse-spark-1.3).
"""

import os
import re

try:
    from core.meta_client import MetaClient
except ImportError:
    try:
        from .meta_client import MetaClient
    except ImportError:
        from meta_client import MetaClient

try:
    import bs4
except ImportError:
    bs4 = None

LURE_PHRASES = (
    "verify your account",
    "confirm your account",
    "validate your account",
    "confirm your identity",
    "account suspended",
    "account locked",
    "unusual activity",
    "claim your prize",
    "you have won",
    "click here to claim",
)

RECOMMENDATIONS = {
    "external_form_action": "Point form actions at first-party or vetted endpoints; never post visitor data to unknown external URLs.",
    "insecure_credential_capture": "Never collect passwords on pages served over plain HTTP; serve the whole site over HTTPS.",
    "password_field_present": "Password fields must only appear on HTTPS pages with a clear first-party privacy notice.",
    "phishing_lure_language": "Remove urgency/account-threat phrasing; legitimate business sites never pressure visitors this way.",
    "insecure_external_resources": "Load all scripts, styles, and images over HTTPS to prevent tampering.",
    "javascript_urls": "Remove javascript: URLs; use plain links or buttons instead.",
    "inline_event_handlers": "Move inline event handlers into vetted script files to reduce injection risk.",
}


class CyberDefenseAuditor:
    def __init__(self, client=None, ai_enabled=True):
        self.client = client if client is not None else MetaClient()
        self.ai_enabled = ai_enabled

    def audit_asset(self, html_content, source="inline", business_name="Local Business"):
        """Audit one HTML asset. Returns score, findings, and optional AI review."""
        html = html_content or ""
        findings = self._static_scan(html)
        score = max(0, 100 - sum(f["deduction"] for f in findings))
        result = {
            "source": source,
            "business_name": business_name,
            "trust_score": score,
            "risk_level": self._risk_level(score),
            "findings": findings,
            "recommendations": [RECOMMENDATIONS[f["code"]] for f in findings],
            "ai_model": self.client.model,
            "ai_powered": False,
            "ai_analysis": None,
        }
        if self.ai_enabled and self.client.is_configured:
            try:
                result["ai_analysis"] = self.client.generate_text(
                    self._build_prompt(html, findings, business_name)
                )
                result["ai_powered"] = True
            except Exception:
                pass
        return result

    def audit_file(self, path, business_name="Local Business"):
        """Audit an HTML file on disk. Raises FileNotFoundError when missing."""
        if not os.path.exists(path):
            raise FileNotFoundError("No such asset to audit: %s" % path)
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return self.audit_asset(f.read(), source=path, business_name=business_name)

    def audit_deployed_site(self, site_slug, output_dir="generated_sites", business_name=None):
        """Audit a deployed site folder produced by SiteDeployer."""
        name = business_name or site_slug.replace("_", " ").title()
        path = os.path.join(output_dir, site_slug, "index.html")
        return self.audit_file(path, business_name=name)

    def _risk_level(self, score):
        if score >= 80:
            return "Low"
        if score >= 50:
            return "Medium"
        if score >= 20:
            return "High"
        return "Critical"

    def _static_scan(self, html):
        if bs4 is not None:
            return self._scan_with_bs4(html)
        return self._scan_with_regex(html)

    def _scan_with_bs4(self, html):
        soup = bs4.BeautifulSoup(html, "html.parser")
        findings = []
        text = soup.get_text(" ", strip=True).lower()

        for form in soup.find_all("form"):
            action = (form.get("action") or "").strip().lower()
            if action.startswith(("http://", "https://")):
                findings.append(self._finding(
                    "external_form_action", "high", 25,
                    "Form posts visitor data to external URL: %s" % form.get("action")))
                break

        has_password = any(
            (tag.get("type") or "").lower() == "password"
            for tag in soup.find_all("input"))
        insecure_refs = [
            tag.get("src") or tag.get("href")
            for tag in soup.find_all(src=re.compile(r"^http://"))
        ] + [
            tag.get("href")
            for tag in soup.find_all(href=re.compile(r"^http://"))
        ]
        if has_password and insecure_refs:
            findings.append(self._finding(
                "insecure_credential_capture", "high", 25,
                "Password field on a page loading resources over plain HTTP."))
        elif has_password:
            findings.append(self._finding(
                "password_field_present", "medium", 10,
                "Password field present; confirm the page is served over HTTPS."))

        hits = [p for p in LURE_PHRASES if p in text]
        if hits:
            findings.append(self._finding(
                "phishing_lure_language", "medium", 10,
                "Phishing-style phrasing detected: %s." % ", ".join(hits)))

        if insecure_refs:
            findings.append(self._finding(
                "insecure_external_resources", "medium", 10,
                "%d resource(s) loaded over plain HTTP." % len(insecure_refs)))

        js_urls = [a.get("href") for a in soup.find_all(href=re.compile(r"^javascript:", re.I))]
        if js_urls:
            findings.append(self._finding(
                "javascript_urls", "low", 5,
                "%d javascript: URL(s) detected." % len(js_urls)))

        handlers = sum(
            1 for tag in soup.find_all(True)
            for attr in tag.attrs if attr.lower().startswith("on"))
        if handlers:
            findings.append(self._finding(
                "inline_event_handlers", "low", 5,
                "%d inline event handler(s) detected." % handlers))
        return findings

    def _scan_with_regex(self, html):
        lowered = re.sub(r"<!--.*?-->", "", html, flags=re.DOTALL).lower()
        findings = []

        for match in re.finditer(r"<form\b[^>]*\baction\s*=\s*[\"']([^\"']+)", lowered):
            action = match.group(1)
            if action.startswith(("http://", "https://")):
                findings.append(self._finding(
                    "external_form_action", "high", 25,
                    "Form posts visitor data to external URL: %s." % action))
                break

        has_password = re.search(r"<input\b[^>]*\btype\s*=\s*[\"']password[\"']", lowered)
        insecure_refs = re.findall(r"\b(?:src|href)\s*=\s*[\"']http://[^\"']+", lowered)
        if has_password and insecure_refs:
            findings.append(self._finding(
                "insecure_credential_capture", "high", 25,
                "Password field on a page loading resources over plain HTTP."))
        elif has_password:
            findings.append(self._finding(
                "password_field_present", "medium", 10,
                "Password field present; confirm the page is served over HTTPS."))

        text = re.sub(r"<[^>]+>", " ", lowered)
        hits = [p for p in LURE_PHRASES if p in text]
        if hits:
            findings.append(self._finding(
                "phishing_lure_language", "medium", 10,
                "Phishing-style phrasing detected: %s." % ", ".join(hits)))

        if insecure_refs:
            findings.append(self._finding(
                "insecure_external_resources", "medium", 10,
                "%d resource(s) loaded over plain HTTP." % len(insecure_refs)))

        js_urls = re.findall(r"\bhref\s*=\s*[\"']javascript:", lowered)
        if js_urls:
            findings.append(self._finding(
                "javascript_urls", "low", 5,
                "%d javascript: URL(s) detected." % len(js_urls)))

        handlers = re.findall(r"\son\w+\s*=", lowered)
        if handlers:
            findings.append(self._finding(
                "inline_event_handlers", "low", 5,
                "%d inline event handler(s) detected." % len(handlers)))
        return findings

    def _finding(self, code, severity, deduction, detail):
        return {"code": code, "severity": severity,
                "deduction": deduction, "detail": detail}

    def _build_prompt(self, html, findings, business_name):
        if findings:
            summary = "; ".join("%s (%s)" % (f["code"], f["severity"]) for f in findings)
        else:
            summary = "no issues found by static scan"
        return (
            "Review this business website for phishing indicators and "
            "security trust issues.\nBusiness: %s\nStatic findings: %s\n\n"
            "Page excerpt:\n%s\n\nGive a one-paragraph phishing verdict "
            "followed by up to 3 concrete hardening steps."
            % (business_name, summary, html[:1500])
        )


if __name__ == "__main__":
    sample = ("<html><head><title>Demo</title></head><body>"
              "<h1>Welcome</h1></body></html>")
    report = CyberDefenseAuditor().audit_asset(sample, business_name="Demo")
    print("trust_score:", report["trust_score"], "| risk:", report["risk_level"])
    print("ai_powered:", report["ai_powered"], "| model:", report["ai_model"])
