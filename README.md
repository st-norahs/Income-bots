# Income Bots — 6 bots, one payment-gated ledger

Rule that holds everywhere: **no work is done and nothing is delivered until an order is verified paid.**
Paid = Paystack webhook (HMAC-verified, then re-verified with Paystack for amount + currency) or you pressing "Money received" in manual mode.

| Bot | What it does | Needs from you |
|---|---|---|
| storefront | checkout page `/shop`, payment links, reconciliation | `PAYMENT_MODE`, bank details or Paystack key |
| fulfillment | produces paid deliverables, you approve, customer gets a private link | LLM key |
| leads | drafts outreach to leads you supply (`data/leads.csv`), sends only after approval | LLM key, SMTP, `OUTREACH_OFFER` |
| gigs | scans RSS feeds you choose, drafts proposals | `GIG_FEEDS`, `GIG_KEYWORDS`, LLM key |
| content | scripts grounded only in a fetched Wikipedia extract + source link | LLM key, host that can reach Wikipedia |
| trader | real exchange candles, fees + slippage, **paper only**; live stays locked until 20 closed trades, 30 days, net positive | host that can reach the exchange |

Run: `cp .env.example .env`, export the vars, `python3 server.py`, open `/`, enter ADMIN_TOKEN. Tests: `python3 -m unittest discover -s tests`.
Stdlib only, no dependencies. SQLite lives in `DB_PATH`; put it on a persistent disk.
