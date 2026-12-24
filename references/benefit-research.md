# Benefit research

Benefit definitions are researched live per user, never shipped.
One research pass per card product collects both the benefits and the
identity fields.

## What to collect

Per benefit: name, amount, period (monthly / quarterly / semiannual /
annual), reset rule (calendar vs card anniversary), eligible
merchants or categories, spend threshold if any, whether it is paid
outside the card account (untrackable), and the issuer's statement-
credit label wording if the terms name it.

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

## Caching and TTL

Cache definitions in the ledger with `researched_at`, `source`, and
`ttl_days` (default 90). Re-research when:

- the TTL expires (before computing an overview or alert), or
- an unknown labeled credit posts, a credit exceeds its known cap,
  or an expected credit stops posting despite a qualifying charge.

Re-verify identity fields on the same TTL — card portfolios get sold
between issuers.

## Conflicts and changes

- Conflicting amounts across sources: flag it, show both, ask.
- New benefit found at refresh: one prompt to track it (default yes).
- Benefit ended: mark `status: "ended"`, keep history, stop alerting.
- Never invent a definition to fill a gap. A product whose benefits
  cannot be verified is shown as such, with retry/skip offered.
