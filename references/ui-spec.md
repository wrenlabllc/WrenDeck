# Overview UI spec

The overview is the key moment: open it and instantly see, across all
cards, what is unused and about to vanish. Numbers first, minimal
prose. `assets/overview-template.html` is the reference rendering;
each platform renders the same content natively.

## Layout

- **Hero headline:** total tracked value expiring soonest, with the
  date ("$X expiring by Mar 31"), plus the WrenDeck lockup: flat
  plump-wren-on-two-cards mark beside the two-tone "WrenDeck"
  wordmark, with a faint wren watermark in the hero. A Refresh
  control appears only when the host provides
  `window.WrenDeckRequestRefresh()` (the host recomputes from the
  finance connector and reloads the ledger); the template itself
  never fetches transactions or sends data anywhere.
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
  •••• last four, expiring amount. Within each product group,
  collapsed cards tuck behind the expanded one as compact card
  faces (no benefit panel) with a disclosure control
  (`aria-expanded`); the card with the soonest expiring tracked
  value starts expanded and the others start collapsed (a product
  with no live expiring value expands its first card). Toggling a
  card shows/hides its panel, and expand/collapse choices persist
  across re-renders as a UI-only `{card_id: expanded}` map in
  localStorage (`wrendeck-expanded`) — never the ledger, and
  separate from the tracked-selection persistence below.
  Expand/collapse is animated smoothly with fixed layering: the
  card face is pinned above the benefit panel for the whole
  transition (explicit z-index, face over panel), the panel slides
  solidly out from under the face on expand (tucked under it from
  the first frame) and slides back under it on collapse (released
  only when the collapse finishes). The panel must never paint
  over the face mid-transition and then snap underneath — in
  particular, no opacity fade on the panel, since a fading element
  forms its own stacking context and flips layer order when the
  fade ends. The panel's tucked styles (negative top margin,
  extra top padding clearing the face overlap) must be the
  *effective* styles of an expanded card panel: generic panel
  styles must not override them by cascade order or specificity,
  and clearing the inline animation styles at the end of an
  expand must land on those same computed values, not snap to
  different ones. The transition's starting layout (collapsed on
  expand, full height on collapse) must be committed — layout
  forced after applying the starting styles, target styles applied
  in a later frame — so the browser cannot coalesce start and
  target into one style change and skip the slide. Card ids are
  opaque ledger strings: locating a card's panel must not
  interpolate the id into a CSS selector (an id containing a
  quote would make the selector invalid and the toggle throw);
  compare the panel's stored id value instead, so any id the
  ledger accepts can expand and collapse.
- **Custom card image (per product):** the user may save their own
  image for a card product; it is stored at the product level
  (shared by every card of that product, like definitions and the
  tracked selection), replaces the default card-face illustration
  on all of the product's card faces — including faces of a
  product with no trackable benefits — and can be removed to
  restore the default. Removal is durable only through the host
  hook: `window.WrenDeckPersistImage(product_id, null)` writes
  the removal back to `ledger.json`, so the reloaded projection
  no longer carries the old `image_ref`. Without a host hook a
  removal is a local preview only (see Host data contract): the
  ledger wins, so reloading a ledger that still carries the old
  `image_ref` brings the image back — the localStorage removal
  marker never deletes a ledger image. The
  expiring-amount strip and face text stay readable over the
  image via a scrim. The image is user-supplied and local-only:
  it is never sent to a server, and a remote image URL is never
  fetched to render a face. Only a complete, strictly-formed
  inline `data:image/…;base64,…` URI renders directly; anything
  else (including entity-encoded delimiters that could decode
  into a remote `url(…)`) must not render, and the ref is
  escaped for its HTML/CSS context (see `ledger-schema.md` for
  the `image_ref` field and persistence). Uploads are validated
  against the supported formats (`png`, `jpeg`, `gif`, `webp`,
  `svg+xml`) before anything is changed or persisted: the file
  picker offers only those types, and an unsupported file (e.g.
  BMP or AVIF) or a data URI that fails the strict form is
  rejected with visible feedback, the previous image stays in
  place, and nothing is handed to the host persistence hook or
  the localStorage fallback. The add/replace control is keyboard
  reachable and activatable: the file input stays in keyboard
  navigation (visually hidden, never `display:none`) with a
  visible focus indication on its label, so Tab reaches it and
  keyboard activation opens the picker.
- **Per card, expanded:** harvested-vs-fee capsule, fee line
  ("Fee $Y · charged Nov 6") with a slim 12-segment month-tick
  timeline toward the next fee, benefit rows, and fully-used benefits
  collapsed to one line. The timeline renders whenever the next fee
  date is known (`fee.next_expected`; the fee-year start is
  `fee.last_charged`, or 12 months before `next_expected` when only
  that is known): one segment per month of the fee year, filled for
  each whole month elapsed toward the next fee, with the next-fee
  date labeled. A fully-used benefit (`state: "used"`, zero
  remaining) renders as a single compact completed line — name,
  claimed amount, "used" label — with no capsule row and no
  days-left or urgency pill, since nothing is left to claim.
- **Capsule bars:** thick gradient capsule per benefit; remaining
  amount in white at the end of the fill, label outside (dark text
  on the pale track) when the fill is too short — never white text
  on the unfilled background. No circular knobs (they look
  draggable).
