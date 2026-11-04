# Netlify public links (optional)

Every pitch-deck website can go live on a public URL you can WhatsApp to
the client: `https://<your-site>.netlify.app/<business-slug>/`. Without
keys the pipeline keeps local paths and says so in the console.

## Setup (5 minutes, free tier is enough)

1. Sign up at [netlify.com](https://netlify.com) and create one empty site:
   **Sites → Add new site → Deploy manually** → drag any folder (even empty).
   Note the site name, e.g. `uptru-previews`.
2. Get the Site ID: **Site settings → General → Site details → Site ID**.
3. Get a token: user menu → **User settings → Applications → Personal access
   tokens → New access token** (full access is fine for a demo token; revoke
   after the hackathon if you like).
4. Add both to your local `.env` (never commit it):

```powershell
NETLIFY_AUTH_TOKEN=nfp_your_token_here
NETLIFY_SITE_ID=your-site-id-here
```

5. Restart the server. The next pitch pack deploys `generated_sites/` and the
   deck shows **View live site ▸**; WhatsApp/email drafts carry the public
   link automatically.

## Notes

- One site holds every lead preview (each in its own `/slug/` path); each
  pipeline run redeploys the folder (capped at 100 files / 10 MB).
- Every generated page carries a fixed watermark banner: "DEMO SITE ·
  Temporary Preview by UpTru 2.0", so public links are honestly labeled.
- Free Netlify tier includes plenty of bandwidth for demo traffic.
