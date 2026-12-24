# WrenDeck repository guidance

WrenDeck is an open-source agent skill (SKILL.md + references + assets +
scripts) that tracks credit-card statement credits from finance-connector
transactions. It is platform-neutral: one core, thin adapters per agent
platform under `references/platforms/`.

## Working in this repo

- Core rules live in `SKILL.md`; detail belongs in `references/`. Keep
  SKILL.md tight and instructional.
- Money is integer cents everywhere (`amount_cents`). Dates are ISO
  `YYYY-MM-DD`.
- Scripts are Python 3 standard library only — no pip installs, no
  network access.
- Run `python3 tests/run_tests.py` before proposing changes.
- Sample/fixture data must be obviously fake (Example Bank, 4242-style
  last fours, example.com sources).

## Code Review Rules

Flag each of the following as a review finding. Safe paths are given so
fixes stay small.

1. **Personal/financial data.** Flag real names, emails, card numbers
   or real last-fours, real transaction descriptions, balances, or
   amounts copied from a real ledger, and any sample/fixture data that
   is not obviously fake. Safe path: fabricated examples only
   (Example Bank, 4242-style last fours, example.com sources).
2. **Shipped benefit catalog.** Flag any catalog, playbook, or
   hard-coded benefit definitions for real card products. Definitions
   must be researched live per user from public issuer sources and
   cached with source + date + 90-day TTL. Safe path: generic
   research instructions in `references/benefit-research.md`, never
   product data.
3. **Ledger schema changes.** Flag changes to
   `references/ledger.schema.json` without a `schema_version` bump
   decision and migration notes in `references/ledger-schema.md`
   (preserving tracked selections, alerts sent, declined cards).
4. **Matching-rule changes.** Flag changes to
   `references/matching-rules.md` or `scripts/compute_usage.py`
   without updated fixtures and expected numbers in `tests/`, with
   `python3 tests/run_tests.py` passing.
5. **Forbidden data paths.** Flag any code or instruction that reads
   email or statements, logs into issuer websites as the user, or
   sends user financial data (ledger, transactions) to a server.
   Finance-connector transactions are the only user-data source;
   household view shares overview summaries only. Safe path: keep all
   state in the user's local ledger.
6. **Keep/cancel verdicts.** Flag any recommendation to keep or cancel
   a card. Annual-fee and harvested output is arithmetic facts only.
7. **Manual check-off.** Flag any state that lets a user manually mark
   a benefit used/done in a way that can contradict transaction
   ground truth. Expiry rows clear only from transaction evidence or
   ignoring the benefit.

Also flag: tracking or asking about enrollment status; ignored or
untrackable benefits entering totals/alerts; untrackable benefits
being silently dropped instead of shown labeled; definitions without
source/date/TTL.
