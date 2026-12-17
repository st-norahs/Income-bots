import json, threading, time, hmac, html, importlib, traceback, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import config
from core import db, payments, gate
from core.http import FetchError

HERE = os.path.dirname(os.path.abspath(__file__))
BOTS = {}
def load_bots():
    for n in config.INTERVALS:
        BOTS[n] = importlib.import_module(f"bots.{n}")

def run_bot(name):
    try:
        status, detail = BOTS[name].run()
    except Exception as e:
        status, detail = "error", f"{type(e).__name__}: {e}"
        db.log(name, "error", traceback.format_exc()[-400:])
    db.set_state(name, status, detail)
    return status, detail

def scheduler():
    last = {}
    while True:
        for n, mins in config.INTERVALS.items():
            if n in config.ENABLED and time.time() - last.get(n, 0) >= mins * 60:
                last[n] = time.time(); run_bot(n)
        time.sleep(5)

def week_revenue():
    rows = db.q("SELECT currency, sum(amount_kobo) k, count(*) n FROM orders WHERE paid_at > ? GROUP BY currency", (time.time() - 7 * 86400,))
    allt = db.q("SELECT currency, sum(amount_kobo) k, count(*) n FROM orders WHERE paid_at IS NOT NULL GROUP BY currency")
    target_ngn = config.WEEKLY_TARGET_USD * config.USD_NGN_RATE if config.USD_NGN_RATE else None
    return {"week": rows, "all_time": allt, "target_usd": config.WEEKLY_TARGET_USD,
            "target_minor": int(target_ngn * 100) if target_ngn else None, "rate_set": bool(config.USD_NGN_RATE)}

def stats():
    from bots import trader
    return {"revenue": week_revenue(), "bots": db.q("SELECT * FROM bot_state"), "enabled": sorted(config.ENABLED),
            "orders": db.q("SELECT id,product,email,amount_kobo,currency,status,created,paid_at,delivered_at,error FROM orders ORDER BY created DESC LIMIT 50"),
            "drafts": db.q("SELECT * FROM drafts WHERE status='pending' ORDER BY created DESC LIMIT 50"),
            "reviews": db.q("SELECT id,product,email,result FROM orders WHERE status='review'"),
            "trades": db.q("SELECT * FROM trades ORDER BY id DESC LIMIT 30"), "live_gate": trader.live_gate(),
            "events": db.q("SELECT * FROM events ORDER BY id DESC LIMIT 40"),
            "payment_mode": config.PAYMENT_MODE, "now": time.time()}

