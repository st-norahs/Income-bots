"""All configuration comes from environment variables. Nothing is hard-coded or faked."""
import os, json

def env(name, default=""):
    return os.environ.get(name, default).strip()

DB_PATH = env("DB_PATH", "data/bots.db")
PORT = int(env("PORT", "8080"))
BASE_URL = env("BASE_URL", f"http://localhost:{PORT}")
ADMIN_TOKEN = env("ADMIN_TOKEN")              # required for dashboard/admin API

# Payments: "paystack" (verified server-side) or "manual" (you confirm bank transfers in the dashboard)
PAYMENT_MODE = env("PAYMENT_MODE", "manual")
PAYSTACK_SECRET_KEY = env("PAYSTACK_SECRET_KEY")
BANK_DETAILS = env("BANK_DETAILS")            # shown on checkout page in manual mode
CURRENCY = env("CURRENCY", "NGN")

# Weekly target: USD target converted with a rate YOU supply (we never guess exchange rates)
WEEKLY_TARGET_USD = float(env("WEEKLY_TARGET_USD", "1000"))
USD_NGN_RATE = float(env("USD_NGN_RATE", "0") or 0)

# Any OpenAI-compatible endpoint (use a free tier first)
LLM_BASE_URL = env("LLM_BASE_URL")
LLM_API_KEY = env("LLM_API_KEY")
LLM_MODEL = env("LLM_MODEL")

# Outreach email (SMTP, e.g. Gmail app password). Sending only happens after you approve a draft.
SMTP_HOST = env("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(env("SMTP_PORT", "465"))
SMTP_USER = env("SMTP_USER")
SMTP_PASS = env("SMTP_PASS")
SENDER_NAME = env("SENDER_NAME")
POSTAL_OR_CONTACT_LINE = env("CONTACT_LINE")  # footer line for outreach (opt-out info)

# Trading (paper only unless you wire live yourself)
EXCHANGE = env("EXCHANGE", "binance")         # binance | kraken
SYMBOLS = [s for s in env("SYMBOLS", "BTCUSDT").split(",") if s]
TIMEFRAME = env("TIMEFRAME", "1h")
FEE_PCT = float(env("FEE_PCT", "0.1"))
SLIPPAGE_PCT = float(env("SLIPPAGE_PCT", "0.05"))

# Bot schedule in minutes
INTERVALS = {"storefront": 5, "fulfillment": 2, "leads": 60, "content": 360, "trader": 60, "gigs": 30}
ENABLED = set(env("ENABLED_BOTS", ",".join(INTERVALS)).split(","))

# Skills for gig matching and content seeds are YOUR inputs
GIG_KEYWORDS = [k.strip().lower() for k in env("GIG_KEYWORDS", "").split(",") if k.strip()]
GIG_FEEDS = [u for u in env("GIG_FEEDS", "").split(",") if u]
WIKI_TOPICS = [t for t in env("WIKI_TOPICS", "Sokoto Caliphate,Nigerian Civil War,Oyo Empire,Aba Women's Riot,Kingdom of Benin").split(",") if t]

def products():
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "products.json")) as f:
        return {p["id"]: p for p in json.load(f)}
