"""UpTru Penthera adapter (UpTru-owned integration layer).

Upstream engine: Penthera by danoszz (MIT, https://github.com/danoszz/penthera).
This module contains no Penthera code. It invokes the published `penthera`
CLI as an optional external tool and maps its findings into UpTru's own
trust-finding schema.

When Node/penthera is missing, every entry point degrades gracefully to
``available=False`` with empty findings so the UpTru pipeline stays
offline-capable.
"""

import json
import os
import shlex
import shutil
import subprocess

ENGINE_NAME = "penthera"
UPSTREAM_URL = "https://github.com/danoszz/penthera"
DEFAULT_TIMEOUT = 120

SEVERITY_DEDUCTIONS = {
    "critical": 25,
    "high": 25,
    "medium": 10,
    "low": 5,
    "info": 5,
}


def _default_command():
    override = (os.getenv("UPTRU_PENTHERA_CMD") or "").strip()
    if override:
        return shlex.split(override)
    return ["npx", "--yes", "penthera"]


def _timeout_seconds(default=DEFAULT_TIMEOUT):
    try:
        return max(5, int(os.getenv("UPTRU_PENTHERA_TIMEOUT", str(default))))
    except ValueError:
        return default


def is_enabled():
    """False only when explicitly disabled via UPTRU_PENTHERA_ENABLED=0/false/no."""
    value = (os.getenv("UPTRU_PENTHERA_ENABLED", "1") or "1").strip().lower()
    return value not in ("0", "false", "no", "off")


def _run(cmd, timeout):
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except FileNotFoundError:
        return None, "command not found: %s" % cmd[0]
    except subprocess.TimeoutExpired:
        return None, "penthera timed out after %ss" % timeout
    except OSError as exc:
        return None, "penthera launch failed: %s" % exc
    return proc, ""


def is_available(timeout=15):
    """True when the penthera CLI responds to --version."""
    if not is_enabled():
        return False
    if shutil.which(_default_command()[0]) is None:
        return False
    proc, _ = _run(_default_command() + ["--version"], timeout)
    return proc is not None and proc.returncode == 0


def _severity_of(raw):
    text = str(raw or "").strip().lower()
    if text in SEVERITY_DEDUCTIONS:
        return text
    if "crit" in text:
        return "critical"
    if "high" in text or "severe" in text:
        return "high"
    if "med" in text or "warn" in text:
        return "medium"
    if "low" in text or "minor" in text:
        return "low"
    return "info"


def _deduction_for(severity):
    return SEVERITY_DEDUCTIONS.get(severity, 5)


def _finding(code, severity, detail, evidence=None, rule=None):
    item = {
        "code": code,
        "severity": severity if severity != "critical" else "high",
        "deduction": _deduction_for(severity),
        "detail": detail,
        "engine": ENGINE_NAME,
    }
    if evidence:
        item["evidence"] = evidence
    if rule:
        item["rule"] = rule
    return item


def _normalize_item(item):
    """Map one upstream finding dict into UpTru's finding schema."""
    if not isinstance(item, dict):
        return _finding(
            "penthera:raw", "info", "Penthera reported: %s" % str(item)[:300]
        )
    rule = str(
        item.get("rule") or item.get("ruleId") or item.get("check")
        or item.get("id") or "finding"
    )
    message = str(
        item.get("message") or item.get("title") or item.get("description")
        or item.get("text") or rule
    )[:500]
    severity = _severity_of(
        item.get("severity") or item.get("level") or item.get("priority")
    )
    evidence = (
        item.get("evidence")
        or item.get("location")
        or item.get("file")
        or item.get("path")
    )
    if isinstance(evidence, dict):
        line = evidence.get("line") or evidence.get("startLine")
        evidence = "%s:%s" % (evidence.get("path", "?"), line or "?")
    code = "penthera:%s" % "".join(
        ch if ch.isalnum() or ch in ("-", "_") else "-"
        for ch in rule.lower().replace(" ", "-")
    )[:80]
    return _finding(code, severity, message, evidence=evidence, rule=rule)


def parse_output(stdout):
    """Parse penthera stdout into normalized UpTru findings.

    Accepts a JSON array, a JSON object with a findings/results/issues list,
    newline-delimited JSON, or plain text (one finding per non-empty line).
    Never raises on malformed input.
    """
    text = (stdout or "").strip()
    if not text:
        return []
    try:
        payload = json.loads(text)
    except ValueError:
        payload = None
    if isinstance(payload, list):
        return [_normalize_item(x) for x in payload]
    if isinstance(payload, dict):
        for key in ("findings", "results", "issues", "diagnostics", "checks"):
            if isinstance(payload.get(key), list):
                return [_normalize_item(x) for x in payload[key]]
        # Single-object report with embedded message.
        if payload.get("message") or payload.get("rule"):
            return [_normalize_item(payload)]
        return []
    # Newline-delimited JSON or plain text fallback.
    findings = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            findings.append(_normalize_item(json.loads(line)))
        except ValueError:
            findings.append(_finding("penthera:note", "info", line[:300]))
    return findings[:200]


def scan_path(path, timeout=None):
    """Run penthera against a file or directory. Never raises for tool errors.

    Returns {"available", "engine", "findings", "error", "command"}.
    Raises FileNotFoundError only when the scan target itself is missing.
    """
    if not path or not os.path.exists(path):
        raise FileNotFoundError("No such scan target: %s" % path)
    if not is_enabled():
        return {
            "available": False,
            "engine": ENGINE_NAME,
            "findings": [],
            "error": "disabled via UPTRU_PENTHERA_ENABLED",
            "command": _default_command(),
        }
    cmd = _default_command() + ["scan", path, "--format", "json"]
    proc, error = _run(cmd, timeout or _timeout_seconds())
    if proc is None:
        return {
            "available": False,
            "engine": ENGINE_NAME,
            "findings": [],
            "error": error,
            "command": cmd,
        }
    if proc.returncode != 0 and not (proc.stdout or "").strip():
        return {
            "available": False,
            "engine": ENGINE_NAME,
            "findings": [],
            "error": (proc.stderr or "penthera exited %d" % proc.returncode).strip()[:500],
            "command": cmd,
        }
    return {
        "available": True,
        "engine": ENGINE_NAME,
        "findings": parse_output(proc.stdout),
        "error": "",
        "command": cmd,
    }
