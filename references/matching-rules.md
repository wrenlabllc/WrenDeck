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
  separately; alert only if the threshold is reachable in the period.

## Partial history

If `period_start` is before the card's `history_start`, the period is
`unknown`, not zero. Harvested totals covering partial history are
labeled partial, with the history start date shown.

## Harvested vs annual fee

Harvested = sum of labeled credits claimed in the current fee year
(or calendar year if no fee date is known). Compare against the
card's annual fee as arithmetic only — never a keep/cancel verdict.

## Totals

Overview and alert totals include only tracked, trackable, active
benefits. Ignored and untrackable benefits are excluded from totals
but remain searchable and labeled.
