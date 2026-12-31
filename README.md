<p align="center">
  <img src="assets/banner.svg" alt="WrenDeck — never let a card credit expire" width="100%">
</p>

**Never let a card credit expire unused.**

## Start (one prompt, either agent)

Send this one message to your agent — ChatGPT Dot or Muse. No file
upload is needed; that prompt is all you send.

> Install WrenDeck from wrendeck.com/install

Your agent does the rest: it resolves wrendeck.com/install, verifies
the redirect lands on this exact repo (owner `wrenlabllc`, repo
`WrenDeck`, not a fork — and stops if it does not), fetches and pins it, installs the
skill, connects your cards through its finance connector (Finances on
Dot, Plaid on Muse), researches each product's benefits, asks you to
confirm what to track and whether to enable a daily check, then builds
your private WrenDeck overview and links to it. Sending the same
prompt again resumes the existing setup without losing choices — it
never creates a duplicate ledger, dashboard, or daily check, and a
missing ledger stops the refresh instead of starting over.

**For Dot** — Read [the skill](SKILL.md) and follow the
[setup guide](references/platforms/chatgpt-dot.md) through the first
sync, private dashboard and optional daily check. If the dashboard has
no Refresh button, ask Dot to refresh WrenDeck in the same chat. Use
that chat to save any preview-only changes. This workflow is
experimental. Dot can run a pinned copy from GitHub when permanent
skill registration is unavailable. If only temporary private storage
is available, Dot asks before using it. Cleanup can erase tracking
choices and alert history.

**For Muse** — Read [the skill](SKILL.md) and follow the
[setup guide](references/platforms/muse.md) through the first sync,
private overview Space and optional daily check.

Premium credit cards bundle hundreds of dollars a year in statement
credits — dining, travel, streaming, shopping — each with its own amount,
period, and expiry. Most people lose some of it simply because nothing
tells them what is left and when it vanishes. WrenDeck is an agent skill
that watches those credits for you.

## How it works

WrenDeck is not an app with a server. It is a skill folder
(`SKILL.md` + references + templates) that you give to your personal AI
agent. The agent does the work with tools it already has:

1. **Transactions are the ground truth.** Your agent reads linked-card
   transactions through its finance connector (for example Plaid). That
   is the only user data WrenDeck uses — no email, no statements, no
   logging into issuer websites as you.
2. **Benefit definitions are researched live.** When you add a card
   product, the agent looks up its current benefits from public issuer
   sources, caches them in your ledger with the source, research date,
   and a 90-day TTL, and re-researches when the cache expires. WrenDeck
   ships **no benefit catalog** — definitions are always current and
   always cite where they came from.
3. **You choose what to track.** Benefits are presented as a checklist,
   everything checked by default. Uncheck anything you do not care
   about; ignored benefits never appear in totals or alerts.
4. **Usage is computed, not self-reported.** Issuer-labeled statement
   credits in your transactions prove what you have claimed. Remaining
   value is amount minus claimed, per card, per period.
5. **One overview, quiet alerts.** The overview leads with the total
   value expiring soonest and how much you have harvested against each
   card's annual fee. A daily check stays silent unless meaningful
   value is about to expire (7 days out if $25+ remains, one escalation
   at 2 days).

Enrollment status is deliberately not tracked: unused value is unused
value whether or not you enrolled.

## Privacy model

- Your ledger (cards, benefit definitions, computed usage) lives in
  your own agent's workspace. There is no WrenDeck server and no
  WrenDeck account.
- The finance connector is read-only and exposes masked card numbers
  only. WrenDeck never sees full card numbers and cannot move money.
- Public research queries contain card product names only — never
  account identifiers.
- Household view (optional): each family member runs WrenDeck on their
  own agent with their own finance connection. Only overview summaries
  (products, remaining credits, expiry dates, harvested totals, fee
  schedules) are shared between agents — never transactions.

## Install / use

WrenDeck supports two agents. Each needs a finance connector that can
read linked-card transactions.

- **Muse** — use the [install message](#start-one-prompt-either-agent)
  above. See [setup and recovery](references/platforms/muse.md).
- **ChatGPT Dot** — use the same install message. See
  [setup and recovery](references/platforms/chatgpt-dot.md).

On first run the agent detects your cards, researches each product's
benefits, shows the tracking checklist, and builds your overview from
`assets/overview-template.html` with your own ledger.

## Repository layout

| Path | What it is |
| --- | --- |
| `SKILL.md` | Platform-neutral core skill instructions |
| `references/` | Ledger schema, transaction contract, research/matching/UI rules |
| `references/platforms/` | Thin per-platform adapters |
| `assets/overview-template.html` | Standalone overview frontend template |
| `assets/sample-ledger.json` | Clearly fake sample ledger |
| `scripts/compute_usage.py` | Deterministic usage computation (stdlib only) |
| `scripts/sync.py` | Apply a verified transaction snapshot to the local ledger and prepare the overview |
| `scripts/validate_ledger.py` | Ledger validation (stdlib only) |
| `tests/` | Fixtures and tests with fake data |

## Status

v0.1 — early. Usage computation is proven against American Express
cards, whose statement credits are cleanly labeled in transaction data.
Other issuers' labeling is less verified; the matching rules degrade
honestly and ask rather than guess.

Known blind spots, shown in the overview as untrackable rather than
hidden:

- Benefits paid outside the card account (for example Uber Cash
  deposited into a rideshare account) never appear in card
  transactions.
- Targeted issuer offers are invisible until redeemed.
- Points/miles balances are out of scope.

## Contributing

WrenDeck is spec-driven: `SKILL.md` and `references/` are the source
of truth for behavior. A behavior change updates the spec section
first, then the code, then tests proving it — all in the same PR,
with the spec sections cited in the PR description. See `AGENTS.md`
for the full rules, including PR evidence requirements.

## License

MIT — see `LICENSE`. Copyright (c) 2026 WrenLab LLC.