def shop_page(msg=""):
    opts = "".join(f"<option value='{k}'>{html.escape(p['name'])} — {config.CURRENCY} {p['price_kobo']/100:,.0f}</option>" for k, p in config.products().items())
    return f"""<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'><title>Order</title>
<body style='font:16px system-ui;max-width:560px;margin:2rem auto;padding:0 1rem'><h2>Order a service</h2>{msg}
<form id=f><p><select id=product>{opts}</select><p><input id=email type=email placeholder='Your email' required style='width:100%'>
<p><textarea id=intake rows=8 placeholder='Describe what you need. Give real facts only (names, dates, goals). One item per line like  key: value' style='width:100%'></textarea>
<p><button>Continue to payment</button></form><p id=o></p>
<script>
document.getElementById('f').onsubmit=async e=>{{e.preventDefault();
 const r=await fetch('/api/checkout',{{method:'POST',body:JSON.stringify({{product:product.value,email:email.value,intake:{{brief:intake.value}}}})}});
 const d=await r.json(); if(d.url) location=d.url; else o.textContent=d.error||'error';}}
</script>"""

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body)).encode()
        self.send_response(code); self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("X-Content-Type-Options", "nosniff"); self.end_headers(); self.wfile.write(b)
    def admin(self):
        t = self.headers.get("X-Admin-Token", "")
        if not config.ADMIN_TOKEN:
            self.send(503, {"error": "ADMIN_TOKEN is not set on the server"}); return False
        if not hmac.compare_digest(t, config.ADMIN_TOKEN):
            self.send(401, {"error": "unauthorized"}); return False
        return True
    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(min(n, 200_000))

    def do_GET(self):
        u = urlparse(self.path)
        if u.path in ("/", "/dashboard"):
            return self.send(200, open(os.path.join(HERE, "web", "dashboard.html"), "rb").read(), "text/html")
        if u.path == "/shop":
            return self.send(200, shop_page(), "text/html")
        if u.path == "/healthz":
            return self.send(200, {"ok": True})
        if u.path.startswith("/order/"):
            o = payments.get_order(u.path.split("/")[2])
            t = parse_qs(u.query).get("t", [""])[0]
            if not o or not hmac.compare_digest(t, o["token"]):
                return self.send(404, "Not found", "text/plain")
            if gate.can_download(o):
                return self.send(200, f"<meta charset=utf-8><body style='font:16px system-ui;max-width:700px;margin:2rem auto;white-space:pre-wrap'>{html.escape(o['result'])}", "text/html")
            if o["status"] == "pending" and o["provider"] == "manual":
                return self.send(200, f"<meta charset=utf-8><body style='font:16px system-ui;max-width:600px;margin:2rem auto'><h3>Pay to start</h3><p>Amount: {o['currency']} {o['amount_kobo']/100:,.2f}<p style='white-space:pre-wrap'>{html.escape(config.BANK_DETAILS or 'Owner has not set bank details yet')}<p>Use reference <b>{o['id']}</b>. Work starts after the owner confirms receipt. Refresh this page.", "text/html")
            return self.send(200, f"<meta charset=utf-8><body style='font:16px system-ui;max-width:600px;margin:2rem auto'>Status: <b>{o['status']}</b>. Refresh in a minute.", "text/html")
        if u.path.startswith("/api/"):
            if not self.admin(): return
            if u.path == "/api/stats": return self.send(200, stats())
        self.send(404, {"error": "not found"})

    def do_POST(self):
        p = urlparse(self.path).path
        raw = self.body()
        if p == "/webhook/paystack":
            code, msg = payments.handle_paystack_webhook(raw, self.headers.get("x-paystack-signature", ""))
            return self.send(code, {"msg": msg})
        if p == "/api/checkout":
            try:
                d = json.loads(raw)
                oid, tok = payments.create_order(d["product"], d["email"], d.get("intake", {}))
                o = payments.get_order(oid)
                url = payments.paystack_init(o) if config.PAYMENT_MODE == "paystack" else f"/order/{oid}?t={tok}"
                return self.send(200, {"url": url})
            except (ValueError, KeyError, FetchError, RuntimeError) as e:
                return self.send(400, {"error": str(e)[:200]})
        if not p.startswith("/api/admin/") or not self.admin():
            return
        parts = p.split("/")
        try:
            d = json.loads(raw or b"{}")
        except ValueError:
            d = {}
        if parts[3] == "orders" and parts[5] == "paid":
            return self.send(200, {"ok": payments.manual_mark_paid(parts[4], d.get("note", ""))})
        if parts[3] == "orders" and parts[5] == "approve":
            from bots import fulfillment
            return self.send(200, {"ok": fulfillment.approve(parts[4])})
        if parts[3] == "drafts":
            r = db.q("SELECT * FROM drafts WHERE id=? AND status='pending'", (parts[4],))
            if not r: return self.send(404, {"error": "no such pending draft"})
            if parts[5] == "approve" and r[0]["bot"] == "leads":
                from bots import leads
                try: leads.send_approved(json.loads(r[0]["payload"]))
                except Exception as e: return self.send(400, {"error": str(e)[:200]})
            db.x("UPDATE drafts SET status=?, decided=? WHERE id=?", ("approved" if parts[5] == "approve" else "rejected", time.time(), parts[4]))
            return self.send(200, {"ok": True})
        if parts[3] == "bots":
            return self.send(200, dict(zip(("status", "detail"), run_bot(parts[4]))))
        self.send(404, {"error": "not found"})

if __name__ == "__main__":
    load_bots(); db.conn()
    if not config.ADMIN_TOKEN:
        print("WARNING: ADMIN_TOKEN not set; dashboard API disabled until you set it")
    threading.Thread(target=scheduler, daemon=True).start()
    print(f"Listening on :{config.PORT}")
    ThreadingHTTPServer(("0.0.0.0", config.PORT), H).serve_forever()
