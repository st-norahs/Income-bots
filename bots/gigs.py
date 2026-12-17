"""Bot 4: Gig scanner. Reads job/gig RSS feeds YOU choose, matches your keywords, drafts proposals for approval."""
import re, xml.etree.ElementTree as ET
import config
from core import db, llm
from core.http import fetch, FetchError

def run():
    if not config.GIG_FEEDS or not config.GIG_KEYWORDS:
        return "blocked", "needs GIG_FEEDS (RSS urls) and GIG_KEYWORDS (your skills, comma separated)"
    new = 0
    for url in config.GIG_FEEDS:
        try:
            root = ET.fromstring(fetch(url, as_json=False))
        except (FetchError, ET.ParseError) as e:
            db.log("gigs", "warn", f"feed failed {url}: {e}")
            continue
        for it in root.iter("item"):
            title = (it.findtext("title") or "").strip()
            link = (it.findtext("link") or "").strip()
            desc = re.sub(r"<[^>]+>", " ", it.findtext("description") or "")[:1500]
            if not link or db.seen("gig:" + link):
                continue
            hay = (title + " " + desc).lower()
            hits = [k for k in config.GIG_KEYWORDS if k in hay]
            db.mark_seen("gig:" + link)
            if not hits:
                continue
            try:
                prop = llm.chat("You write concise, honest freelance proposals (max 120 words). Mention only skills the "
                                "freelancer actually listed. No invented experience or past clients.",
                                f"Gig: {title}\n{desc}\nFreelancer skills: {', '.join(config.GIG_KEYWORDS)}")
            except llm.NotConfigured as e:
                return "blocked", str(e)
            db.add_draft("gigs", "proposal", {"title": title, "link": link, "matched": hits, "proposal": prop})
            new += 1
            if new >= 5:
                return "ok", f"{new} proposal draft(s) queued"
    return "ok", f"{new} proposal draft(s) queued"
