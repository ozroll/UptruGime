# UpTru 2.0 — Autonomous AI Growth Agency

UpTru finds local businesses with no (or weak) online presence, verifies them
as reachable leads, and auto-builds the full pitch: a working website, Meta ad
mockups, projected reach, WhatsApp/email outreach with word-for-word scripts,
a trust audit, a tier quotation, and a downloadable PDF report.

**Company:** Uptrugime — Uptrugime.co.za — by **Ntokozo Osborne Ntshingila**,
IT student at Vaal University of Technology. Born in Daveyton to bring AI
within reach of under-exposed township businesses across Southern Africa;
works anywhere in the world on open map data.

**Hackathon track: Build for Your World** — Meta's models (Muse Spark for
reasoning/copy, Muse Image for creative, Muse Voice Transcribe for voice
memos) applied to township small-business growth, a problem we know
firsthand.

## Demo in 60 seconds

```powershell
# 1. Environment (Windows PowerShell, from this folder)
.venv\Scripts\python.exe -m unittest discover -s tests   # 215 tests, seconds

# 2. Start the Growth Console
.\.venv\Scripts\python.exe server.py                     # or: python server.py
```

Open **http://127.0.0.1:8000/** and keep the terminal window open.

1. **Lead Radar** — set location `Daveyton`, radius `15 km`, run the scan.
   Every result is a verified, reachable lead with a source chip.
2. **Pitch Deck** — pick a lead, generate the pack: website preview, vibrant
   ad mockup, reach bars, outreach drafts + call/WhatsApp script, audit,
   packages, PDF download.
3. **Voice-to-Lead** — play the bundled sample memo, see the transcript turn
   into a lead, add it to the radar.
4. **Grow** — create a booking, confirm it, send a review link, test the
   WhatsApp auto-reply, or ask the judge a hard question.
5. **Client intake** (Grow panel, section 10) — fill the form as the business
   owner and get an instant tier quotation.

No API keys needed: the console is fully functional offline with local
heuristics. Keys unlock AI copy/imagery (Meta), public site links (Netlify),
live checkouts (PayFast sandbox / Yoco test), and deep scans (Penthera) —
see `.env.example`. Prefer the neon view? Open
**http://127.0.0.1:8000/dashboard** instead.

## How to use (operator guide)

**Find clients.** Run a radar scan for any town. Chains, franchises, public
institutions, and unreachable listings are filtered out automatically (the
API reports `hidden_chains`, `hidden_institutions`, `hidden_unreachable`).
Each lead shows its channel: `WA ✓` (WhatsApp-ready mobile) or `CALL ONLY`
(landline), plus website status — dead sites are flagged `MOVED?` so you can
pitch businesses that may have relocated.

**Pitch them.** Open the pitch: show the website preview and ad mockup on
your phone, read the outreach script in English or isiZulu (the console picks
the working channel and writes the script for you), then hand over the PDF.

**Close them.** The interested owner fills the intake form (services, budget,
notes) and instantly receives a tier quotation with a 24-hour deployment
promise. Create the booking in the Grow panel; payment runs through the
PayFast sandbox (test money only) or a Yoco test checkout.

**Grow them.** Confirm bookings over WhatsApp, collect Google reviews with
one link, and let the auto-reply bot answer "how much?" while you sleep.

## What was built

`core/` pipeline modules (all original, all offline-capable):

- `orchestrator` — discovery + Track A/B routing + ZAR tier pricing
- `lead_verifier` — reachability, chain/institution filters, mobile-vs-
  landline detection, email validation, moved-site hints
- `scraper` — local lead store (load, add, search)
- `osm_adapter` — free live OSM search (Nominatim + 4 Overpass mirrors,
  24h cache, honest offline labels)
- `business_auditor` — local SEO audit baseline + optional Meta AI analysis
- `ad_generator` — service-specific Meta ad copy + AI photo hook
- `site_builder` — category-aware landing pages with vibrant offline heroes
- `deployer` / `validator` / `netlify_adapter` — local deploy, HTML checks,
  optional public links (watermarked demos)
- `whatsapp_dispatcher` — mobile-gated wa.me outreach links + drafts
- `whatsapp_bot` — keyword auto-replies, review requests, templates
- `contact_script` — per-lead channel pick + EN/ZU scripts + talking points
- `intake` — client form validation, tier mapping, local quotation store
- `payments_dispatch` — PayFast sandbox links + Yoco payloads + bookings
- `voice_bot` — sample-first voice memos, Meta transcription + lead
  extraction when keyed, TTS drafts
- `trust_engine` + `cyber_defense` + `penthera_adapter` — fused trust score
  (first-party scan, optional Penthera CLI)
- `pdf_report` — pure-Python pitch PDFs, no dependency
- `judge_defense` — honest answers to skeptical questions
- `resilience` — retries/backoff guarding live Meta calls
- `meta_client` — Meta API client + `.env` loader

