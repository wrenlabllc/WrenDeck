# Matching rules — computing usage from transactions

Input: normalized transactions (`transaction-contract.md`) plus ledger
definitions. Output: per-card, per-benefit progress for the current
period. `scripts/compute_usage.py` is the reference implementation;
platforms that cannot run scripts apply these rules directly.

## Periods

Calendar periods unless the definition says anniversary reset:
monthly = calendar month, quarterly = calendar quarter, semiannual =
Jan–Jun / Jul–Dec, annual = calendar year. `period_end` is the expiry
date shown to the user.

Anniversary-reset periods tile from the card's `anniversary_date` in
steps of the period length (an annual benefit anchored 2026-06-15 runs
Jun 15 – Jun 14). If the card has no `anniversary_date`, the period is
unsupported: report the benefit `unknown` with no period dates rather
than substituting calendar boundaries.

Computation is as of a date (`--as-of`, default today): only
transactions dated on or before that date count, even when a later
transaction falls inside the same benefit period. A historical
snapshot must never incorporate future credits or eligible spend.

## Claimed amount, in priority order

1. **Issuer-labeled statement credits (primary).** Negative
   transactions whose description contains one of the benefit's
   `credit_labels` (case-insensitive substring). Claimed = sum of
   absolute values, capped at the benefit amount. This is verified
   clean for Amex; other issuers vary.
2. **Merchant-charge fallback.** If no labeled credit is found but
   positive charges at `eligible_merchants` exist in the period, the
   benefit is `pending`: claimed is reported as the lesser of eligible
   spend and the benefit amount, clearly labeled as awaiting the
   credit. Never present fallback numbers as proven claims.
3. Otherwise claimed = 0, state `unused`.

Remaining = amount − claimed, floored at 0. State is `used` when
remaining is 0 via labeled credits, `partial` when some labeled credit
posted but value remains.

## Guardrails

- **Merchant refunds are not usage.** A negative transaction from a
  merchant (not an issuer credit label) never counts as claimed.
- Unlabeled negatives that match nothing: ignore for computation; if
  one looks like a benefit credit, ask the user once and remember the
  label in the definition.
- A labeled credit exceeding the known cap is a definition anomaly:
  trigger early re-research (see `benefit-research.md`).
- Pending transactions do not prove claims.
- Spend-threshold benefits: track eligible spend toward the threshold
  separately and persist it as `progress.eligible_spend_cents` so
  the overview can show threshold progress (absent = not computed,
  never zero); the merchant fallback claims
  nothing until eligible spend reaches `spend_threshold_cents`, then
  the full credit is `pending`. Alert only if the threshold is
  reachable in the period. When eligible spend cannot be computed —
  no `connector_account_ref` mapping, an anniversary-reset benefit
  with no anchor, or an untrackable benefit — omit
  `eligible_spend_cents` entirely; emitting `0` would falsely claim
  the transactions were evaluated and none qualified.
- Ended benefits (`status: "ended"`, or past their
  `effective_end` date) stay in the ledger for history but never
  enter expiring totals, the headline, the expiry task list, or
  alerts. The final usable period is the one containing
  `effective_end`, bounded by it: the computed `period_end` is
  `min(reset period end, effective_end)`, expiring totals and
  expiry windows key on that bounded date (so the final 7-day /
  2-day windows fire before the benefit disappears), and
  transactions after `effective_end` never count. Computing
  after retirement retains that final bounded period instead of
  generating a later reset period. Symmetrically, a benefit
  before its `effective_start` is not yet available: it never
  enters totals, and its first usable period is bounded below
  by `effective_start`.
- Archived cards (`status: "archived"`) likewise keep history but
  never enter active totals, the headline, the expiry task list, or
  alerts.
- A card with no `connector_account_ref` mapping has unknowable
  usage: every benefit computes `unknown`, never `unused` with exact
  remaining. An empty transaction list is evidence only when the
  mapping exists.

## Partial history

If `period_start` is before the card's `history_start`, the period is
`unknown`, not zero — even when some labeled credits are visible,
since earlier ones may be missing; claimed is then a floor, remaining
is not exact, and the benefit stays out of expiring totals. Harvested
totals covering partial history are labeled partial, with the history
start date shown.

## Harvested vs annual fee

Harvested = sum of labeled credits claimed in the current fee year
(or calendar year if no fee date is known). Compare against the
card's annual fee as arithmetic only — never a keep/cancel verdict.
`harvested_cents` is optional in the ledger: absence means the total
was not computed, never zero, and renderers must label it uncomputed
rather than substituting `$0` (a schema-valid ledger may carry credit
evidence with no harvested total yet).

## Totals

Overview and alert totals include only tracked, trackable, active
benefits on active (non-archived) cards with known state. Ignored
and untrackable benefits are excluded from totals but remain
searchable and labeled.

Totals are grouped by benefit `currency` (default `USD`); amounts in
different currencies are never summed or converted.
`scripts/compute_usage.py` emits `expiring_by_currency_and_date` and
`headlines_by_currency` as the canonical grouped totals, each
benefit carrying its `currency`. The legacy `expiring_by_date` /
`headline` fields are single-currency conveniences only: with more
than one currency expiring they are empty/`null`, and consumers must
use the grouped fields.
