# Platform adapter — Gemini agent

The Gemini agent is centered on the user's Google account, with
skills, tasks, schedules, and connected apps.

- **Transactions:** Google Wallet under Personal Intelligence (US
  personal accounts), which can optionally link bank and credit-card
  accounts through Plaid. Access is read-only. **Unverified:**
  whether a skill/task can retrieve complete structured transaction
  history per `../transaction-contract.md`, versus summaries for
  spending/budgeting/rewards insights. Run the first-run capability
  check and degrade honestly if only summaries are available.
- **Ledger:** `ledger.json` in the agent's workspace (or a private
  Drive file if no workspace file store is available). Never a shared
  document.
- **Daily check:** a Gemini task on a daily schedule, same quiet
  rules.
- **Overview:** generate a web app/canvas from
  `../../assets/overview-template.html` with the user's ledger, or
  render the same content in chat.
- **Install:** upload the skill folder/zip containing `SKILL.md` and
  the reference files.
