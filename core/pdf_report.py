"""Pitch-deck PDF generator for UpTru 2.0 (no dependencies).

Builds a multi-page A4 PDF from a pipeline pack using only the standard
library: base-14 Helvetica text plus vector bar charts. All model numbers
are labeled as estimates, matching the console.
"""

import datetime

PAGE_W, PAGE_H = 595, 842
MARGIN = 52
CONTENT_W = PAGE_W - 2 * MARGIN
BOTTOM = 60

INK = (0.09, 0.13, 0.18)
DIM = (0.32, 0.38, 0.46)
AMBER = (0.85, 0.47, 0.04)
GREEN = (0.02, 0.60, 0.41)
RED = (0.86, 0.15, 0.15)
BLUE = (0.15, 0.39, 0.92)
TEAL = (0.05, 0.58, 0.53)
BAND = (0.95, 0.96, 0.98)

_CLEAN = {"—": "-", "–": "-", "·": "*", "▸": ">", "◈": "*",
          "✓": "yes", "✗": "no", "“": '"', "”": '"', "’": "'",
          "…": "...", "≤": "<=", "≥": ">="}


def _clean(text):
    out = []
    for ch in str(text or ""):
        if ch in _CLEAN:
            out.append(_CLEAN[ch])
        elif ord(ch) < 128 or 160 <= ord(ch) <= 255:
            out.append(ch)
    return "".join(out)


def _esc(text):
    return _clean(text).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap(text, size, max_width=CONTENT_W):
    max_chars = max(20, int(max_width / (size * 0.52)))
    words, lines, current = str(text or "").split(), [], ""
    for word in words:
        trial = (current + " " + word).strip()
        if len(trial) <= max_chars:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word[:max_chars]
    if current:
        lines.append(current)
    return lines or [""]