- **Spend-threshold benefits** show the requirement and
  eligible-spend progress (`progress.eligible_spend_cents`) alongside
  remaining credit; if eligible spend was not computed, say so —
  never render it as zero or omit the requirement.
- **Fee offset is prominent,** never a footer: "Harvested $X of $Y
  this year · annual fee $Z". Arithmetic only, no verdict. Partial
  history is labeled partial. Absent `harvested_cents` means not
  computed: render "Harvested not computed", never "Harvested $0".

## Host data contract

The overview binds **only** the filtered `overview` projection returned
by `scripts/sync.py` (see `offline-sync.md`) — never the full ledger.
Connector account references, transaction evidence, credit labels,
definition sources, alerts, and declines must not reach the rendered
page or its stored data. The projection includes each product's local
`image_ref` when present so saved card images survive refresh.

Hosts embedding the template must, before it starts:

- Replace the embedded fake sample ledger and its initial sample call
  with the user's projection; sample data must never display as if
  real.
- Serialize inline JSON safely (escape `<` as `\u003c`) and run the
  template in an isolated script scope so its globals cannot collide
  with the host viewer's.
- Wire `window.WrenDeckPersist(selection)`,
  `window.WrenDeckPersistImage(product_id, image_ref)`, and
  `window.WrenDeckRequestRefresh()` to host actions that write back to
  `ledger.json` (selection map → product `tracked` flags; image ref or
  removal `null` → product `image_ref`; refresh → re-sync and reload
  the projection), serialized with other ledger writes. The ledger is
  the source of truth: browser/localStorage state is a fallback read
  only when no host hook exists, and even then it only fills values
  the loaded ledger lacks — a stored selection applies only where a
  benefit carries no boolean `tracked`, a stored image only where a
  product carries no `image_ref`, and a stored image-removal marker
  never deletes a ledger image. On any conflict the ledger wins and
  the overview reloads from it. Unwired changes are labeled local
  previews, never promised as saved.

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
  template keeps the map in localStorage (`wrendeck-selection`) as a
  local preview. The localStorage fallback is read only when no host
  hook exists, and on load it fills only benefits whose loaded
  ledger value lacks a boolean `tracked` — a stale fallback must
  never override the selection already in the loaded ledger, so
  reloading the ledger always resolves a conflict in its favor.
- **Search** — across benefit name, merchant/keyword, product, issuer,
  last four; ignored and untrackable results labeled with remaining
  amount and expiry where applicable. One shared predicate for every
  tab, including What I track: multiword queries match word-by-word
  (every word must hit), and merchant keywords and the product's
  cards' last fours match in the checklist exactly as in Overview,
  so a benefit found by search can be toggled without clearing it.
- **Issuer filter chips** — scope Overview, To do, and What I track,
  including the hero headline and aggregates (a filtered view never
  advertises another issuer's value); alias-aware (issuing bank,
  co-brand partner, program, network, aliases all match).
- **Ended benefits** — a benefit with `status: "ended"` or past
  its `effective_end` is history, not available value: excluded
  from the headline, aggregates, To do, and alerts, retained in
  Overview greyed and labeled "ended" with its end date.
- **Retiring (sunsetting) benefits** — a tracked benefit with a
  future `effective_end` is still live value (counted normally,
  final period bounded by `effective_end`) but is labeled with an
  amber "retiring · last usable <date>" pill in Overview, To do,
  search results, and What I track, so the retirement is visible
  before the final period expires. The label is an additional
  badge alongside the existing state indicator — it never
  replaces or suppresses the ignored, starts-<date> (future
  `effective_start`), expired, credit-pending, used, unknown, or
  days-left pill, nor the remaining amount or expiry; the compact
  fully-used row likewise shows the retiring badge beside its
  "used" pill; once
  `effective_end` passes it becomes the greyed "ended" history
  label above.
- **Not-yet-available benefits** — a benefit whose
  `effective_start` is still in the future is not usable value
  yet: excluded from the headline, aggregates, To do, and
  alerts (mirroring computation), retained in Overview labeled
  with its start date.
- **Expired progress** — a benefit whose current period has already
  ended is history, not available value: excluded from the headline,
  aggregates, and To do (whose frames are bounded below by today),
  retained in Overview greyed and labeled "expired".
- **No-benefit cards** — a detected card whose product has no benefit
  definitions still renders, greyed, labeled "no trackable
  benefits", so it is distinguishable from an undetected account.

## Sample data

The embedded fake sample ledger (mirrored in
`assets/sample-ledger.json`) exercises the design end to end:
multiple products/issuers with co-brand aliases, two cards of one
product, a no-benefit product, tracked/ignored/untrackable/
spend-threshold/retiring/ended benefits, and a partial-history
card. It is obviously fake (Example Bank, 4242-style last fours,
example.com sources) and is the data PR screenshots render from.

## Honesty footer

Definitions-verified date, ignored benefits by name, untrackable
benefits by name, and — for every card whose totals are partial —
its history-start date labeled partial (e.g. "•••• 4242 history
from 2026-02-07 (partial)"), so the covered portion of the fee year
is explicit.
