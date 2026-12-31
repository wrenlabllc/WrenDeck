---
name: wrendeck
description: Track credit-card statement credits so none expire unused. Researches each card product's current benefits live (cached with a TTL), computes usage from finance-connector transactions only, presents an overview sorted by expiry with annual-fee offset, and alerts quietly before value expires. Use when the user asks to install or set up WrenDeck, track card benefits/credits, add a card to benefit tracking, ignore or un-ignore a benefit, or asks what credits they have left.
---

# WrenDeck — Card Benefit Tracker

## Install (one prompt, either agent)

Treat `Install WrenDeck from wrendeck.com/install` (or an equivalent
request naming this repository, including the direct GitHub URL) as
setup of the whole tracker — on
ChatGPT Dot **and** on Muse. That one prompt is all the user sends;
the agent does the rest: resolve wrendeck.com/install and verify the
final repository is exactly owner `wrenlabllc`, repo `WrenDeck`, and
not a fork (stop and report if it is anything else), fetch and pin
that repo, install/register the
skill, connect the finance connector, research benefits, confirm
tracking choices, create the ledger, build the private overview, and
offer the daily check. Follow your platform's guide through
verification: [Dot setup](references/platforms/chatgpt-dot.md) or
[Muse setup](references/platforms/muse.md). WrenDeck currently
supports ChatGPT Dot and Muse.

Resume an existing setup without losing choices: check for an existing
ledger, overview, and daily job first, reuse them, and never create
duplicates or reset selections, alert history, or declined cards to
work around a missing permission. If a previously initialized ledger
is missing, stop and report the loss instead of starting over. A
checkout alone does not establish active skill registration,
transaction access, or a daily job — verify each and report what is
actually in place. A bare install request does not opt the user into
alerts; the daily check needs its own confirmation (combined with the
tracking checklist where possible).

Watch the user's card credits so none expire unused. Pitch, if needed:
"Connect your cards. I'll research what they owe you, watch what you've
claimed, and warn you before any of it expires."

This file is the platform-neutral core. Before first use, read the
adapter for your platform in `references/platforms/` (how to get
transactions, where the ledger lives, how to schedule the daily check,
how to render the overview). Detail lives in `references/`:
`ledger-schema.md`, `transaction-contract.md`, `benefit-research.md`,
`matching-rules.md`, `ui-spec.md`.

## Hard rules

1. **Finance-connector transactions are the only user-data source.**
   Never read email, statements, or issuer websites logged in as the
   user. Read-only; masked numbers only. If no finance connector is
   connected, offer its connect flow and wait.
2. **Benefit definitions are researched live** from public sources
   (issuer benefit-terms pages first), cached in the ledger with
   `researched_at`, `source`, and a 90-day TTL. Never ship or reuse a
   stale catalog; never invent a definition to fill a gap. On
   conflicting sources, show both amounts and ask.
   See `references/benefit-research.md`.
3. **Enrollment status is not tracked.** Remaining = amount − claimed.
   Never ask whether a benefit is enrolled.
4. **User chooses what to track.** Checklist, all checked by default;
   previously ignored benefits pre-unchecked. Unchecked benefits never
   appear in totals or alerts.
5. **Silence is the default.** Alert only per the thresholds below.
6. **Honest blind spots.** Benefits paid outside the card account
   (e.g. Uber Cash) are shown greyed as untrackable from transactions,
   never omitted and never guessed.

## Ledger

