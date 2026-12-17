class NotPaid(Exception):
    pass

PAID_STATES = ("paid", "fulfilling", "review", "delivered")

def require_paid(order):
    if not order or order["status"] not in PAID_STATES:
        raise NotPaid("order is not paid; refusing to do or deliver work")

def can_download(order):
    return bool(order) and order["status"] == "delivered" and bool(order.get("result"))
