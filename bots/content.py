"""Bot 5: Content channel. Scripts are grounded ONLY in a fetched Wikipedia extract with its URL as the source. Publishing stays manual/approved."""
import urllib.parse
import config
from core import db, llm
from core.http import fetch, FetchError

def run():
    for t in config.WIKI_TOPICS:
        if db.seen("topic:" + t):
            continue
        url = "https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(t.replace(" ", "_"), safe="")
        try:
            d = fetch(url)
        except FetchError as e:
            return "error", str(e)[:160]
        extract = d.get("extract", "")
        page = d.get("content_urls", {}).get("desktop", {}).get("page", url)
        if len(extract) < 200:
            db.mark_seen("topic:" + t)
            continue
        try:
            script = llm.chat("You write 45-second explainer scripts for short-form video. Use ONLY the facts in the source "
                              "text. No added dates, numbers or claims. Hook in first line, plain language.",
                              f"Source ({page}):\n{extract}")
        except llm.NotConfigured as e:
            return "blocked", str(e)
        db.add_draft("content", "script", {"topic": t, "script": script, "source": page})
        db.mark_seen("topic:" + t)
        return "ok", f"script drafted for '{t}' (source cited). Review, then publish via your approved scheduler"
    return "idle", "all seeded topics done; add more in WIKI_TOPICS"
