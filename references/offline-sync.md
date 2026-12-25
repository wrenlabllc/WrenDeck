# Offline sync

A local host (ChatGPT Dot or Muse) supplies a validated ledger and one complete
snapshot. The command runs offline on a POSIX computer with Python 3.
It never connects accounts, researches terms, creates Pages or sends alerts.

## Input

Run `python3 scripts/sync.py --ledger PATH` with a single JSON object on
stdin. Use the [normalized transaction contract](transaction-contract.md)
with the following additional coverage information:

- `captured_at` is an ISO timestamp with the user's local UTC offset,
  recorded after the read. Its local date is the calculation date.
- `accounts` includes exactly one matching credit account per active card
  with a connector mapping (ref and last four). Exclude archived, declined
  and unrelated accounts. For each, supply `history_start` and an explicit
  `complete_through` date equal to the capture date. Declare this only
  after verifying continuous coverage and fetching all pages. An empty
  list of transactions is valid only with that evidence. A more recent
  history start makes earlier periods unknown. Unmapped cards stay unknown.
- `transactions` contains the full observed window for those accounts,
  including both posted and pending records. Never pass just a delta.
  The host must verify coverage; the command cannot detect omitted rows
  inside a window declared complete.

## Commit and output

Validate the local ledger before and after calculation. Reject stale
snapshots, mismatched account sets, bad dates, noninteger cents and
malformed records before replacing the ledger. Merge by stable card ID,
keeping only schema-supported progress fields and preserving archived
history, selections, alerts and declines. Set `updated_at` to the capture
timestamp.

When a connector's history starts after the beginning of an ended
benefit's final period, keep the saved progress and evidence for that
same card, benefit and exact period. A shorter window cannot disprove
an earlier credit. If a partial window proves a higher claimed floor,
keep that new observation as unknown. Full coverage replaces the
saved record, including corrections. Never carry history into a different
period or into active totals, alerts or tasks. Active benefits with
incomplete coverage remain unknown.

An identical replay at that timestamp is a no-op. Conflicting results
at the same instant fail. Use a fresh capture after ledger edits.
Serialize writers and replace the ledger atomically with owner-only access.

On success stdout contains JSON with `as_of`, `expiring_by_currency_and_date`
and `overview` (the products and cards required by the template). This
private display projection excludes owner, connector IDs, credit labels,
sources, transaction evidence, alerts and declines. It does include each
product's local `image_ref` when present (a complete inline
`data:image/…;base64,…` URI or a host-local identifier token, per
`ledger-schema.md`) so a user-saved card image survives refresh on hosts
that support it; the ref is local-only, is never fetched over the
network, and a host that cannot resolve it renders the default card
face. Treat the projection as sensitive. Pass only `overview` to the
template — never the full ledger. On error the command
returns nonzero; ignore any partial output. A lost response after commit
can be recovered by replaying the identical snapshot.
