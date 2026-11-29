#!/usr/bin/env python3
"""Regenerate _data/badges.json from the public Credly profile.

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


def fetch_all(user):
    badges, page = [], 1
    while True:
        url = f"https://www.credly.com/users/{user}/badges.json?page={page}&per_page=48"
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.load(resp)
        badges.extend(payload.get("data", []))
        if not payload.get("metadata", {}).get("next_page_url"):
            return badges
        page += 1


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


def main():
    raw = [b for b in fetch_all(USER) if b.get("public", True) and b.get("state") == "accepted"]
    badges = sorted((convert(b) for b in raw), key=lambda b: b["issued"], reverse=True)
    if not badges:
        sys.exit("No badges returned from Credly; leaving the data file unchanged.")
    OUT.write_text(json.dumps(badges, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(badges)} badges to {OUT}")


if __name__ == "__main__":
    main()
