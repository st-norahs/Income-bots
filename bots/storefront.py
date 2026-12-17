"""Bot 1: Storefront. Creates payment links for pending orders and reconciles unpaid ones with Paystack."""
import config
from core import db, payments
from core.http import FetchError

def run():
    if config.PAYMENT_MODE != "paystack":
        pending = db.q("SELECT count(*) n FROM orders WHERE status='pending'")[0]["n"]
        return "idle", f"manual mode: {pending} order(s) waiting for you to confirm a bank transfer"
    if not config.PAYSTACK_SECRET_KEY:
        return "blocked", "needs PAYSTACK_SECRET_KEY"
    done = 0
    for o in db.q("SELECT * FROM orders WHERE status='pending' AND created > strftime('%s','now')-86400*3"):
        try:
            if payments.confirm_with_paystack(o):
                done += 1
        except FetchError:
            pass  # not paid yet or unreachable; webhook is the primary path
    return "ok", f"reconciled {done} paid order(s)"
