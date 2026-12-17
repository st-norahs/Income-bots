"""Bot 6: Trader. Real exchange candles, real fees, PAPER ONLY. Live trading is deliberately not implemented here:
it stays locked until the strategy has proven itself on real data (see live_gate)."""
import time
import config
from core import db
from core.http import fetch, FetchError

KRAKEN_TF = {"1h": 60, "4h": 240, "1d": 1440, "15m": 15}

def candles(symbol):
    if config.EXCHANGE == "binance":
        d = fetch(f"https://api.binance.com/api/v3/klines?symbol={symbol}&interval={config.TIMEFRAME}&limit=1000")
        return [(int(k[0]) // 1000, float(k[4])) for k in d]
    if config.EXCHANGE == "kraken":
        d = fetch(f"https://api.kraken.com/0/public/OHLC?pair={symbol}&interval={KRAKEN_TF[config.TIMEFRAME]}")
        if d.get("error"):
            raise FetchError(str(d["error"]))
        rows = next(v for k, v in d["result"].items() if k != "last")
        return [(int(r[0]), float(r[4])) for r in rows]
    raise ValueError("EXCHANGE must be binance or kraken")

def ema(vals, n):
    k, out, e = 2 / (n + 1), [], None
    for v in vals:
        e = v if e is None else v * k + e * (1 - k)
        out.append(e)
    return out

def signals(closes, fast=20, slow=50):
    f, s = ema(closes, fast), ema(closes, slow)
    return [None] * slow + [("up" if f[i] > s[i] and f[i-1] <= s[i-1] else "down" if f[i] < s[i] and f[i-1] >= s[i-1] else None)
                            for i in range(slow, len(closes))]

def backtest(cs, fee=None, slip=None):
    fee = config.FEE_PCT if fee is None else fee
    slip = config.SLIPPAGE_PCT if slip is None else slip
    closes = [c for _, c in cs]
    sig = signals(closes)
    entry, rets, equity, peak, mdd = None, [], 1.0, 1.0, 0.0
    for i, sg in enumerate(sig):
        if sg == "up" and entry is None:
            entry = closes[i] * (1 + slip / 100)
        elif sg == "down" and entry is not None:
            ex = closes[i] * (1 - slip / 100)
            r = (ex / entry - 1) - 2 * fee / 100
            rets.append(r); equity *= 1 + r; peak = max(peak, equity); mdd = max(mdd, 1 - equity / peak); entry = None
    bh = closes[-1] / closes[50] - 1 if len(closes) > 51 else 0
    return {"trades": len(rets), "net_return_pct": round((equity - 1) * 100, 2),
            "win_rate_pct": round(100 * sum(r > 0 for r in rets) / len(rets), 1) if rets else 0,
            "max_drawdown_pct": round(mdd * 100, 2), "buy_hold_pct": round(bh * 100, 2)}

def live_gate():
    rows = db.q("SELECT * FROM trades WHERE status='closed'")
    first = db.q("SELECT min(entry_ts) t FROM trades")[0]["t"]
    days = (time.time() - first) / 86400 if first else 0
    net = sum(r["pnl_pct"] for r in rows)
    ok = len(rows) >= 20 and days >= 30 and net > 0
    return {"closed_trades": len(rows), "days_forward_tested": round(days, 1), "paper_net_pct": round(net, 2), "live_allowed": ok}

def run():
    msg = []
    for sym in config.SYMBOLS:
        try:
            cs = candles(sym)
        except (FetchError, ValueError) as e:
            return "error", str(e)[:200]
        closes = [c for _, c in cs[:-1]]  # drop the still-forming candle
        ts = cs[-2][0]
        sg = signals(closes)[-1]
        open_t = db.q("SELECT * FROM trades WHERE symbol=? AND status='open'", (sym,))
        if sg == "up" and not open_t:
            db.x("INSERT INTO trades(symbol,entry_ts,entry,status) VALUES(?,?,?,'open')", (sym, ts, closes[-1] * (1 + config.SLIPPAGE_PCT / 100)))
            msg.append(f"{sym} paper BUY")
        elif sg == "down" and open_t:
            t = open_t[0]; ex = closes[-1] * (1 - config.SLIPPAGE_PCT / 100)
            pnl = ((ex / t["entry"] - 1) - 2 * config.FEE_PCT / 100) * 100
            db.x("UPDATE trades SET exit_ts=?, exit=?, pnl_pct=?, status='closed' WHERE id=?", (ts, ex, pnl, t["id"]))
            msg.append(f"{sym} paper SELL {pnl:+.2f}%")
        bt = backtest(cs)
        db.log("trader", "info", f"{sym} backtest on last {len(cs)} candles: {bt}")
    g = live_gate()
    return "ok", (", ".join(msg) or "no signal") + f" | live gate: {g}"
