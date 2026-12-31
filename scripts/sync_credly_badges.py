#!/usr/bin/env python3
"""Regenerate _data/badges.json from the public Credly profile.

Includes Credly-issued badges and the external badges shown on the profile's
"Other" tab (e.g. Accredible and Microsoft credentials imported into Credly).

Usage: python3 scripts/sync_credly_badges.py [credly-username]
"""
import json
import re
import sys
import urllib.request
from datetime import date
from pathlib import Path

USER = sys.argv[1] if len(sys.argv) > 1 else "m-saikiran"
OUT = Path(__file__).resolve().parent.parent / "_data" / "badges.json"
MAX_DESC = 240
# Badges the issuer renamed but Credly still lists under the old name.
# An entry stops matching once Credly catches up.
NAME_OVERRIDES = {
    "OpenAI Cyber Deployment Practitioner": "OpenAI Cyber Architect Practitioner",
}


def get_json(url):
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def fetch_all(user):
    badges, page = [], 1
    while True:
        payload = get_json(f"https://www.credly.com/users/{user}/badges.json?page={page}&per_page=48")
        badges.extend(payload.get("data", []))
        if not payload.get("metadata", {}).get("next_page_url"):
            return badges
        page += 1


def fetch_external(user):
    """Badges on the profile's "Other" tab, imported from other platforms."""
    user_id = get_json(f"https://www.credly.com/users/{user}")["data"]["synthetic_id"]
    badges, page = [], 1
    while True:
        payload = get_json(
            f"https://www.credly.com/api/v1/users/{user_id}/external_badges/open_badges/public"
            f"?page={page}&page_size=48"
        )
        badges.extend(payload.get("data", []))
        if not payload.get("metadata", {}).get("next_page_url"):
            return badges
        page += 1


def external_url(badge, user):
    """Prefer a human-readable credential page over the raw Open Badges assertion URL."""
    url = badge.get("badge_url") or ""
    if "api.accredible.com/v1/obi/badge_assertions/" in url:
        try:
            match = re.search(r"credential_id=(\d+)", get_json(url).get("image", ""))
            if match:
                return f"https://www.credential.net/{match.group(1)}"
        except (OSError, ValueError):
            pass
        return f"https://www.credly.com/users/{user}/badges/other"
    return url or f"https://www.credly.com/users/{user}/badges/other"


def short(text):
    """Keep whole sentences up to MAX_DESC characters."""
    text = re.sub(r"\s+", " ", text or "").strip()
    out = ""
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if out and len(out) + len(sentence) + 1 > MAX_DESC:
            break
        out = f"{out} {sentence}".strip()
    if len(out) > MAX_DESC:
        out = out[: MAX_DESC - 1].rsplit(" ", 1)[0] + "…"
    return out


def kind(template):
    if template.get("type_category") == "Certification" or "certified" in template["name"].lower():
        return "certification"
    return "learning"


def issuer(badge):
    names = [e["entity"]["name"] for e in badge.get("issuer", {}).get("entities", []) if e.get("primary")]
    return ", ".join(names)


def convert(badge):
    t = badge["badge_template"]
    issued = date.fromisoformat(badge["issued_at_date"])
    image = t.get("image_url") or badge.get("image_url", "")
    return {
        "name": re.sub(r"\s+-\s+Training Badge$", "", t["name"]),
        "issuer": issuer(badge),
        "kind": kind(t),
        "level": t.get("level") or "",
        "date": issued.strftime("%b %Y"),
        "issued": issued.isoformat(),
        "image": image.replace("images.credly.com/images/", "images.credly.com/size/160x160/images/"),
        "url": f"https://www.credly.com/badges/{badge['id']}",
        "description": short(t.get("description")),
    }


def convert_external(record):
    e = record["external_badge"]
    issued = date.fromisoformat(e["issued_at_date"])
    return {
        "name": e["badge_name"],
        "issuer": e.get("issuer_name") or "",
        "kind": "certification",
        "level": "",
        "date": issued.strftime("%b %Y"),
        "issued": issued.isoformat(),
        "image": (e.get("image_url") or "").replace(
            "images.credly.com/images/", "images.credly.com/size/160x160/images/"
        ),
        "url": external_url(e, USER),
        "description": short(e.get("badge_description")),
    }


def main():
    raw = [b for b in fetch_all(USER) if b.get("public", True) and b.get("state") == "accepted"]
    external = [b for b in fetch_external(USER) if b.get("public", True)]
    badges = [convert(b) for b in raw] + [convert_external(b) for b in external]
    for b in badges:
        b["name"] = NAME_OVERRIDES.get(b["name"], b["name"])
    badges.sort(key=lambda b: b["issued"], reverse=True)
    if not badges:
        sys.exit("No badges returned from Credly; leaving the data file unchanged.")
    OUT.write_text(json.dumps(badges, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(badges)} badges to {OUT}")


if __name__ == "__main__":
    main()
