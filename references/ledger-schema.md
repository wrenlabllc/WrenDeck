# Ledger schema

The ledger is one JSON file per person, conforming to
`ledger.schema.json` (schema version 1). It is the only durable state
WrenDeck keeps. Validate with `scripts/validate_ledger.py`.

## Conventions

- Money is integer cents (`*_cents`). Never floats.
- Dates are ISO `YYYY-MM-DD`; timestamps are ISO date-times.
- IDs are stable slugs chosen by the agent (e.g. `example-travel`,
  `dining-credit`). They never contain account numbers.

## Structure

```
person
products[]            benefit definitions + tracked selection live here
  identity            issuing bank, co-brand partner, loyalty program,
                      network, aliases — each institution with source
                      and confidence
  image_ref           optional; user-saved card image for the
                      product (see below)
  benefits[]          amount, period, reset rule, eligible merchants,
                      credit labels, spend threshold, tracked flag,
                      untrackable flag + reason, researched_at, source,
                      ttl_days
cards[]               progress lives here, per individual card
  product_id          which product's definitions apply
  last_four           masked identifier only
  history_start       first date transaction history covers
  anniversary_date    optional; anchors anniversary-reset periods
  fee                 amount, last charged, next expected (per card)
  progress[]          per benefit, current period: claimed, remaining,
                      state, evidence transactions, and optional
                      eligible_spend_cents (spend toward a benefit's
                      spend threshold; absent = not computed, not zero)
alerts_sent[]         what was alerted, so nothing repeats; kind
                      includes `sunset` (one-time benefit-retirement
                      alert, period_end = last usable date)
declined_cards[]      connector refs the user declined to track
```

Key rules:

- **Definitions and tracked/ignored selection are product-level.**
  A second card of the same product inherits them silently.
- **Progress, fee schedule, and harvested totals are card-level.**
  `harvested_cents` is optional; absence means not computed, never
  zero (renderers label it uncomputed).
- **Every product carries an explicit `benefits` array** (`[]` for a
  detected product with no trackable benefits). Omitting it is
  invalid: consumers dereference it directly, so the validator must
  reject a missing/non-array `benefits` rather than treating it as
  empty.
- `progress.state` is one of `unused`, `partial`, `used`, `pending`
  (qualifying charge seen, credit not yet posted), `unknown`
  (period before `history_start`, untrackable, missing connector
  mapping, or anniversary reset without an anchor).
- `progress.period_start`/`period_end` are ISO dates, or **both null
  only when `state` is `unknown`** and no period can be computed
  (anniversary reset on a card without `anniversary_date`). Never
  fabricate calendar boundaries to fill them in. Any other state
  requires both dates.
- Benefit `currency` is a 3-letter code (default `USD`). Amounts in
  different currencies are never summed together; totals group by
  currency (see `matching-rules.md`).
- Benefit definitions may carry optional `effective_start` /
  `effective_end` ISO dates (within schema v1; absence means no
  known bound, existing ledgers stay valid — no version bump, no
  migration). `effective_end` is the last usable date of a benefit
  discontinued mid-period-stream: computation and rendering treat
  a benefit past its `effective_end` as ended (history kept,
  excluded from totals/alerts/To do) even if `status` still says
  `active`, and never infer a later period from the reset rule.
  `effective_end` before `effective_start` is invalid.
- Card `status` is `active` or `archived`. Archived cards keep their
  records for history but are excluded from active totals, the
  headline, the expiry task list, and alerts.
- **Custom card image is product-level.** A product may carry an
  optional `image_ref`: a user-supplied image shown on every card
  face of that product instead of the default illustration, with
  removal restoring the default. It is a local reference only,
  in exactly one of two forms: a complete inline
  `data:image/(png|jpeg|gif|webp|svg+xml);base64,…` URI (strict
  base64 payload, no other parameters), or a host-local
  identifier token (`[A-Za-z0-9][A-Za-z0-9._:/-]*`) the rendering
  host resolves from agent-local storage. Anything else —
  remote or protocol-relative URLs, whitespace, quotes,
  parentheses, or HTML-entity-encoded delimiters that could
  decode into a remote `url(…)` when interpolated into markup —
  is invalid and must never render. Renderers must not fetch an
  image over the network to draw a face, and the image is never
  sent to a server (it is user data, under the same rule as the
  ledger). Persistence mirrors the tracked selection: the
  template hands changes to the host via
  `window.WrenDeckPersistImage(product_id, image_ref)` (`null`
  on removal) when provided, otherwise keeps a
  `{product_id: image_ref_or_null}` map in localStorage
  (`wrendeck-product-images`) and re-applies it on load, where a
  `null` value is an explicit removal sentinel that deletes any
  `image_ref` present in the loaded ledger (so removal is
  durable across reloads of that ledger, not just absence of an
  override); the localStorage fallback is read only when no host
  hook exists, so a stale fallback never overrides the
  host-persisted image.
- Ignored benefits (`tracked: false`) and untrackable benefits stay in
  the ledger so search can label them; they are excluded from totals
  and alerts.
- Every definition — product-level and benefit-level alike — carries
  a non-empty `source` and a valid `researched_at` date; both are
  required, and the validator rejects a definition missing either, so
  no accepted definition is untraceable or uncheckable for freshness.
  `ttl_days` may be omitted, in which case the documented default of
  90 applies; when present it must be a positive integer. Expired TTL
  means re-research before computing.

## Versioning and migration

`schema_version` is an integer. Any change to `ledger.schema.json`
must state here whether existing ledgers remain valid, and if not,
how the agent migrates them in place (preserving tracked selections,
alerts sent, and declined cards). Version 1 is the initial schema; no
migrations yet. The optional card `anniversary_date` was added within
version 1: existing ledgers remain valid unchanged (no version bump),
and anniversary-reset benefits on cards without it compute as
`unknown` until the agent records the date. Allowing null
`period_start`/`period_end` for `unknown` progress (so that result
can be persisted) is likewise within version 1: existing ledgers
with date strings remain valid unchanged. The optional progress
`eligible_spend_cents` was also added within version 1: existing
ledgers without it remain valid (absence means eligible spend was
not computed, never zero). Requiring product/benefit `source` and
`researched_at` in the schema and validator is likewise within
version 1 (no version bump): the spec always required that
provenance, so conforming ledgers are unchanged; a ledger missing it
was already non-conforming and the agent migrates it in place by
re-researching the definition and recording source + date, preserving
tracked selections, alerts sent, and declined cards.
The optional product `image_ref` was likewise added within
version 1: existing ledgers without it remain valid unchanged
(absence means the default card-face illustration).
