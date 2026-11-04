# Lead sources

The radar sweeps the local store and live OpenStreetMap, verifies every
match, and hides anything unpitchable. Every shown lead carries a `source`
chip (STORE / OSM) so judges can see exactly where each result came from.

| Source | Cost | Key | Coverage | Best for |
|---|---|---|---|---|
| Store (`data/raw_leads.json`) | Free | None | 8 sample seeds + anything you log | Offline demo, curated targets |
| OpenStreetMap | Free | None | Any town worldwide; phones/websites/emails only where mapped | Free live search, hackathon-safe open data |

## Lead quality rules (`core/lead_verifier.py`)

A lead is shown only when all three gates pass:

1. **Reachable** — at least one working line of contact: a valid phone
   number, a usable website, or a valid email address. Website probes can
   only downgrade a listed site, never invent one. WhatsApp buttons appear
   only for mobile ranges; landlines (011, 021, …) get a Call link instead,
   since wa.me cannot open a chat on a landline.
2. **Not a chain** — national chains and franchises (Pick n Pay, KFC,
   Capitec, …) are detected by name and hidden: their marketing is
   controlled centrally, so pitching them is a wasted call. Counted as
   `hidden_chains` in the radar response.
3. **Not an institution** — universities, municipalities, police stations,
   places of worship, and similar public bodies are hidden. Counted as
   `hidden_institutions`. Private clinics and driving schools stay: they
   are real SMBs.

Fewer, verified leads over falsified volume — this holds for Daveyton,
for every township, and for any town in the world.

OSM = 2 free calls (Nominatim + Overpass) with an identifying User-Agent per
fair-use policy. Overpass is a shared public service: UpTru tries 4 mirrors,
auto-retries wide scans at 3km when instances are loaded, and serves a 24h
local cache (`data/osm_cache.json`) when every mirror is down — the console
labels cached results honestly.

## Other ways to get leads in

- **Log form** (console, left deck): scout anywhere and log the business.
- **POST /api/leads**: same log form as JSON for scripts and imports.
- **Edit the store**: `data/raw_leads.json` is plain JSON; paste a researched
  list directly.
- **POPIA note**: UpTru prospects *businesses* using publicly listed business
  info, and every audit carries a POPIA compliance notice. Don't message
  private individuals.

## Hackathon disclosure (paste into your submission)

> UpTru 2.0's original work: lead verification and reachable-only filtering,
> Track A/B routing, trust scoring, category-aware AI website builder, Meta ad
> engine with reach projection and AI-generated creative, WhatsApp / email
> outreach generation, and the Growth Console UI. Data sources: an original
> local lead store and OpenStreetMap open data (ODbL, free, no key) — no
> scraping. Upstream components are attributed: Penthera (MIT, optional CLI)
> in THIRD_PARTY_NOTICES.md.