class _Doc:
    def __init__(self):
        self.pages = [[]]
        self.y = PAGE_H - MARGIN

    def _ops(self):
        return self.pages[-1]

    def ensure(self, height):
        if self.y - height < BOTTOM:
            self.pages.append([])
            self.y = PAGE_H - MARGIN

    @staticmethod
    def _color(rgb):
        return "%.3f %.3f %.3f rg" % rgb

    def text(self, x, y, s, size, font="F1", color=INK):
        self._ops().append("BT /%s %d Tf %s 1 0 0 1 %.1f %.1f Tm (%s) Tj ET"
                           % (font, size, self._color(color), x, y, _esc(s)))

    def para(self, s, size=10, gap=13, color=INK, bold=False):
        for line in _wrap(s, size):
            self.ensure(gap)
            self.text(MARGIN, self.y, line, size,
                      "F2" if bold else "F1", color)
            self.y -= gap

    def title(self, s, size=22):
        self.ensure(size + 10)
        self.text(MARGIN, self.y, s, size, "F2")
        self.y -= size + 6

    def heading(self, s, color=AMBER):
        self.ensure(30)
        self.y -= 6
        self._ops().append("%s %.1f %.1f %d 3 re f"
                           % (self._color(color), MARGIN, self.y + 2, CONTENT_W))
        self.y -= 8
        self.text(MARGIN, self.y, s, 13, "F2", INK)
        self.y -= 20

    def bullets(self, items, bullet="*", color=INK):
        for item in items:
            lines = _wrap(item, 10, CONTENT_W - 16)
            self.ensure(13)
            self.text(MARGIN, self.y, bullet, 10, "F2", color)
            self.text(MARGIN + 16, self.y, lines[0], 10, "F1", INK)
            self.y -= 13
            for extra in lines[1:]:
                self.ensure(13)
                self.text(MARGIN + 16, self.y, extra, 10, "F1", INK)
                self.y -= 13
        self.y -= 4

    def bars(self, rows):
        """rows: [(label, value_text, fraction_0_1, color)]."""
        for label, value, frac, color in rows:
            self.ensure(30)
            self.text(MARGIN, self.y, label, 9, "F1", DIM)
            self.text(MARGIN + CONTENT_W - 130, self.y, value, 9, "F2", INK)
            self.y -= 6
            width = max(4, CONTENT_W * min(1.0, max(0.0, frac)))
            self._ops().append("%s %.1f %.1f %d 9 re f"
                               % (self._color((0.89, 0.91, 0.94)),
                                  MARGIN, self.y - 9, CONTENT_W))
            self._ops().append("%s %.1f %.1f %.1f 9 re f"
                               % (self._color(color), MARGIN, self.y - 9, width))
            self.y -= 16

    def band(self, s):
        self.ensure(30)
        self._ops().append("%s %.1f %.1f %d 20 re f"
                           % (self._color(BAND), MARGIN, self.y - 20, CONTENT_W))
        self.text(MARGIN + 10, self.y - 15, s, 10, "F2", INK)
        self.y -= 28

    def finish(self):
        for i, ops in enumerate(self.pages, 1):
            ops.append("BT /F1 8 Tf %s 1 0 0 1 %.1f 34 Tm "
                       "(UpTru 2.0 Growth Pitch * page %d) Tj ET"
                       % (self._color(DIM), MARGIN, i))
        out, offsets = [b"%PDF-1.4\n"], []
        n_pages = len(self.pages)
        # Object layout: 1=Helvetica, 2=Pages, 3..=contents, then page
        # objects, then Helvetica-Bold, then Catalog (last).
        objs = []
        objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
        objs.append(b"<< /Type /Pages /Kids [%s] /Count %d >>"
                    % (" ".join("%d 0 R" % (4 + n_pages + i)
                                for i in range(n_pages)).encode(), n_pages))
        for ops in self.pages:
            stream = "\n".join(ops).encode("latin-1", "replace")
            objs.append(b"<< /Length %d >>\nstream\n" % len(stream)
                        + stream + b"\nendstream")
        for idx in range(n_pages):
            objs.append(("<< /Type /Page /Parent 2 0 R "
                         "/MediaBox [0 0 595 842] /Resources << /Font << "
                         "/F1 1 0 R /F2 %d 0 R >> >> /Contents %d 0 R >>"
                         % (3 + 2 * n_pages, 3 + idx)).encode())
        objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")
        objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
        for num, body in enumerate(objs, 1):
            offsets.append(sum(len(x) for x in out))
            out.append(b"%d 0 obj\n" % num + body + b"\nendobj\n")
        xref_at = sum(len(x) for x in out)
        out.append(b"xref\n0 %d\n" % (len(objs) + 1))
        out.append(b"0000000000 65535 f \n")
        for off in offsets:
            out.append(b"%010d 00000 n \n" % off)
        out.append(b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF"
                   % (len(objs) + 1, len(objs), xref_at))
        return b"".join(out)


def _num(value):
    try:
        return "%s" % f"{float(value):,.0f}".replace(",", " ")
    except (TypeError, ValueError):
        return "0"


