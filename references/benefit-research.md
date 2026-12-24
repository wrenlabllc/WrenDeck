# Benefit research

Benefit definitions are researched live per user, never shipped.
One research pass per card product collects both the benefits and the
identity fields.

## What to collect

Per benefit: name, amount, period (monthly / quarterly / semiannual /
annual), reset rule (calendar vs card anniversary), eligible
merchants or categories, spend threshold if any, whether it is paid
outside the card account (untrackable), the issuer's statement-
credit label wording if the terms name it, and the benefit's
**effective start/end dates** (`effective_start` / `effective_end`)
whenever the issuer states them — a benefit can be discontinued
mid-year, and the final usable period is the one containing
`effective_end`, never a later period inferred from the reset rule.

Per product identity: issuing bank, co-brand partner, loyalty
program, network, former/alias names. These power alias-aware search
and issuer filtering (an Atmos card must match "Alaska", "Hawaiian",
and "Bank of America").

## Sources, in order

1. Issuer benefit-terms pages and cardmember agreements (official).
2. Co-brand partner pages for partner-funded benefits.
3. Reputable secondary summaries only to locate official pages or
   corroborate — never as the sole source for an amount.

The finance connector gives institution + product name; it does not
give the issuer's card-page URL. Find that URL by searching
institution + product name, then verify on the official site.

## Issuer identification

1. Connector institution + account official name: login/servicing
   institution and product name — usually, not always, the issuing
   bank.
2. Official issuer/partner pages: the cardmember-agreement disclosure
   ("issued by X") is decisive for the issuing bank.
3. Annual fee, network, and product variant corroborate the exact
   product when names are similar.

Store each institution separately with `source` and `confidence`.
On conflict or ambiguous variant, show both candidates and ask —
never pick silently.

## Check for endings and changes, not just current amounts

Current terms alone miss discontinued benefits: a credit removed
mid-year simply stops appearing, and stale definitions keep
generating phantom remaining value and false expiry alerts. Every
research pass must therefore also check for **announced endings and
changes**: issuer change announcements and updated benefit terms,
plus reputable reporting of discontinuations, amount changes,
renames, and newly added benefits. For each tracked benefit,
confirm it still exists in current issuer terms; a benefit absent
from current terms at refresh is an anomaly (below), not proof by
itself — corroborate the ending and its effective date before
marking it ended. Record announced future changes (end dates,
amount changes, new eligibility rules) with their effective dates
so computation can apply them when they take effect.

## Caching and TTL

Cache definitions in the ledger with `researched_at`, `source`, and
`ttl_days` (default 90). Re-research when:

- the TTL expires (before computing an overview or alert),
- an unknown labeled credit posts, a credit exceeds its known cap,
  or an expected credit stops posting despite a qualifying charge,
- a tracked benefit is absent from current issuer terms at refresh, or
- the user corrects a definition (e.g. "this benefit ended") — a user
  correction triggers immediate re-research of that product and a
  definition update in the same pass; never keep alerting on a
  definition the user has flagged while waiting for the TTL.

Re-verify identity fields on the same TTL — card portfolios get sold
between issuers.

## Conflicts and changes

- Conflicting amounts across sources: flag it, show both, ask.
- New benefit found at refresh: one prompt to track it (default yes).
- Benefit announced to retire (sunset): when a research pass first
  finds a tracked benefit with a future `effective_end`, alert the
  user once — benefit, card last four, last usable date, remaining
  amount, source — and record a `sunset` entry in `alerts_sent` so
  it never repeats. The final usable period follows the normal
  7-day/2-day expiry thresholds.
- Benefit ended: mark `status: "ended"` with `effective_end` set to
  the last usable date, keep history, and exclude it from totals,
  alerts, and the expiry task list. Retract/annotate any sent-alert
  record for it so no escalation fires. A benefit whose
  `effective_end` has passed is treated as ended even if its stored
  status still says active. Note an already-ended benefit to the
  user once when first detected.
- Never invent a definition to fill a gap. A product whose benefits
  cannot be verified is shown as such, with retry/skip offered.
