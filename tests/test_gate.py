import json, hmac, hashlib, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import config
from core import db
db.reset_for_tests(os.path.join(tempfile.mkdtemp(), "t.db"))
from core import payments, gate, llm
from bots import fulfillment, trader

class Gate(unittest.TestCase):
    def setUp(self):
        db.x("DELETE FROM orders"); config.PAYSTACK_SECRET_KEY = "sk_test_x"; config.PAYMENT_MODE = "paystack"

    def test_unpaid_order_never_fulfilled(self):
        oid, _ = payments.create_order("formal-memo", "a@b.com", {"brief": "x"})
        called = []
        llm.chat = lambda *a, **k: called.append(1) or "work"
        fulfillment.llm.chat = llm.chat
        s, _ = fulfillment.run()
        self.assertEqual(called, [])  # no spend before payment
        self.assertEqual(payments.get_order(oid)["status"], "pending")
        with self.assertRaises(gate.NotPaid): gate.require_paid(payments.get_order(oid))

    def test_bad_signature_rejected(self):
        code, _ = payments.handle_paystack_webhook(b'{"event":"charge.success"}', "deadbeef")
        self.assertEqual(code, 401)

    def test_webhook_amount_mismatch_not_paid(self):
        oid, _ = payments.create_order("formal-memo", "a@b.com", {})
        body = json.dumps({"event": "charge.success", "data": {"reference": oid}}).encode()
        sig = hmac.new(b"sk_test_x", body, hashlib.sha512).hexdigest()
        payments.fetch = lambda *a, **k: {"status": True, "data": {"status": "success", "amount": 100, "currency": "NGN", "id": 1}}
        payments.handle_paystack_webhook(body, sig)
        self.assertEqual(payments.get_order(oid)["status"], "pending")

    def test_verified_payment_then_fulfil_then_review_gate(self):
        oid, tok = payments.create_order("formal-memo", "a@b.com", {"brief": "audience: RC"})
        o = payments.get_order(oid)
        body = json.dumps({"event": "charge.success", "data": {"reference": oid}}).encode()
        sig = hmac.new(b"sk_test_x", body, hashlib.sha512).hexdigest()
        payments.fetch = lambda *a, **k: {"status": True, "data": {"status": "success", "amount": o["amount_kobo"], "currency": "NGN", "id": 9}}
        self.assertEqual(payments.handle_paystack_webhook(body, sig)[0], 200)
        self.assertEqual(payments.get_order(oid)["status"], "paid")
        self.assertFalse(payments.verified_paid(oid, "again", "t"))  # idempotent
        fulfillment.llm.chat = lambda *a, **k: "DRAFT MEMO"
        fulfillment.run()
        o = payments.get_order(oid)
        self.assertEqual(o["status"], "review")
        self.assertFalse(gate.can_download(o))  # not downloadable until owner approves
        fulfillment.approve(oid)
        self.assertTrue(gate.can_download(payments.get_order(oid)))

class Trader(unittest.TestCase):
    def test_backtest_costs_reduce_return(self):
        import math
        closes = [100 + 20 * math.sin(i / 8) + i * 0.05 for i in range(600)]
        cs = [(i * 3600, c) for i, c in enumerate(closes)]
        free = trader.backtest(cs, fee=0, slip=0)
        costly = trader.backtest(cs, fee=0.1, slip=0.05)
        self.assertGreater(free["trades"], 3)
        self.assertLess(costly["net_return_pct"], free["net_return_pct"])
    def test_live_gate_locked_with_no_history(self):
        db.x("DELETE FROM trades")
        self.assertFalse(trader.live_gate()["live_allowed"])

if __name__ == "__main__":
    unittest.main()
