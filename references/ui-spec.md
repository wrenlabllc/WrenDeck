# Overview UI spec

The overview is the key moment: open it and instantly see, across all
cards, what is unused and about to vanish. Numbers first, minimal
prose. `assets/overview-template.html` is the reference rendering;
each platform renders the same content natively.

## Layout

- **Hero headline:** total tracked value expiring soonest, with the
  date ("$X expiring by Mar 31"), plus the WrenDeck wordmark.
  Amounts are formatted in each benefit's own currency; when several
  currencies expire, headline/product/To-do totals list each currency
  separately (e.g. "$30 + €50") and never sum across currencies or
  assume `$` for non-USD. Archived cards are excluded from the
  headline, aggregates, and To do (shown greyed/labeled in Overview
  history only).
  Single deep-petrol accent `#006D77` on neutrals; amber/red reserved
  for urgency pills only. No rainbow per-benefit colors.
- **Product groups:** top level is card products (product name +
  issuing bank), each with a quiet expiring aggregate. Inside, the
  actual cards.
- **Wallet-stack cards:** each card looks like a physical card —
  deep-petrol face (shade varies by product), product name, bank,
  •••• last four, expiring amount. Collapsed cards tuck behind the
  expanded one. The card with the soonest expiring value starts
  expanded; expand/collapse choices persist.
- **Per card, expanded:** harvested-vs-fee capsule, fee line
  ("Fee $Y · charged Nov 6") with a slim 12-segment month-tick
  timeline toward the next fee, benefit rows, and fully-used benefits
  collapsed to one line.
- **Capsule bars:** thick gradient capsule per benefit; remaining
  amount in white at the end of the fill, label outside when the fill
  is too short. No circular knobs (they look draggable).
- **Fee offset is prominent,** never a footer: "Harvested $X of $Y
  this year · annual fee $Z". Arithmetic only, no verdict. Partial
  history is labeled partial.

## Tabs and tools

- **Overview** — as above.
- **To do** — flat cross-card expiry task list with This week /
  This month / This quarter calendar frames, through-date and total
  per frame, rows sorted by expiry then amount. No manual check-off;
  rows clear from transaction evidence or ignoring.
- **What I track** — per-product checklist, all checked by default,
  persisted. This is where ignored benefits are changed. Toggling
  updates the selection for every card of that product and totals
  everywhere immediately; untrackable benefits are shown labeled
  "can't track" and are not toggleable. Persistence stores only the
  selection map `{product_id: {benefit_id: tracked}}` — never the
  ledger, which is financial data: the host receives it via
  `window.WrenDeckPersist(selection)` when provided, otherwise the
  template keeps the map in localStorage (`wrendeck-selection`) and
  re-applies it on load.
- **Search** — across benefit name, merchant/keyword, product, issuer,
  last four; ignored and untrackable results labeled with remaining
  amount and expiry where applicable.
- **Issuer filter chips** — scope Overview, To do, and What I track,
  including the hero headline and aggregates (a filtered view never
  advertises another issuer's value); alias-aware (issuing bank,
  co-brand partner, program, network, aliases all match).
- **Expired progress** — a benefit whose current period has already
  ended is history, not available value: excluded from the headline,
  aggregates, and To do (whose frames are bounded below by today),
  retained in Overview greyed and labeled "expired".
- **No-benefit cards** — a detected card whose product has no benefit
  definitions still renders, greyed, labeled "no trackable
  benefits", so it is distinguishable from an undetected account.

## Honesty footer

Definitions-verified date, ignored benefits by name, untrackable
benefits by name, and history-start dates where totals are partial.
