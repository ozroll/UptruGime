"""Netlify deploy adapter for UpTru 2.0 (optional public links).

Deploys the local generated_sites/ folder to one persistent Netlify site so
each lead preview gets a shareable public URL:
https://<your-site>.netlify.app/<slug>/.

Requires NETLIFY_AUTH_TOKEN (personal access token) and NETLIFY_SITE_ID
(create one empty site first — see docs/netlify.md). Without them every
entry point degrades to available=False and the pipeline keeps local paths.
Uses only the documented Netlify REST API (no CLI needed).
"""

import hashlib
import os

try:
    import requests
except ImportError:  # offline-minimal environments
    requests = None

API_BASE = "https://api.netlify.com/api/v1"
TIMEOUT = 60
MAX_FILES = 100
MAX_BYTES = 10 * 1024 * 1024


def auth_token():
    return (os.getenv("NETLIFY_AUTH_TOKEN") or "").strip()


def site_id():
    return (os.getenv("NETLIFY_SITE_ID") or "").strip()


def is_configured():
    return bool(auth_token() and site_id()) and requests is not None


def _headers():
    return {"Authorization": "Bearer %s" % auth_token(),
            "Content-Type": "application/json"}


def _collect_files(root):
    """Walk root for deployable files. Returns {web_path: bytes}."""
    collected, total = {}, 0
    for dirpath, _, filenames in os.walk(root):
        for name in sorted(filenames):
            if not name.lower().endswith((".html", ".css", ".js", ".png",
                                           ".jpg", ".jpeg", ".webp", ".svg",
                                           ".ico", ".json", ".txt")):
                continue
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            try:
                with open(full, "rb") as f:
                    data = f.read()
            except OSError:
                continue
            total += len(data)
            if total > MAX_BYTES or len(collected) >= MAX_FILES:
                break
            collected["/" + rel] = data
        if total > MAX_BYTES or len(collected) >= MAX_FILES:
            break
    return collected


def deploy_folder(root="generated_sites"):
    """Deploy a folder to the configured Netlify site. Never raises.

    Returns {"available", "site_url", "deploy_url", "files", "error"}.
    """
    if not is_configured():
        return {"available": False, "site_url": "", "deploy_url": "",
                "files": 0,
                "error": "missing Netlify config: set NETLIFY_AUTH_TOKEN and "
                         "NETLIFY_SITE_ID (see docs/netlify.md)"}
    if not os.path.isdir(root):
        return {"available": False, "site_url": "", "deploy_url": "",
                "files": 0, "error": "no such folder: %s" % root}
    files = _collect_files(root)
    if not files:
        return {"available": False, "site_url": "", "deploy_url": "",
                "files": 0, "error": "no deployable files in %s" % root}
    digests = {path: hashlib.sha1(data).hexdigest()
               for path, data in files.items()}
    try:
        created = requests.post(
            "%s/sites/%s/deploys" % (API_BASE, site_id()),
            json={"files": digests}, headers=_headers(), timeout=TIMEOUT)
        if created.status_code not in (200, 201):
            return {"available": False, "site_url": "", "deploy_url": "",
                    "files": 0,
                    "error": "Netlify deploy rejected: HTTP %s %s"
                             % (created.status_code,
                                created.text[:200])}
        payload = created.json()
        deploy_id = payload.get("id", "")
        for path in payload.get("required", list(digests)):
            if path not in files:
                continue
            put = requests.put(
                "%s/deploys/%s/files%s" % (API_BASE, deploy_id, path),
                data=files[path],
                headers={"Authorization": "Bearer %s" % auth_token(),
                         "Content-Type": "application/octet-stream"},
                timeout=TIMEOUT)
            put.raise_for_status()
        site_url = (payload.get("ssl_url") or payload.get("site_url")
                    or payload.get("deploy_ssl_url", "")).rstrip("/")
        return {"available": True, "site_url": site_url,
                "deploy_url": payload.get("deploy_ssl_url", ""),
                "files": len(files), "error": ""}
    except Exception as exc:
        return {"available": False, "site_url": "", "deploy_url": "",
                "files": 0, "error": "Netlify deploy failed: %s"
                         % str(exc)[:250]}


def public_url_for(site_url, slug):
    """Public preview URL for one deployed lead folder."""
    return "%s/%s/" % (site_url.rstrip("/"), slug.strip("/"))
