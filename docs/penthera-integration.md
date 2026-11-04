# Penthera integration (hackathon-safe)

UpTru treats Penthera as an attributed upstream dependency, not vendored code.

## What is upstream vs original

- Upstream (MIT, owned by danoszz): `penthera` CLI installed via npm.
  UpTru never copies its source into this repo.
- Original (owned by UpTru): `core/penthera_adapter.py` subprocess wrapper,
  finding normalization, `core/trust_engine.py` score fusion, SMB/ZAR
  recommendations, POPIA/WhatsApp hardening notes, Meta AI summary prompt,
  `/api/trust-audit` endpoint, and tests.

## Install (optional)

Penthera needs Node.js >= 22:

```powershell
node --version
npx --yes penthera --version
```

UpTru works without it. When Penthera is missing or disabled, trust audits
fall back to the first-party `CyberDefenseAuditor` with
`penthera_status=unavailable:*`.

## Configure

See `.env.example`:

- `UPTRU_PENTHERA_ENABLED=1` — set to `0` to disable the external scan
- `UPTRU_PENTHERA_CMD` — override CLI, e.g. `penthera` when globally installed
- `UPTRU_PENTHERA_TIMEOUT` — per-scan timeout in seconds (default 120)

## Use

```python
from core.trust_engine import UpTruTrustEngine

report = UpTruTrustEngine().audit_deployed_site("zemed_fresh_bakery")
print(report["trust_score"], report["risk_level"], report["penthera_status"])
```

API:

```powershell
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/trust-audit `
  -ContentType "application/json" `
  -Body '{"site_slug":"zemed_fresh_bakery"}'
```

## Hackathon disclosure (paste into submission)

> UpTru 2.0 integrates Penthera (MIT, danoszz) as an optional external scanner
> via its published CLI. All UpTru scoring, fusion, SMB recommendations, and UI
> are original. Upstream attribution is in THIRD_PARTY_NOTICES.md.
