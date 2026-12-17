"""Bot 3: Leads & outreach. Drafts personalised emails to leads YOU supply (CSV drop). Never sends without approval."""
import csv, os, smtplib, json, time
from email.message import EmailMessage
import config
from core import db, llm

LEADS_CSV = os.path.join(os.path.dirname(config.DB_PATH) or ".", "leads.csv")  # columns: name,email,company,context

OFFER = os.environ.get("OUTREACH_OFFER", "").strip()

def ingest():
    if not os.path.exists(LEADS_CSV):
        return 0
    n = 0
    with open(LEADS_CSV, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if not r.get("email"):
                continue
            c = db.x("INSERT OR IGNORE INTO leads(name,email,company,source,created) VALUES(?,?,?,?,?)",
                     (r.get("name", ""), r["email"].strip().lower(), r.get("company", ""), r.get("context", "csv"), time.time()))
            n += c.rowcount
    return n

def run():
    if not OFFER:
        return "blocked", "needs OUTREACH_OFFER (one sentence describing what you sell)"
    added = ingest()
    leads = db.q("SELECT * FROM leads WHERE status='new' LIMIT 5")
    if not leads:
        return "idle", f"no new leads. Drop a leads.csv (name,email,company,context) next to the database. +{added} ingested"
    drafted = 0
    for l in leads:
        try:
            body = llm.chat("You write short, honest, non-pushy cold emails (max 90 words). Use only the facts given. "
                            "No false claims, no fake familiarity. End with a clear, polite way to decline. Plain text only: no subject line, no placeholders like [Your Name], and never mention any government agency, directory or listing. Sign off with the sender name given.",
                            f"Lead: {l['name']} at {l['company']}. Context: {l['source']}\nSender name: {config.SENDER_NAME}\nMy offer: {OFFER}")
        except llm.NotConfigured as e:
            return "blocked", str(e)
        db.add_draft("leads", "email", {"lead_id": l["id"], "to": l["email"], "subject": f"Quick idea for {l['company'] or 'you'}", "body": body})
        db.x("UPDATE leads SET status='drafted' WHERE id=?", (l["id"],))
        drafted += 1
    return "ok", f"drafted {drafted} email(s) awaiting your approval"

def send_approved(payload):
    if not (config.SMTP_USER and config.SMTP_PASS):
        raise RuntimeError("needs SMTP_USER and SMTP_PASS (e.g. Gmail app password)")
    m = EmailMessage()
    m["From"] = f"{config.SENDER_NAME} <{config.SMTP_USER}>" if config.SENDER_NAME else config.SMTP_USER
    m["To"] = payload["to"]; m["Subject"] = payload["subject"]
    footer = "\n\n--\nNot interested? Reply 'no' and I won't contact you again." + (f"\n{config.POSTAL_OR_CONTACT_LINE}" if config.POSTAL_OR_CONTACT_LINE else "")
    m.set_content(payload["body"] + footer)
    with smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT) as s:
        s.login(config.SMTP_USER, config.SMTP_PASS); s.send_message(m)
    db.x("UPDATE leads SET status='contacted' WHERE id=?", (payload["lead_id"],))
