# Muse acceptance checks

Use a dedicated clean Muse setup and one message. This is a manual
test plan. Passing local tests alone doesn't verify the Muse
surfaces (skill discovery, Space actions, cron).

## Start clean while keeping Plaid

1. Leave the user's Plaid connection intact. Use a Muse workspace with
   no existing WrenDeck skill (`~/workspace/custom-skills/wrendeck/`),
   checkout, ledger (`~/workspace/wrendeck/`), overview Space, or
   daily-check cron. A new conversation alone is insufficient —
   workspace files, Spaces, schedules, and memory may carry over.
2. If prior state exists, stop the clean-install test. Do not delete,
   overwrite, unshare, or pause existing work to force a pass. Use an
   isolated workspace or report this as a resume test. If shared state
   can't be excluded, record that limitation. Never copy existing
   financial state into a test directory.
3. Use fabricated connector data where possible. With a live Plaid
   connection, obtain the owner's permission first. Keep financial
   data and private links, screenshots, logs, and paths out of issue
   reports. Record only capability outcomes and synthetic examples in
   public evidence.

## Install and repeat

- Before merge, send only
  `Install https://github.com/wrenlabllc/WrenDeck/tree/<branch>` and
  verify the resolved commit matches the PR head. After merge, use
  `Install WrenDeck from wrendeck.com/install` and verify the agent
  resolves the redirect and checks the final repo is exactly owner
  `wrenlabllc`, repo `WrenDeck`, not a fork. Test shorthand
  `Install wrenlabllc/WrenDeck` separately in a clean workspace. No
  other setup hints, uploads, or paths. Record prompts for permission
  or preferences separately from any required technical instructions.
- Check that setup pins the commit, runs `python3 tests/run_tests.py`
  before live data, installs the skill where discovery finds it (or
  honestly reports that it could not), resumes after Plaid connection
  or checklist confirmation, reports missing history honestly, and
  creates one private ledger and one private overview Space with the
  expected tracked totals. Declining alerts must leave scheduling off
  on a fresh install; a bare install prompt must not enable them.
- Verify the Space binds only sync's `overview` projection: no
  connector account references, transaction evidence, credit labels,
  sources, alerts, or declines in Space data; the embedded sample is
  replaced before first display. Verify checklist toggles and a saved
  product card image write back to `ledger.json` and survive reload
  and refresh, and that stale browser/localStorage choices never
  override the ledger.
- With scheduling authorized, verify one daily check (default 9 AM
  local), its timezone, and that its body carries the pinned commit,
  ledger/Space targets, silence rule, and missing-ledger stop rule —
  and no financial data. Interrupt after Space creation, then repeat
  the same install prompt. Confirm existing ledger, Space, cron,
  exclusions, declined cards, alerts, saved images, and history
  survive, with no duplicate Space or job.
- In a fresh conversation ask "Which of my card credits expire next?"
  Verify Muse uses the same setup without a repo hint. Distinguish
  native skill discovery from recalled preferences or saved files.
- Observe a real unattended run without manually triggering it. Check
  fresh Plaid access, later ledger timestamp, same Space update, and
  no routine success message. Using fabricated data only, replay and
  delay a check; verify no duplicate alert or older overview
  overwrite. Simulate `needs_reauth`/partial coverage in a mock and
  verify stale labeling without replacing a good snapshot with zeros
  or declaring a dishonest `complete_through`.
- Simulate a missing or read-only ledger and an unverifiable checkout
  separately. Each must stop the refresh without replacing the
  ledger, overwriting the overview, or sending a benefit alert.
- At test end, identify any test-owned schedules, Space, skill copy,
  and files. Agree on cleanup with the owner. Leave unrelated state
  and Plaid alone.
