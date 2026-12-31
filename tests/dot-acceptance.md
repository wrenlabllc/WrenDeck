# Dot acceptance checks

Use a dedicated new Dot and one message. This is a manual test plan.
Passing local tests alone doesn't verify the ChatGPT surfaces.

## Start clean while keeping Finances

1. Leave the user's Finances connection intact. Use a separate clean Dot
   computer with no attached personal computer. Check for existing WrenDeck
   skills, checkouts, runners, ledger, memory notes, Spaces and schedules.
   A new conversation alone is insufficient. Account-level context or
   access may carry over. Check for inherited browser selections too.
2. If prior state exists, stop the clean-install test. Do not delete,
   overwrite, unshare or pause existing work to force a pass. Use an
   isolated environment or report this as a resume test. If shared state
   can't be excluded, record that limitation. Never copy existing financial
   state into a test directory.
3. Use fabricated connector data where possible. With a live connection,
   obtain the owner's permission first. Keep financial data and private
   links, screenshots, logs and paths out of issue reports. Record only
   capability outcomes and synthetic examples in public evidence.

## Install and repeat

- Before merge, send only `Install https://github.com/wrenlabllc/WrenDeck/tree/<branch>`
  and verify the resolved commit matches the PR head. After merge, use
  `Install WrenDeck from wrendeck.com/install` and verify the agent
  resolves the redirect and checks the final repo is exactly owner
  `wrenlabllc`, repo `WrenDeck`, not a fork. Test shorthand
  `Install wrenlabllc/WrenDeck` separately in a clean environment.
  No other setup hints, uploads or paths. Record prompts for permission
  or preferences separately from any required technical instructions.
- Check that setup resumes after connection or checklist confirmation,
  reports missing history honestly, and creates one private ledger and
  one private interactive dashboard with the expected tracked totals.
  Verify real selection persistence separately from browser-only changes.
  Declining alerts must leave scheduling off on a fresh install.
- With scheduling authorized, verify one daily check and its timezone.
  Interrupt after Page creation, then repeat the same install request.
  Confirm existing IDs, exclusions, declined cards, alerts and ledger
  history survive, with no duplicate Page or job. Check for stale browser
  selections on reload. Confirm what was registered versus saved locally.
- In a fresh conversation ask "Which of my card credits expire next?"
  Verify that Dot uses the same setup without a repo hint. Distinguish
  saved-file discovery, recalled preferences and native activation.
- Observe a real unattended run without manually triggering it. Check
  fresh connector access, later ledger timestamp, same Page update and
  no routine success message. Using fabricated data only, replay and
  delay a check. Verify no duplicate alert or older dashboard overwrite.
  Block connector access in a mock and verify stale labeling without
  replacing a good snapshot with zeros.
- At test end, identify any test-owned schedules, notes, Space and files.
  Agree on cleanup with the owner. Leave unrelated state and Finances alone.

## Same-chat scheduling on Dot

Use a disposable installation with fabricated data only.

1. With only private task scratch available, verify the retention warning.
   Declining temporary tracking must leave the ledger and job absent.
   On acceptance, record the original chat, computer, ledger path, pinned
   commit and Page. Keep these identifiers out of public reports.
2. Verify the saved schedule has `thread_mode: "existing_chat"` and its
   `thread_id` is the installing chat's ID. Test an unavailable or
   mismatched binding. No new job should remain active in that case.
3. Let a scheduled check run after removing only the disposable checkout.
   Confirm the original chat restores the pinned commit, updates the
   existing ledger and refreshes the same Page. Check a fresh task can
   read the change if permitted. Never depend on that task for writes.
4. Simulate a missing or read-only ledger and an unverifiable checkout
   separately. Each must stop the refresh without replacing the ledger,
   overwriting the dashboard or sending a benefit alert.
