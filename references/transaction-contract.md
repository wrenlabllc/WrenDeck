# Normalized transaction contract

Every platform adapter must turn its finance connector's data into
this shape before matching runs. The matching engine
(`scripts/compute_usage.py` and `matching-rules.md`) only ever sees
normalized JSON — never raw connector payloads.

## Accounts

```json
{
  "accounts": [
    {
      "ref": "acct-1",
      "issuer": "Example Bank",
      "product": "Example Travel Rewards Card",
      "official_name": "Example Travel Rewards Card",
      "last_four": "4242",
      "account_type": "credit",
      "history_start": "2026-01-01"
    }
  ]
}
```

- `ref` — opaque connector account reference, stable across reads.
- `issuer` — connector institution name (login/servicing institution;
  usually, not always, the issuing bank — see the issuer
  identification protocol in `benefit-research.md`).
- `product` / `official_name` — connector product names, verbatim.
- `last_four` — masked identifier only. Never request or store more.
- `history_start` — earliest date transactions cover. Periods before
  it are "unknown", never zero.

## Transactions

```json
{
  "transactions": [
    {
      "account_ref": "acct-1",
      "date": "2026-02-10",
      "amount_cents": -5000,
      "description": "EXAMPLE DINING CREDIT",
      "merchant": null,
      "status": "posted"
    }
  ]
}
```

- `amount_cents` — signed integer cents. **Positive = charge/outflow,
  negative = credit/refund/inflow.** Adapters must convert whatever
  sign convention the connector uses into this one.
- `description` — connector description verbatim; issuer credit labels
  live here and are the primary matching signal.
- `merchant` — normalized merchant name if the connector provides one,
  else `null`.
- `status` — `posted` or `pending`. Pending transactions may inform
  "credit pending" state but do not prove a claim.

## First-run capability check

Before promising exact numbers, verify and report:

1. Account count and that each card account maps to a product +
   last four.
2. Transaction count and date coverage per account
   (`history_start` to today).
3. That transactions carry exact dates, amounts, and descriptions —
   not just category summaries.

## Honest degradation

If a platform's finance access returns only conversational summaries
(spending by category, subscription lists) rather than structured
transactions, the agent must say so plainly and degrade:

- Benefits can still be researched and listed.
- Usage becomes lower-confidence: label figures as estimates, never
  exact remaining amounts.
- Expiry alerts may still fire on schedule, worded as "may still have
  $X" rather than asserting it.

Never fabricate transaction-level precision the connector did not
provide.