API (`server.py`, Starlette with stdlib fallback): `/api/radar`,
`/api/lead-pipeline`, `/api/pitch-pdf`, `/api/leads`, `/api/discover`,
`/api/voice/*` (sample, transcribe, tts, memo), `/api/booking`,
`/api/intake`, `/api/wa-reply`, `/api/review-link`, `/api/judge`,
`/api/trust-audit`, `/api/health`. Consoles: `/` (Growth Console),
`/dashboard` (neon view), plus an alternative Reflex dashboard in
`dashboard/` and a CLI demo in `main.py`.

## Meta Models Used (Hackathon Requirement)

- **Meta Muse Spark 1.3 (`muse-spark-1.3`)**: audit reasoning, ad copy,
  lead extraction from transcripts, auto-replies, judge answers
- **Meta Muse Image 1.0 (`muse-image-1.0`)**: AI photos for ad mockups,
  labeled AI-generated in-console
- **Meta Muse Voice (`muse-voice-transcribe-1.0`)**: voice-to-lead
  transcription for field agents — sample-first offline

## Layout

- `server.py` — Growth Console backend (Starlette API + static console)
- `templates/index.html` — the console (single self-contained page, no CDN)
- `templates/video_match_dashboard.html` — the neon `/dashboard` view
- `core/` — pipeline modules (see above)
- `dashboard/` — alternative Reflex dashboard (`rxconfig.py`)
- `data/` — lead store (`raw_leads.json`); OSM cache, voice sample, and
  intake requests live here (runtime files gitignored)
- `generated_sites/` — deployed client previews (watermarked demos)
- `docs/` — `lead-sources.md`, `netlify.md`, `penthera-integration.md`
- `tests/` — stdlib unittest suite (`python -m unittest discover -s tests`)
- `scripts/` — `verify_offline.py` (22-check end-to-end proof),
  `wire_dashboard.py` (dashboard wiring patch)
- `main.py` — CLI full-pipeline demo (discovery → pack → PDF)

## Configuration

Copy `.env.example` to `.env` (gitignored) and fill what you have. Values
are read from real environment variables first, then `.env`:

| Variable | Purpose | Without it |
|---|---|---|
| `MODEL_API_KEY` | Meta AI copy + Muse image photos | Local templates, styled visuals |
| `NETLIFY_AUTH_TOKEN` + `NETLIFY_SITE_ID` | Public `netlify.app` preview links | Local paths (see `docs/netlify.md`) |
| `UPTRU_PENTHERA_ENABLED` | Deep security scan via Penthera CLI | First-party scanner (see `docs/penthera-integration.md`) |
| `PAYFAST_MERCHANT_ID` + `PAYFAST_MERCHANT_KEY` | Booking payment links (sandbox only) | Honest 422 naming the missing keys |
| `YOCO_SECRET_KEY` | Live Yoco checkout creation | Checkout-payload builder only |

OpenStreetMap live search needs no key.

## Security & compliance

- The server binds to `127.0.0.1` only (all three runners); it is a local
  demo, not an internet service. No debug mode, no stack traces to clients.
- Every endpoint validates input and returns honest JSON errors (400/422);
  oversized bodies are rejected (413); static serving is traversal-guarded.
- Secrets live in environment/`.env` only — never in code, never committed
  (`.gitignore` covers `.env`, `config.json`, caches, intake data). Payments
  can only touch the PayFast sandbox or Yoco test mode.
- No scraped data: every external source is an official documented API.
  Google Maps/Places and Street View need paid API keys, so the engine uses
  OpenStreetMap (free, ODbL-attributed) instead — same coverage, zero cost.
- B2B prospecting uses publicly listed business info; audits carry a POPIA
  compliance notice. AI-generated imagery is labeled in-console.
- Upstream components are attributed in `THIRD_PARTY_NOTICES.md`
  (Penthera, MIT) and in-app (OpenStreetMap contributors, ODbL).
- Built with AI-assisted development (Muse Code); all integration,
  architecture, and demo decisions are the team's own.

## Business Model & Impact

Three ZAR packages, priced for township SMBs (see `core/orchestrator.py`):

| Tier | Price | Promise |
|---|---|---|
| Website Only | R1,500 | Get found: website + presence fix |
| Website + Meta Ads | R3,500 | Get customers: Instagram/FB ads |
| Full Loop | R6,500 | Full CRM + WhatsApp automation |

Process: quote accepted → payment confirmed → website live within 24 hours,
then Meta ads, WhatsApp number setup with auto-replies, and review
collection. Pitch narrative (illustrative): BEFORE R5k/mo invisible shop →
AFTER R20k/mo (+300%) with website + ads. Live packs show model-estimated
reach, never presented as measured revenue.

## Demo Video

The narrated demo video is attached to the hackathon submission (hosted
with the entry, not in this repo). Pitch-narrative figures (1,247 shops,
R5k→R20k) are labeled illustrative wherever they appear.

## License

MIT — see `LICENSE`. Copyright Ntokozo Osborne Ntshingila (Uptrugime).

