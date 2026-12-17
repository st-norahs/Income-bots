"""Bot 2: Fulfillment. Works ONLY on paid orders. Delivery requires your approval unless the product has auto_deliver."""
import json, time
import config
from core import db, llm, gate

def run():
    prods = config.products()
    orders = db.q("SELECT * FROM orders WHERE status='paid' ORDER BY paid_at LIMIT 5")
    if not orders:
        return "idle", "no paid orders waiting"
    made = 0
    for o in orders:
        gate.require_paid(o)
        p = prods[o["product"]]
        db.x("UPDATE orders SET status='fulfilling' WHERE id=? AND status='paid'", (o["id"],))
        try:
            intake = json.loads(o["intake"] or "{}")
            brief = intake.get("brief") or "\n".join(f"{k}: {intake.get(k, '[NOT PROVIDED]')}" for k in p["fields"])
            brief = f"Needed details: {', '.join(p['fields'])}\n{brief}"
            text = llm.chat(p["system"], f"Client brief:\n{brief}\n\nProduce the finished deliverable.")
        except llm.NotConfigured as e:
            db.x("UPDATE orders SET status='paid' WHERE id=?", (o["id"],))
            return "blocked", str(e)
        except Exception as e:
            db.x("UPDATE orders SET status='paid', error=? WHERE id=?", (str(e)[:300], o["id"]))
            db.log("fulfillment", "error", f"{o['id']}: {e}")
            continue
        if p.get("auto_deliver"):
            db.x("UPDATE orders SET status='delivered', result=?, delivered_at=? WHERE id=?", (text, time.time(), o["id"]))
        else:
            db.x("UPDATE orders SET status='review', result=? WHERE id=?", (text, o["id"]))
        made += 1
    return "ok", f"produced {made} deliverable(s); approve in dashboard if review is required"

def approve(order_id):
    o = db.q("SELECT * FROM orders WHERE id=?", (order_id,))
    if not o or o[0]["status"] != "review":
        return False
    db.x("UPDATE orders SET status='delivered', delivered_at=? WHERE id=?", (time.time(), order_id))
    db.log("fulfillment", "info", f"{order_id} approved and delivered")
    return True
