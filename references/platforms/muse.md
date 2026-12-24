# Platform adapter — Muse

- **Transactions:** Plaid connector. Structured accounts and
  transactions (dates, amounts, descriptions, masked last four) —
  normalize per `../transaction-contract.md`. Plaid amount sign:
  positive = outflow, negative = inflow, matching the contract.
  Consent is read-only; note its expiry date to the user.
- **Ledger:** `~/workspace/wrendeck/ledger.json` in the user's
  workspace — agent-local storage only, never a cloud drive, email,
  or any server. Alerts-sent record lives inside the ledger.
- **Daily check:** a scheduled cron task (quiet; delivers only on
  actionable expiry, annual-fee heads-up, new card, or definition
  anomaly). Refresh definitions past TTL and recompute before
  alerting.
- **Overview:** build a private Space from
  `../../assets/overview-template.html` and `../ui-spec.md`, wired to
  the ledger, with a persisted per-product "What I track" checklist
  and a refresh action that recomputes from Plaid. The template is a
  reference rendering — the agent builds the user's private Space and
  equivalent data actions; nothing is shared by default.
- **Household view:** family members' Muses connect and share overview
  summaries only, per SKILL.md.
