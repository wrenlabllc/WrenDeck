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

## Spec-driven development

`SKILL.md` and `references/` are the spec and the source of truth for
behavior; `scripts/`, `assets/`, and tests implement it. Every
behavior change follows this order, in the same PR:

1. **Spec first.** Change the spec section that defines the behavior
   (`SKILL.md` for core rules, the relevant `references/*.md` for
   detail, `references/ledger.schema.json` for ledger shape) and cite
   the changed sections in the PR description's Spec section.
2. **Then code.** Implement exactly what the spec now says — no
   behavior that exists only in code.
3. **Then tests.** Add or update tests/fixtures that prove the new
   behavior, including the edge case that motivated it.

Code/spec drift in either direction is a review finding. If the spec
is wrong, change the spec explicitly in the same PR with the
rationale stated — never silently diverge, and never "fix" code to
match a spec statement you believe is wrong without flagging it.
Pure refactors/docs with no behavior change say so in the PR's Spec
section instead.

## Pull requests

Every PR description must include evidence, not just a summary:

- Screenshots of the overview/UI rendered from the fake sample ledger
  (never a real ledger) for any change touching the overview/UI
  assets (e.g. `assets/overview-template.html`) or the UI spec —
  before/after when behavior changes.
- For README/branding assets (e.g. a banner image) with no overview/UI
  change, embed the rendered asset itself in the PR description as
  the visual evidence; an overview screenshot does not evidence a
  branding asset and is not required for one. If the asset cannot be
  embedded directly, attach a screenshot of it rendered in context
  (e.g. the README preview).
- Test evidence: the `python3 tests/run_tests.py` result, and for
  matching/computation changes the fixture numbers before and after.
- A short "known limits / not verified" section when something could
  not be checked (e.g. a platform's structured data access).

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
8. **Spec drift.** Flag behavior changes in `scripts/`, `assets/`, or
   adapters without the corresponding spec update (`SKILL.md` /
   `references/`) and tests in the same PR, and flag any spec
   statement contradicted by the code, scripts, or template. Safe
   path: spec section first, then code, then a test proving it (see
   "Spec-driven development" above).

Also flag: tracking or asking about enrollment status; ignored or
untrackable benefits entering totals/alerts; untrackable benefits
being silently dropped instead of shown labeled; definitions without
source/date/TTL.
