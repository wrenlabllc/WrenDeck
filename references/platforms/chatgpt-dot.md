# Platform adapter — ChatGPT dot

A dot is a persistent personal agent with its own cloud computer,
memory, connected apps, and scheduled work, so WrenDeck runs
agent-locally the same way as on Muse — no hosted plugin or MCP
server required, and no other user's financial data is ever held.

- **Transactions:** ChatGPT Finances (US), which connects financial
  accounts through Plaid and can access balances and transactions.
  **Unverified:** whether a skill or scheduled task can retrieve the
  complete structured transaction history (exact dates, amounts,
  descriptions, account mapping) that `../transaction-contract.md`
  requires, versus conversational summaries. Run the first-run
  capability check and degrade honestly if only summaries are
  available.
- **Ledger:** `ledger.json` on the dot's own computer, in the
  skill's working folder — agent-local storage only. Never copy it
  to Drive, email, or any other server; if no durable agent-local
  store is available, report durable tracking unavailable instead.
- **Daily check:** the dot's scheduled work, same quiet rules.
- **Overview:** generate/host the overview from
  `../../assets/overview-template.html` with the user's ledger, or
  render the same content in chat if no persistent surface is
  available. The cleanest persistent frontend surface on this
  platform is not yet verified.
- **Install:** add this folder as a skill (SKILL.md + references +
  assets). Exact package-install path and plan support to be
  confirmed per user.