def build_pitch_pdf(pack):
    """Render a pipeline pack dict to PDF bytes. Never raises on gaps."""
    pack = pack or {}
    lead = pack.get("lead", {})
    routing = pack.get("routing", {})
    audit = pack.get("audit", {})
    campaign = pack.get("campaign", {})
    reach = pack.get("reach", {})
    trust = pack.get("trust", {})
    outreach = pack.get("outreach", {})
    creative = campaign.get("ad_creative", {})
    name = lead.get("name", "Local Business")
    doc = _Doc()
    today = datetime.date.today().isoformat()

    doc.text(MARGIN, doc.y, "UPTRU 2.0 * GROWTH PITCH", 11, "F2", AMBER)
    doc.y -= 26
    doc.title(name)
    doc.para("%s * %s * %s" % (lead.get("category", "Services"),
                               lead.get("location", "Gauteng"),
                               routing.get("track_assigned",
                                           "Track A").split("(")[0].strip()),
             size=11, color=DIM)
    doc.para("Prepared %s  |  Contact: %s" % (today, lead.get("phone", "-")),
             size=10, color=DIM)
    doc.band("Trust %s/100 (%s)  |  Pitch: %s"
             % (trust.get("trust_score", "-"), trust.get("risk_level", "-"),
                audit.get("pitch_hook", "")[:90]))

    doc.heading("Executive summary", AMBER)
    doc.para(audit.get("growth_prediction", ""))
    doc.para("Priority: %s — %s" % (lead.get("priority", "medium"),
                                    lead.get("priority_reason", "")))

    doc.heading("Business audit", RED)
    doc.para("Loopholes found:", bold=True)
    doc.bullets(audit.get("loopholes_identified", []) or ["None recorded."],
                bullet="-", color=RED)
    doc.para("Recommendations:", bold=True)
    doc.bullets(audit.get("strategic_recommendations", []) or ["None recorded."],
                bullet="+", color=GREEN)
    doc.para("Recommended automations:", bold=True)
    doc.bullets(audit.get("recommended_automations", []) or ["None recorded."],
                bullet=">", color=BLUE)

    doc.heading("Meta campaign", BLUE)
    doc.para("Headline: %s" % creative.get("headline", ""), bold=True)
    doc.para(creative.get("primary_text", ""))
    targeting = campaign.get("targeting", {})
    budget = campaign.get("budget", {})
    doc.para("Targeting: %s | %s | %s"
             % (targeting.get("geo_location", ""), targeting.get("age", ""),
                targeting.get("placement", "")), color=DIM)
    doc.para("Budget: R %s / month (%s)" % (reach.get("monthly_budget_zar", ""),
                                            budget.get("estimated_daily_spend", "")))

    doc.heading("Projected reach (model estimates)", GREEN)
    r_mid = (float(reach.get("reach_low") or 0)
             + float(reach.get("reach_high") or 0)) / 2
    c_mid = (float(reach.get("whatsapp_chats_low") or 0)
             + float(reach.get("whatsapp_chats_high") or 0)) / 2
    doc.bars([
        ("People reached", "%s - %s" % (_num(reach.get("reach_low")),
                                        _num(reach.get("reach_high"))),
         1.0, BLUE),
        ("WhatsApp chats", "%s - %s" % (_num(reach.get("whatsapp_chats_low")),
                                        _num(reach.get("whatsapp_chats_high"))),
         (c_mid / r_mid) * 8 if r_mid else 0.05, GREEN),
        ("Est. bookings (25% close)", _num(c_mid * 0.25),
         (c_mid * 0.25 / r_mid) * 8 if r_mid else 0.03, AMBER),
    ])
    for step in reach.get("ladder", [])[:3]:
        doc.bars([("R %s / month" % _num(step.get("budget")),
                   "%s - %s" % (_num(step.get("reach_low")),
                                _num(step.get("reach_high"))),
                   0.3 + 0.35 * reach.get("ladder", []).index(step)
                   if reach.get("ladder") else 0.5, TEAL)])
    doc.para(reach.get("note", ""), color=DIM)

    doc.heading("Outreach pack", TEAL)
    doc.para("WhatsApp (%s):" % outreach.get("target_phone", ""), bold=True)
    doc.para((outreach.get("whatsapp_message", "") or "")[:900])
    email = outreach.get("email", {})
    doc.para("Email subject: %s" % email.get("subject", ""), bold=True)

    doc.heading("Packages (ZAR)", AMBER)
    for key in ("tier_1_website_only", "tier_2_website_and_ads",
                "tier_3_full_enterprise_loop"):
        tier = routing.get("zar_pricing_tiers", {}).get(key, {})
        if tier:
            doc.para("%s — R %s" % (tier.get("name", key),
                                    _num(tier.get("price_zar"))), bold=True)
            doc.bullets(tier.get("features", [])[:4], bullet="*")

    doc.heading("Trust & hardening", DIM)
    for finding in (trust.get("findings") or [])[:8]:
        doc.para("- %s [%s]: %s" % (finding.get("code"),
                                    finding.get("severity"),
                                    finding.get("detail", "")), size=9)
    doc.para(audit.get("compliance_notice", ""), color=DIM)
    return doc.finish()