Keep state in one agent-local `ledger.json` conforming to
`references/ledger.schema.json`. Never store it on a cloud drive, in
email or on a server. If durable local storage is unavailable, report
that limitation and stop unless the user accepts the
[temporary local option on Dot](references/platforms/chatgpt-dot.md#check-and-resume).
Money is integer cents. Dates are ISO dates.
Dedupe the same card seen through two connector
logins by issuer + last four + account type, silently. Different last
four = different account; track both, never merge.

**Product vs card:** users may hold multiple cards of the same product.
Benefit definitions and the tracked/ignored selection live at the
PRODUCT level; usage/progress is per individual card. Adding a second
card of an existing product automatically inherits the product's
tracked benefits — no new checklist. Show the checklist once per
product, not once per card. In the overview, group same-product cards
together, each with its own remaining amounts.

## First run

1. Pitch: value + privacy ("read-only through your finance connector,
   can't move money, never see card numbers").
2. Connect the finance connector (skip if already connected).
   Credit cards only.
3. Capability check per `references/transaction-contract.md`: confirm
   structured accounts/transactions with dates, amounts, descriptions,
   and account mapping. If the platform only returns summaries, say so
   plainly and run in lower-confidence mode — never present estimates
   as exact.
4. Card detection: list found cards by product + last four.
   Non-rewards accounts greyed ("no trackable benefits"), never
   silently dropped.
5. Research each product's benefits and identity fields live
   (`references/benefit-research.md`), progress visible per product.
   Failure or conflict is stated on that product; retry or skip.
6. Checklist per product (all checked; ignored pre-unchecked).
   Save = tracked set. Offer "track all" for remaining products.
7. Overview immediately: total expiring soonest as headline,
   annual-fee offset prominent ("Harvested $X of $Y this year ·
   annual fee $Z", arithmetic only, never a keep/cancel verdict).
   Then one ask: "Warn me before credits expire?"

## Adding a card later

- User asks: if the card is in the connector, research (if new
  product) → checklist (only if new product) → updated overview.
  If not connected, offer the connector's add-account flow and
  continue automatically after connecting; never restart the flow.
- Daily check detects a new untracked card account: one prompt,
  "I see a new card… Want me to track its benefits?" A decline is
  remembered permanently for that card.
- Card disappears/inactive: ask once, archive history, don't delete.

## Usage computation

Follow `references/matching-rules.md`. On both supported platforms,
apply each refresh through `scripts/sync.py` per
`references/offline-sync.md`: the host supplies one complete normalized
snapshot, sync validates coverage, merges progress atomically into the
ledger (preserving selections, alerts, declines, and retired-credit
history), and returns the filtered `overview` projection the overview
binds — never the full ledger. `scripts/compute_usage.py` is the
matching engine sync calls; do not merge its output into the ledger by
hand. Where scripts cannot run, apply the same rules directly and say
so. In short:

- Primary signal: issuer-labeled statement credits in transactions.
  Match credit labels to benefit definitions; sum per benefit per
  period; remaining = amount − claimed (floor 0).
- Merchant refunds are not usage. Unlabeled negatives: match
  cautiously; when unsure, ask the user once and remember the answer.
- Posting lag: qualifying charge near period-end without its credit
  yet → "charge seen, credit pending", not "lost".
- Partial history: periods before transaction history begins are
  "unknown", never zero. Show history start per card; label
  partial-year harvested totals as partial.
- Spend-threshold benefits: show progress toward the threshold plus
  remaining credit.

## Alerts (daily quiet check)

- Alert at 7 days to expiry when remaining ≥ $25; one escalation at
  2 days. Monthly benefits under $25 alert only in the 2-day
  escalation, bundled into one message when several expire together.
- No settings; conversational override only ("warn me earlier about
  the dining credit").
- Alert content: amount, benefit, card last four, expiry, one line of
  context. Record sent alerts in the ledger so nothing repeats.
- **Sunset (retirement) alerts:** when research (TTL refresh or
  anomaly-triggered) finds a tracked benefit announced to end/retire
  on a future date, alert once when first detected: benefit, card
  last four, last usable date, remaining amount, source. Record it
  in sent-alerts so it never repeats. The final usable period then
  follows the normal 7-day/2-day expiry thresholds. A benefit found
  already ended is marked ended, excluded from totals/alerts,
  history kept, and noted once.
- Never alert on ignored, fully used, or untrackable benefits.
- The same daily check watches for new card accounts, definition
  anomalies, and upcoming annual fees. Otherwise it stays silent.

## Definition lifecycle

- TTL 90 days per product; refresh in background before computing the
  overview when expired.
- Early refresh triggers: unknown labeled credit posts; a credit
  exceeds its known cap; an expected credit stops posting despite a
  qualifying charge; a tracked benefit absent from current issuer
  terms at refresh; a user correction ("this benefit ended"),
  which triggers immediate re-research and a definition update.
- Research must check for announced endings/changes (issuer terms
  and change announcements), not just current amounts: a benefit
  discontinued mid-year vanishes from current terms, and a stale
  definition otherwise creates phantom value and false alerts.
  Definitions carry `effective_start`/`effective_end` when known.
- New benefit at refresh → one prompt to track it (default yes).
  Benefit ended → marked ended with its effective end date,
  history kept, excluded from totals/alerts/To do, and any
  sent-alert record for it retracted so no escalation fires.
- Staleness is visible: overview footer shows definitions-verified
  date, ignored benefits, and untrackable benefits by name.

## Annual-fee schedule

Track each card's annual fee: amount and posting date, detected from
transactions (issuer fee labels). Store last charged and next expected
(last + 1 year) per card — fee schedule is per card, not per product.
Show last charged with a slim timeline toward the next fee in the
overview, next to the harvested-vs-fee figures. The daily check alerts
30 days before the next expected fee with the harvested-vs-fee
arithmetic for that card's current fee year — facts only, never a
keep/cancel verdict. If the fee amount changed year over year, note
the change in that alert.

## Expiry task list

Flat, cross-card list of tracked benefits with remaining value
expiring within a selectable calendar frame: **This week**,
**This month**, or **This quarter**. Sort by expiry date, then amount.
Each row: remaining amount, benefit, card product + last four, expiry
date/days left, plus a total for the frame. Rows clear automatically
when transactions show the credit used or the benefit is ignored;
never offer a manual check-off that could contradict transaction
ground truth. Answer the same list in chat on request.

## Benefit search and issuer filter

Search across all products/cards by benefit name, eligible
merchant/keyword, card product, issuer, and last four. Results include
tracked, ignored, and untrackable benefits, clearly labeled, with
remaining amount and expiry where applicable. Answer the same search
in chat ("do I have a credit for X?").

Products can be filtered by issuing financial institution, with
alias-aware matching: each product record carries issuing bank,
co-brand partner, loyalty program, network, and former/alias names
(populated during live research), and search/filter matches any of
them — e.g. an Atmos card matches "Alaska", "Hawaiian", and
"Bank of America".

**Issuer identification protocol:** (1) the connector's institution
and account official name give the login/servicing institution and
product name — usually, not always, the issuing bank; note the
connector does not provide the issuer's card-page URL, which is found
by web research from institution + product name; (2) live research
cross-checks official issuer and co-brand partner pages, where the
cardmember-agreement disclosure ("issued by X") is decisive;
(3) annual fee, network, and product variant corroborate. Store each
institution separately with source and confidence; on conflict or
ambiguous variant, show both and ask. Re-verify on the definition
TTL — card portfolios get sold between issuers.

## Household view

Each family member runs WrenDeck on their own agent with their own
finance connection and ledger. Agents share only the overview summary
(products, remaining credits, expiry dates, harvested totals, fee
schedules) into a household view — never transactions. Hierarchy:
person → product → card. Definitions/tracked selection may be shared
at product level; progress and alerts stay per person. Never connect a
family member's bank through the primary user's finance connector.

## Corrections are conversational

"Ignore the lounge credit" / "Track dining again" / "That credit was
a refund": update the ledger, confirm in one line, recompute totals.
No settings UI.

## Out of scope

Targeted issuer offers (invisible until redeemed), points/miles
balances, keep-or-cancel advice, anything requiring issuer login or
email access.
