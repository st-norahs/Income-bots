"""Payment gate. An order becomes 'paid' ONLY through verified_paid(); nothing else may set it."""
import hmac, hashlib, json, secrets, time
import config
from core import db
from core.http import fetch, FetchError

def create_order(product_id, email, intake):
    prods = config.products()
    if product_id not in prods:
        raise ValueError("unknown product")
    if "@" not in email:
        raise ValueError("valid email required")
    p = prods[product_id]
    oid = "ord_" + secrets.token_hex(8)
    token = secrets.token_urlsafe(16)
    db.x("INSERT INTO orders(id,product,email,amount_kobo,currency,status,provider,intake,token,created) "
         "VALUES(?,?,?,?,?,?,?,?,?,?)",
         (oid, product_id, email, p["price_kobo"], config.CURRENCY, "pending", config.PAYMENT_MODE,
          json.dumps(intake), token, time.time()))
    return oid, token

def get_order(oid):
    r = db.q("SELECT * FROM orders WHERE id=?", (oid,))
    return r[0] if r else None

def paystack_init(order):
    if not config.PAYSTACK_SECRET_KEY:
        raise RuntimeError("PAYSTACK_SECRET_KEY not set")
    r = fetch("https://api.paystack.co/transaction/initialize",
              headers={"Authorization": f"Bearer {config.PAYSTACK_SECRET_KEY}"},
              data={"email": order["email"], "amount": order["amount_kobo"], "reference": order["id"],
                    "currency": order["currency"], "callback_url": f"{config.BASE_URL}/order/{order['id']}?t={order['token']}"})
    if not r.get("status"):
        raise FetchError(f"Paystack refused init: {r}")
    return r["data"]["authorization_url"]

def valid_signature(raw_body: bytes, header: str) -> bool:
    if not (config.PAYSTACK_SECRET_KEY and header):
        return False
    expected = hmac.new(config.PAYSTACK_SECRET_KEY.encode(), raw_body, hashlib.sha512).hexdigest()
    return hmac.compare_digest(expected, header)

def verified_paid(order_id, provider_ref, source):
    """Idempotent. Only pending orders can move to paid."""
    c = db.x("UPDATE orders SET status='paid', paid_at=?, provider_ref=? WHERE id=? AND status='pending'",
             (time.time(), provider_ref, order_id))
    if c.rowcount:
        db.log("storefront", "info", f"Order {order_id} PAID via {source}")
    return bool(c.rowcount)

def confirm_with_paystack(order):
    """Never trust a webhook body alone: re-verify with Paystack and check amount + currency."""
    r = fetch(f"https://api.paystack.co/transaction/verify/{order['id']}",
              headers={"Authorization": f"Bearer {config.PAYSTACK_SECRET_KEY}"})
    d = r.get("data") or {}
    ok = (r.get("status") and d.get("status") == "success"
          and d.get("amount") == order["amount_kobo"] and d.get("currency") == order["currency"])
    if ok:
        return verified_paid(order["id"], str(d.get("id")), "paystack")
    db.log("storefront", "warn", f"Paystack verify mismatch for {order['id']}: status={d.get('status')} amount={d.get('amount')}")
    return False

def handle_paystack_webhook(raw, sig):
    if not valid_signature(raw, sig):
        return 401, "bad signature"
    ev = json.loads(raw)
    if ev.get("event") != "charge.success":
        return 200, "ignored"
    o = get_order(ev["data"].get("reference", ""))
    if not o:
        return 200, "unknown order"
    try:
        confirm_with_paystack(o)
    except FetchError as e:
        db.log("storefront", "error", f"verify failed: {e}")
        return 500, "retry"
    return 200, "ok"

def manual_mark_paid(order_id, note):
    return verified_paid(order_id, note or "manual", "manual-confirm (owner)")
