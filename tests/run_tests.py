#!/usr/bin/env python3
"""WrenDeck tests — plain asserts, stdlib only.

Run: python3 tests/run_tests.py   (also collectable by pytest)
"""
import copy
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date

ROOT = pathlib.Path(__file__).resolve().parent.parent


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


compute_usage = load_module("compute_usage", ROOT / "scripts" / "compute_usage.py")
validate_ledger = load_module("validate_ledger", ROOT / "scripts" / "validate_ledger.py")

LEDGER = json.loads((ROOT / "assets" / "sample-ledger.json").read_text(encoding="utf-8"))
FIXTURE = json.loads(
    (ROOT / "tests" / "fixtures" / "transactions.json").read_text(encoding="utf-8"))
EXPECTED = json.loads(
    (ROOT / "tests" / "fixtures" / "expected-overview.json").read_text(encoding="utf-8"))


def test_sample_ledger_valid():
    assert validate_ledger.validate(LEDGER) == []


def test_validator_catches_bad_ledger():
    bad = copy.deepcopy(LEDGER)
    bad["cards"][0]["last_four"] = "42"
    bad["products"][0]["benefits"][0]["period"] = "weekly"
    bad["cards"][0]["product_id"] = "nope"
    errors = validate_ledger.validate(bad)
    assert len(errors) >= 3, errors


def test_compute_usage_matches_expected():
    result = compute_usage.compute(
        LEDGER, FIXTURE["transactions"], date.fromisoformat(EXPECTED["as_of"]))
    assert result["headline"] == EXPECTED["headline"], result["headline"]
    assert result["expiring_by_date"] == EXPECTED["expiring_by_date"]
    for card in result["cards"]:
        for benefit in card["benefits"]:
            key = f"{card['card_id']}/{benefit['benefit_id']}"
            want = EXPECTED["benefits"][key]
            for field, value in want.items():
                assert benefit[field] == value, (key, field, benefit[field], value)


def test_refund_and_pending_do_not_count():
    # Fixture has a merchant refund and a pending labeled credit; dining
    # claimed must come only from the posted labeled credit.
    result = compute_usage.compute(LEDGER, FIXTURE["transactions"], date(2026, 2, 15))
    dining = result["cards"][0]["benefits"][0]
    assert dining["claimed_cents"] == 2000
    assert len(dining["evidence"]) == 1


def test_period_bounds():
    assert compute_usage.period_bounds("quarterly", date(2026, 2, 15)) == (
        date(2026, 1, 1), date(2026, 3, 31))
    assert compute_usage.period_bounds("semiannual", date(2026, 8, 1)) == (
        date(2026, 7, 1), date(2026, 12, 31))
    assert compute_usage.period_bounds("monthly", date(2026, 2, 15)) == (
        date(2026, 2, 1), date(2026, 2, 28))


def benefit_of(result, card_id, benefit_id):
    card = next(c for c in result["cards"] if c["card_id"] == card_id)
    return next(b for b in card["benefits"] if b["benefit_id"] == benefit_id)


def test_ended_benefit_excluded_from_totals():
    ledger = copy.deepcopy(LEDGER)
    ledger["products"][0]["benefits"][0]["status"] = "ended"  # dining
    result = compute_usage.compute(ledger, FIXTURE["transactions"], date(2026, 2, 15))
    dining = benefit_of(result, "card-example-4242", "dining-credit")
    assert dining["status"] == "ended"  # retained for history
    # Dining excluded; Mar 31 is grocery-only (2 cards x 4000).
    assert result["expiring_by_date"].get("2026-03-31") == 8000
    assert result["headline"] == {
        "amount_cents": 1500, "by": "2026-02-28", "currency": "USD"}


def test_effective_end_past_is_ended_despite_active_status():
    # Motivating edge case: benefit discontinued mid-year; stored
    # status still active, reset rule would infer a later period.
    ledger = copy.deepcopy(LEDGER)
    dining = ledger["products"][0]["benefits"][0]
    dining["effective_end"] = "2026-01-31"
    result = compute_usage.compute(ledger, FIXTURE["transactions"], date(2026, 2, 15))
    entry = benefit_of(result, "card-example-4242", "dining-credit")
    assert entry["status"] == "ended"  # retained for history
    # Dining excluded; Mar 31 is grocery-only (2 cards x 4000).
    assert result["expiring_by_date"].get("2026-03-31") == 8000
    assert result["headline"] == {
        "amount_cents": 1500, "by": "2026-02-28", "currency": "USD"}


def test_validator_rejects_inverted_effective_dates():
    ledger = copy.deepcopy(LEDGER)
    b = ledger["products"][0]["benefits"][0]
    b["effective_start"], b["effective_end"] = "2026-06-01", "2026-01-01"
    errors = validate_ledger.validate(ledger)
    assert any("effective_end before effective_start" in e for e in errors), errors


def test_anniversary_reset_uses_anchor():
    assert compute_usage.period_bounds(
        "annual", date(2026, 2, 15), reset="anniversary",
        anchor=date(2025, 6, 15)) == (date(2025, 6, 15), date(2026, 6, 14))
    assert compute_usage.period_bounds(
        "quarterly", date(2026, 2, 15), reset="anniversary",
        anchor=date(2025, 6, 15)) == (date(2025, 12, 15), date(2026, 3, 14))
    # No anchor: unsupported, never calendar boundaries.
    assert compute_usage.period_bounds(
        "annual", date(2026, 2, 15), reset="anniversary") == (None, None)

    ledger = copy.deepcopy(LEDGER)
    ledger["products"][1]["benefits"][0]["reset"] = "anniversary"
    result = compute_usage.compute(ledger, FIXTURE["transactions"], date(2026, 2, 15))
    airline = benefit_of(result, "card-sample-9876", "airline-fee-credit")
    assert airline["state"] == "unknown"
    assert airline["period_start"] is None and airline["period_end"] is None
    assert "2026-12-31" not in result["expiring_by_date"]

    ledger["cards"][1]["anniversary_date"] = "2025-06-15"
    ledger["cards"][1]["history_start"] = "2025-01-01"  # covers the period
    assert validate_ledger.validate(ledger) == []
    result = compute_usage.compute(ledger, FIXTURE["transactions"], date(2026, 2, 15))
    airline = benefit_of(result, "card-sample-9876", "airline-fee-credit")
    assert (airline["period_start"], airline["period_end"]) == (
        "2025-06-15", "2026-06-14")
    assert result["expiring_by_date"]["2026-06-14"] == 6000


def test_spend_threshold_gates_merchant_fallback():
    ledger = copy.deepcopy(LEDGER)
    benefit = ledger["products"][1]["benefits"][0]  # $100 airline credit
    benefit["amount_cents"] = 5000
    benefit["spend_threshold_cents"] = 100000  # requires $1,000 spend
    txns = [{"account_ref": "sample-acct-2", "amount_cents": 5000,
             "date": "2026-02-09", "description": "SAMPLE AIRLINES",
             "merchant": "Sample Airlines", "status": "posted"}]
    result = compute_usage.compute(ledger, txns, date(2026, 2, 15))
    airline = benefit_of(result, "card-sample-9876", "airline-fee-credit")
    assert airline["state"] == "unused"
    assert airline["claimed_cents"] == 0
    assert airline["remaining_cents"] == 5000
    assert airline["eligible_spend_cents"] == 5000
    assert result["expiring_by_date"]["2026-12-31"] == 5000

    txns[0]["amount_cents"] = 100000  # threshold met
    result = compute_usage.compute(ledger, txns, date(2026, 2, 15))
    airline = benefit_of(result, "card-sample-9876", "airline-fee-credit")
    assert airline["state"] == "pending"
    assert airline["claimed_cents"] == 5000
    assert airline["remaining_cents"] == 0


def test_partial_history_stays_unknown_with_evidence():
    ledger = copy.deepcopy(LEDGER)
    ledger["cards"][0]["history_start"] = "2026-02-01"  # quarter began Jan 1
    result = compute_usage.compute(ledger, FIXTURE["transactions"], date(2026, 2, 15))
    dining = benefit_of(result, "card-example-4242", "dining-credit")
    assert dining["state"] == "unknown"
    assert dining["claimed_cents"] == 2000  # observed floor, not exact
    # 4242 excluded; Mar 31 is 4243 dining+grocery only.
    assert result["expiring_by_date"].get("2026-03-31") == 9000


def test_validator_requires_progress_array():
    bad = copy.deepcopy(LEDGER)
    del bad["cards"][0]["progress"]
    errors = validate_ledger.validate(bad)
    assert any("progress is required" in e for e in errors), errors
    bad["cards"][0]["progress"] = {}
    errors = validate_ledger.validate(bad)
    assert any("progress is required" in e for e in errors), errors


def test_supported_platforms_match_install_docs():
    adapters = {path.stem for path in (ROOT / "references/platforms").glob("*.md")}
    assert adapters == {"chatgpt-dot", "muse"}
    for filename in ("SKILL.md", "README.md"):
        text = (ROOT / filename).read_text(encoding="utf-8")
        assert set(re.findall(r"references/platforms/([\w-]+)\.md", text)) == adapters


def test_platform_adapters_never_fall_back_to_external_ledger_storage():
    # Forbidden data path: no adapter may instruct uploading the ledger
    # to Drive/email/a server; agent-local or report unavailable.
    for adapter in (ROOT / "references/platforms").glob("*.md"):
        text = adapter.read_text(encoding="utf-8")
        assert "agent-local" in text, adapter.name
        assert "private\n  Drive" not in text and "Drive file" not in text, adapter.name


def test_unknown_progress_null_period_dates_persist():
    ledger = copy.deepcopy(LEDGER)
    prog = ledger["cards"][0]["progress"][0]
    prog.update(period_start=None, period_end=None, state="unknown")
    assert validate_ledger.validate(ledger) == []
    # Null dates with a known state, or only one null, are invalid.
    prog["state"] = "partial"
    assert validate_ledger.validate(ledger)
    prog.update(state="unknown", period_end="2026-03-31")
    assert validate_ledger.validate(ledger)
    # Schema agrees: nulls allowed, conditional on unknown.
    schema = json.loads((ROOT / "references" / "ledger.schema.json").read_text(
        encoding="utf-8"))
    progress = schema["$defs"]["progress"]
    assert progress["properties"]["period_start"]["type"] == ["string", "null"]
    assert progress["allOf"], "schema must condition null dates on unknown"


def test_missing_connector_mapping_is_unknown_not_unused():
    ledger = copy.deepcopy(LEDGER)
    del ledger["cards"][0]["connector_account_ref"]
    result = compute_usage.compute(ledger, FIXTURE["transactions"], date(2026, 2, 15))
    dining = benefit_of(result, "card-example-4242", "dining-credit")
    assert dining["state"] == "unknown"
    assert dining["claimed_cents"] == 0
    # 4242 excluded; Mar 31 is 4243 dining+grocery only.
    assert result["expiring_by_date"].get("2026-03-31") == 9000
    # The mapped card still computes exactly.
    airline = benefit_of(result, "card-sample-9876", "airline-fee-credit")
    assert airline["state"] == "pending" and airline["remaining_cents"] == 6000


def test_mixed_currencies_grouped_never_summed():
    ledger = copy.deepcopy(LEDGER)
    # Dining becomes EUR 50 quarterly; airline stays USD.
    ledger["products"][0]["benefits"][0]["currency"] = "EUR"
    result = compute_usage.compute(ledger, [], date(2026, 2, 15))
    assert result["expiring_by_currency_and_date"] == {
        "EUR": {"2026-03-31": 10000},
        "USD": {"2026-02-28": 3000, "2026-03-31": 8000,
                "2026-06-30": 15000, "2026-12-31": 10000}}
    assert result["headlines_by_currency"]["EUR"] == {
        "amount_cents": 10000, "by": "2026-03-31", "currency": "EUR"}
    # No combined legacy total across currencies.
    assert result["expiring_by_date"] == {} and result["headline"] is None
    dining = benefit_of(result, "card-example-4242", "dining-credit")
    assert dining["currency"] == "EUR"
    # Single currency keeps the legacy shape.
    result = compute_usage.compute(LEDGER, [], date(2026, 2, 15))
    # Enriched sample: two travel cards, retiring grocery, hotel
    # spend-threshold, ended store credit excluded.
    assert result["expiring_by_date"] == {
        "2026-02-28": 3000, "2026-03-31": 18000,
        "2026-06-30": 15000, "2026-12-31": 10000}
    assert result["headline"]["currency"] == "USD"


def test_archived_card_excluded_from_active_totals():
    ledger = copy.deepcopy(LEDGER)
    for card in ledger["cards"]:
        if card["product_id"] == "example-travel":
            card["status"] = "archived"
    result = compute_usage.compute(ledger, FIXTURE["transactions"], date(2026, 2, 15))
    dining = benefit_of(result, "card-example-4242", "dining-credit")
    assert dining["remaining_cents"] == 3000  # history retained
    card = next(c for c in result["cards"] if c["card_id"] == "card-example-4242")
    assert card["status"] == "archived"
    assert "2026-03-31" not in result["expiring_by_date"]
    assert result["headline"] == {
        "amount_cents": 15000, "by": "2026-06-30", "currency": "USD"}


def run_template_js(extra, tz="Australia/Sydney"):
    """Run the template's script under Node with a minimal DOM stub."""
    if not shutil.which("node"):
        return None
    html = (ROOT / "assets" / "overview-template.html").read_text(encoding="utf-8")
    script = re.search(r"<script>(.*)</script>", html, re.S).group(1)
    stub = """
const __els = {};
globalThis.window = globalThis;
globalThis.document = {
  getElementById: (id) => __els[id] ??= { textContent: "", innerHTML: "",
    hidden: false, addEventListener() {}, setAttribute() {} },
  querySelectorAll: () => [],
};
"""
    proc = subprocess.run(
        ["node"], input=stub + script + "\n" + extra,
        capture_output=True, text=True,
        env={**os.environ, "TZ": tz}, timeout=30)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


def test_template_sample_provenance():
    out = run_template_js("""
for (const p of SAMPLE_LEDGER.products) {
  if (!p.source?.startsWith("https://example.com/")) throw new Error("product source");
  for (const b of p.benefits) {
    if (!b.source?.startsWith("https://example.com/")) throw new Error(b.id + " source");
    if (!b.researched_at || b.ttl_days !== 90) throw new Error(b.id + " research meta");
  }
}
console.log("ok");
""")
    if out is not None:
        assert out.strip() == "ok"


def test_template_untrackable_without_progress_stays_visible():
    out = run_template_js("""
const data = JSON.parse(JSON.stringify(SAMPLE_LEDGER));
data.cards[0].progress = data.cards[0].progress
  .filter((p) => p.benefit_id !== "rideshare-cash");
loadLedger(data);
const row = rows().find((r) => r.benefit.id === "rideshare-cash");
if (!row) throw new Error("untrackable row vanished");
if (!benefitRow(row, false).includes("can't track")) throw new Error("unlabeled");
if (!$("footer").textContent.includes("Rideshare cash"))
  throw new Error("missing from honesty footer: " + $("footer").textContent);
console.log("ok");
""")
    if out is not None:
        assert out.strip() == "ok"


def test_template_ended_and_pending_unknown_labels():
    out = run_template_js("""
const data = JSON.parse(JSON.stringify(SAMPLE_LEDGER));
data.products[0].benefits[0].status = "ended";
data.cards[0].progress[0].state = "pending";
loadLedger(data);
const dining = rows().find((r) => r.benefit.id === "dining-credit");
if (isLive(dining)) throw new Error("ended benefit is live");
if (!benefitRow(dining, false).includes("ended")) throw new Error("no ended label");
if (!benefitRow(dining, false).includes("credit not posted"))
  throw new Error("pending not qualified");
const rideshare = rows().find((r) => r.benefit.id === "rideshare-cash");
const html = benefitRow(rideshare, false);
if (!html.includes("unknown") || html.includes(" claimed"))
  throw new Error("unknown rendered as proven: " + html);
console.log("ok");
""")
    if out is not None:
        assert out.strip() == "ok"


def test_template_frame_end_calendar_dates():
    # East of UTC, early morning: the frame end must still be the
    # calendar last day, and a benefit expiring that day is included.
    out = run_template_js("""
const end = frameEndIso("month", new Date(2026, 1, 15, 8, 0));
if (end !== "2026-02-28") throw new Error("frame end " + end);
if (!("2026-02-28" <= end)) throw new Error("last-day expiry excluded");
if (frameEndIso("quarter", new Date(2026, 1, 15, 8, 0)) !== "2026-03-31")
  throw new Error("quarter end");
console.log("ok");
""")
    if out is not None:
        assert out.strip() == "ok"


def test_template_archived_card_and_currency_formatting():
    out = run_template_js("""
todayOverride = "2026-02-15";
const data = JSON.parse(JSON.stringify(SAMPLE_LEDGER));
data.products[0].benefits[0].currency = "EUR";
loadLedger(data);
const dining = rows().find((r) => r.benefit.id === "dining-credit");
if (!benefitRow(dining, false).includes("€30"))
  throw new Error("EUR not formatted in its currency: " + benefitRow(dining, false));
// Headline is soonest expiry (streaming, Feb 28) in USD; EUR dining
// is grouped separately by date, never summed into it.
if ($("headline").textContent !== "$15")
  throw new Error("headline currency: " + $("headline").textContent);
for (const c of data.cards)
  if (c.product_id === "example-travel") c.status = "archived";
loadLedger(data);
if (isLive(dining)) throw new Error("archived card benefit is live");
if (!benefitRow(dining, false).includes("archived"))
  throw new Error("no archived label");
if ($("headline").textContent.includes("€"))
  throw new Error("archived value in headline: " + $("headline").textContent);
console.log("ok");
""")
    if out is not None:
        assert out.strip() == "ok"


def test_template_checklist_toggle_persists_selection_only():
    out = run_template_js("""
todayOverride = "2026-02-15";
const store = {};
globalThis.localStorage = {
  getItem: (k) => store[k] ?? null,
  setItem: (k, v) => { store[k] = v; },
};
const data = JSON.parse(JSON.stringify(SAMPLE_LEDGER));
// Second card of the same product: selection is per product.
const card2 = JSON.parse(JSON.stringify(data.cards[0]));
card2.id = "card-example-9876"; card2.last_four = "9876";
data.cards.push(card2);
loadLedger(data);
tab = "track"; render();
const html = $("content").innerHTML;
if (!html.includes('data-track="example-travel|dining-credit" checked'))
  throw new Error("tracked benefit not checked: " + html);
if (!html.includes('data-track="example-travel|lounge-credit">'))
  throw new Error("ignored benefit should render unchecked");
if (!html.includes('data-track="sample-airlines|rideshare-cash" disabled')
    || !html.includes("can't track"))
  throw new Error("untrackable not labeled non-toggleable");
if ($("headline").textContent !== "$15")
  throw new Error("headline: " + $("headline").textContent);
// Toggle off: both cards' dining leaves totals immediately.
setTracked("example-travel", "dining-credit", false);
if (rows().some((r) => r.benefit.id === "dining-credit" && isLive(r)))
  throw new Error("ignored dining still live on some card");
if ($("headline").textContent !== "$15")
  throw new Error("headline after ignore: " + $("headline").textContent);
// Only the selection map persisted — no ledger/financial data.
const saved = JSON.parse(store["wrendeck-selection"]);
if (saved["example-travel"]["dining-credit"] !== false
    || saved["example-travel"]["lounge-credit"] !== false
    || "rideshare-cash" in (saved["sample-airlines"] || {})
    || JSON.stringify(saved).includes("4242"))
  throw new Error("persisted selection wrong: " + JSON.stringify(saved));
// Ledger wins: stored false must not override a fresh ledger's
// tracked=true on reload (stale fallback, no host hook).
const fresh = JSON.parse(JSON.stringify(SAMPLE_LEDGER));
loadLedger(fresh);
if (fresh.products[0].benefits[0].tracked !== true)
  throw new Error("stale stored selection overrode ledger");
// Host hook receives the selection map instead of localStorage.
let hooked = null;
window.WrenDeckPersist = (sel) => { hooked = sel; };
setTracked("example-travel", "dining-credit", true);
if (hooked?.["example-travel"]?.["dining-credit"] !== true)
  throw new Error("host hook not called with selection");
if ($("headline").textContent !== "$15")
  throw new Error("headline after re-track: " + $("headline").textContent);
console.log("ok");
""")
    if out is not None:
        assert out.strip() == "ok"


def test_template_expired_progress_excluded_but_retained():
    out = run_template_js("""
todayOverride = "2026-12-01";  // sample dining period ended 2026-03-31
loadLedger(JSON.parse(JSON.stringify(SAMPLE_LEDGER)));
const dining = rows().find((r) => r.benefit.id === "dining-credit");
if (!isExpired(dining) || isLive(dining))
  throw new Error("expired dining still live");
if ($("headline").textContent.includes("$30"))
  throw new Error("expired value in headline: " + $("headline").textContent);
const overview = $("content").innerHTML;
if (!overview.includes("Dining credit") || !overview.includes("expired"))
  throw new Error("expired row not retained/labeled in Overview");
tab = "todo"; frame = "month"; render();
const todo = $("content").innerHTML;
if (todo.includes("Dining credit") || /-[0-9]+ days/.test(todo))
  throw new Error("expired row in To do: " + todo);
console.log("ok");
""")
    if out is not None:
        assert out.strip() == "ok"


def test_template_empty_benefits_card_stays_visible():
    out = run_template_js("""
todayOverride = "2026-02-15";
const data = JSON.parse(JSON.stringify(SAMPLE_LEDGER));
data.products.push({ id: "plain-debit", name: "Example Plain Card",
  identity: { issuing_bank: { name: "Example Bank" }, aliases: [] },
  source: "https://example.com/plain", researched_at: "2026-01-05",
  ttl_days: 90, benefits: [] });
data.cards.push({ id: "card-plain-1111", product_id: "plain-debit",
  last_four: "1111", account_type: "credit", history_start: "2026-01-01",
  harvested_cents: 0, progress: [] });
loadLedger(data);
const html = $("content").innerHTML;
if (!html.includes("Example Plain Card") || !html.includes("1111")
    || !html.includes("no trackable benefits"))
  throw new Error("empty-benefits card vanished: " + html);
tab = "track"; render();
if (!$("content").innerHTML.includes("No trackable benefits"))
  throw new Error("empty product missing from checklist");
console.log("ok");
""")
    if out is not None:
        assert out.strip() == "ok"


def test_template_issuer_filter_scopes_headline_and_todo():
    out = run_template_js("""
todayOverride = "2026-02-15";
const data = JSON.parse(JSON.stringify(SAMPLE_LEDGER));
data.products[0].benefits = data.products[0].benefits.slice(0, 1);
data.cards[0].progress = data.cards[0].progress.slice(0, 1);
// Other issuer, same expiry date, $40 remaining vs Example Bank $30.
const other = JSON.parse(JSON.stringify(data.products[0]));
other.id = "other-travel"; other.name = "Other Travel Card";
other.identity.issuing_bank.name = "Other Example Bank";
other.benefits[0].id = "other-dining";
data.products.push(other);
const card2 = JSON.parse(JSON.stringify(data.cards[0]));
card2.id = "card-other-5555"; card2.product_id = "other-travel";
card2.last_four = "5555";
card2.progress[0].benefit_id = "other-dining";
card2.progress[0].claimed_cents = 1000;
card2.progress[0].remaining_cents = 4000;
data.cards.push(card2);
loadLedger(data);
if (!$("headline").textContent.includes("$120"))
  throw new Error("unfiltered headline: " + $("headline").textContent);
issuer = "Other Example Bank"; render();
if (!$("headline").textContent.includes("$40")
    || $("headline").textContent.includes("$120"))
  throw new Error("issuer headline: " + $("headline").textContent);
tab = "todo"; frame = "quarter"; render();
const todo = $("content").innerHTML;
if (!todo.includes("$40") || todo.includes("Example Travel Rewards"))
  throw new Error("issuer To do not scoped: " + todo);
console.log("ok");
""")
    if out is not None:
        assert out.strip() == "ok"


def test_template_round4_host_threshold_footer_capsule():
    out = run_template_js("""
todayOverride = "2026-02-15";
const store = { "wrendeck-selection": JSON.stringify(
  { "example-travel": { "dining-credit": false } }) };
globalThis.localStorage = {
  getItem: (k) => store[k] ?? null,
  setItem: (k, v) => { store[k] = v; },
};
// Host hook present: stale fallback must not override host ledger.
window.WrenDeckPersist = () => {};
const data = JSON.parse(JSON.stringify(SAMPLE_LEDGER));
data.products[0].benefits[0].spend_threshold_cents = 100000;
data.cards[0].progress[0].eligible_spend_cents = 5000;
data.cards[0].harvested_partial = true;
data.cards[0].history_start = "2026-02-07";
loadLedger(data);
setExpanded("card-example-4242", true);  // 4243 expands by default
if (data.products[0].benefits[0].tracked !== true)
  throw new Error("stale fallback overrode host-persisted selection");
let html = $("content").innerHTML;
if (!html.includes("requires $1,000 eligible spend")
    || !html.includes("$50 spent so far"))
  throw new Error("threshold progress not shown: " + html);
// Dining is 60% remaining: label inside at fill end, not right edge.
if (!html.includes('class="amt in" style="left:calc(60% - 10px)"'))
  throw new Error("capsule label not at fill end: " + html);
if (!$("footer").textContent.includes("history from 2026-02-07 (partial)"))
  throw new Error("partial history_start missing: " + $("footer").textContent);
// Eligible spend absent: requirement shown, honestly not computed.
delete data.cards[0].progress[0].eligible_spend_cents;
data.cards[0].progress[0].remaining_cents = 500;  // 10% fill
render();
html = $("content").innerHTML;
if (!html.includes("eligible spend not computed"))
  throw new Error("absent eligible spend not labeled: " + html);
// Short fill: label outside with dark-text class.
if (!html.includes('class="amt out" style="left:calc(10% + 10px)"'))
  throw new Error("short-fill label not outside: " + html);
console.log("ok");
""")
    if out is not None:
        assert out.strip() == "ok"


def test_validator_eligible_spend_cents():
    ledger = copy.deepcopy(LEDGER)
    ledger["cards"][0]["progress"][0]["eligible_spend_cents"] = 5000
    assert validate_ledger.validate(ledger) == []
    ledger["cards"][0]["progress"][0]["eligible_spend_cents"] = -1
    assert any("eligible_spend_cents" in e
               for e in validate_ledger.validate(ledger))


def test_eligible_spend_omitted_when_uncomputable():
    # No connector mapping: unknown, and eligible spend absent (not 0),
    # so persisting the result keeps "not computed" distinct.
    ledger = copy.deepcopy(LEDGER)
    del ledger["cards"][0]["connector_account_ref"]
    result = compute_usage.compute(ledger, FIXTURE["transactions"], date(2026, 2, 15))
    dining = benefit_of(result, "card-example-4242", "dining-credit")
    assert dining["state"] == "unknown"
    assert "eligible_spend_cents" not in dining, dining
    # Anniversary reset without an anchor: likewise omitted.
    ledger = copy.deepcopy(LEDGER)
    ledger["products"][1]["benefits"][0]["reset"] = "anniversary"
    result = compute_usage.compute(ledger, FIXTURE["transactions"], date(2026, 2, 15))
    airline = benefit_of(result, "card-sample-9876", "airline-fee-credit")
    assert airline["state"] == "unknown"
    assert "eligible_spend_cents" not in airline, airline
    # Mapped, computable benefits still report a numeric value.
    result = compute_usage.compute(LEDGER, FIXTURE["transactions"], date(2026, 2, 15))
    dining = benefit_of(result, "card-example-4242", "dining-credit")
    assert isinstance(dining["eligible_spend_cents"], int)


def test_validator_requires_benefits_array():
    bad = copy.deepcopy(LEDGER)
    del bad["products"][0]["benefits"]
    # The card's progress references now-dangling benefits too; the
    # missing-array error itself must be present.
    errors = validate_ledger.validate(bad)
    assert any("benefits is required" in e for e in errors), errors
    bad["products"][0]["benefits"] = {}
    errors = validate_ledger.validate(bad)
    assert any("benefits is required" in e for e in errors), errors
    # Explicit [] (no trackable benefits) stays valid.
    ok = copy.deepcopy(LEDGER)
    ok["products"][0]["benefits"] = []
    for card in ok["cards"]:
        if card["product_id"] == "example-travel":
            card["progress"] = []
    assert validate_ledger.validate(ok) == []


def test_template_round5_harvested_search_wallet_stack():
    out = run_template_js("""
todayOverride = "2026-02-15";
const store = {};
globalThis.localStorage = {
  getItem: (k) => store[k] ?? null,
  setItem: (k, v) => { store[k] = v; },
};
// Harvested absent: labeled uncomputed, never $0 (dining evidence
// still shows a $20 credit).
const data = JSON.parse(JSON.stringify(SAMPLE_LEDGER));
delete data.cards[0].harvested_cents;
loadLedger(data);
setExpanded("card-example-4242", true);
let html = $("content").innerHTML;
if (!html.includes("Harvested not computed"))
  throw new Error("absent harvested rendered as zero: " + html);
// Checklist search shares Overview semantics: merchant, last four,
// multiword.
tab = "track";
for (const q of ["Sample Bistro", "4242", "dining bistro", "example 4242"]) {
  query = q; render();
  if (!$("content").innerHTML.includes('data-track="example-travel|dining-credit"'))
    throw new Error("checklist search missed for " + q + ": " + $("content").innerHTML);
}
query = "sample lounge"; render();  // words split across benefits: no match
if ($("content").innerHTML.includes("data-track="))
  throw new Error("multiword search matched across benefits");
query = ""; tab = "overview";
// Wallet stack: second card expires sooner, so it starts expanded
// and the first starts collapsed (compact face, no panel).
const two = JSON.parse(JSON.stringify(SAMPLE_LEDGER));
two.cards = two.cards.filter((c) => c.product_id === "example-travel");
two.products = two.products.filter((p) => p.id === "example-travel");
const card2 = JSON.parse(JSON.stringify(two.cards[0]));
card2.id = "card-example-9876"; card2.last_four = "9876";
card2.progress[0].period_end = "2026-02-28";  // sooner than 2026-03-31
two.cards.push(card2);
expandedChoice = null;
delete store["wrendeck-expanded"];
loadLedger(two);
html = $("content").innerHTML;
if (!html.includes('data-expand="card-example-4242"')
    || !html.includes('aria-expanded="false">Expand'))
  throw new Error("later-expiring card not collapsed: " + html);
if (!html.includes('aria-expanded="true">Collapse'))
  throw new Error("soonest-expiring card not expanded: " + html);
if ((html.match(/class="panel card-panel"/g) || []).length !== 1)
  throw new Error("expected exactly one expanded panel: " + html);
// Expanding the collapsed card persists the choice across renders.
setExpanded("card-example-4242", true);
html = $("content").innerHTML;
if ((html.match(/class="panel card-panel"/g) || []).length !== 2)
  throw new Error("expanded choice not preserved: " + html);
const saved = JSON.parse(store["wrendeck-expanded"]);
if (saved["card-example-4242"] !== true)
  throw new Error("expansion choice not persisted: " + JSON.stringify(saved));
render();
if (($("content").innerHTML.match(/class="panel card-panel"/g) || []).length !== 2)
  throw new Error("expansion lost on re-render");
console.log("ok");
""")
    if out is not None:
        assert out.strip() == "ok"


def test_validator_requires_research_provenance():
    # Removing source/researched_at/ttl_days everywhere must fail:
    # definitions are untraceable without provenance.
    bad = copy.deepcopy(LEDGER)
    for prod in bad["products"]:
        for field in ("source", "researched_at", "ttl_days"):
            prod.pop(field, None)
        for b in prod["benefits"]:
            for field in ("source", "researched_at", "ttl_days"):
                b.pop(field, None)
    errors = validate_ledger.validate(bad)
    assert any("product example-travel: source is required" in e for e in errors), errors
    assert any("benefit example-travel/dining-credit: researched_at is required" in e
               for e in errors), errors
    # ttl_days alone may be omitted (documented 90-day default).
    ok = copy.deepcopy(LEDGER)
    for prod in ok["products"]:
        prod.pop("ttl_days", None)
        for b in prod["benefits"]:
            b.pop("ttl_days", None)
    assert validate_ledger.validate(ok) == []
    # Invalid TTL / empty source / bad date are rejected.
    ok["products"][0]["benefits"][0]["ttl_days"] = 0
    ok["products"][0]["source"] = "  "
    ok["products"][0]["researched_at"] = "not-a-date"
    errors = validate_ledger.validate(ok)
    assert any("ttl_days must be a positive integer" in e for e in errors), errors
    assert any("source is required" in e for e in errors), errors
    assert any("researched_at is required" in e for e in errors), errors
    # Schema agrees: source + researched_at required at both levels.
    schema = json.loads(
        (ROOT / "references" / "ledger.schema.json").read_text(encoding="utf-8"))
    for defn in ("product", "benefit"):
        required = schema["$defs"][defn]["required"]
        assert "source" in required and "researched_at" in required, (defn, required)


def test_compute_excludes_transactions_after_as_of():
    # A March 30 dining credit must not count in a Feb 15 snapshot,
    # even though it falls inside the same quarterly period; neither
    # may later eligible merchant spend.
    txns = copy.deepcopy(FIXTURE["transactions"]) + [
        {"account_ref": "sample-acct-1", "amount_cents": -3000,
         "date": "2026-03-30", "description": "EXAMPLE DINING CREDIT",
         "merchant": None, "status": "posted"},
        {"account_ref": "sample-acct-1", "amount_cents": 99900,
         "date": "2026-03-30", "description": "SAMPLE BISTRO",
         "merchant": "Sample Bistro", "status": "posted"},
    ]
    result = compute_usage.compute(LEDGER, txns, date(2026, 2, 15))
    dining = benefit_of(result, "card-example-4242", "dining-credit")
    assert dining["claimed_cents"] == 2000, dining
    assert dining["remaining_cents"] == 3000, dining
    assert dining["eligible_spend_cents"] == 4500, dining
    # The same transactions do count once as-of reaches them.
    result = compute_usage.compute(LEDGER, txns, date(2026, 3, 30))
    dining = benefit_of(result, "card-example-4242", "dining-credit")
    assert dining["state"] == "used" and dining["remaining_cents"] == 0, dining


def test_template_fee_timeline_and_used_collapse():
    out = run_template_js("""
todayOverride = "2026-07-15";
const data = JSON.parse(JSON.stringify(SAMPLE_LEDGER));
data.cards = data.cards.slice(0, 2);  // one expanded card per product
// Fully used benefit expiring in 2 days: compact line, no capsule,
// no days-left urgency.
data.cards[0].progress[0] = { benefit_id: "dining-credit",
  period_start: "2026-07-01", period_end: "2026-07-17",
  claimed_cents: 5000, remaining_cents: 0, state: "used" };
loadLedger(data);
let html = $("content").innerHTML;
// Fee charged 2026-01-15, next 2027-01-15: 6 whole months elapsed
// by 2026-07-15, so 6 of 12 segments filled, next fee labeled.
if (!html.includes('class="fee-timeline"'))
  throw new Error("fee timeline missing: " + html);
if ((html.match(/class="seg[ "]/g) || []).length !== 24)  // 2 expanded cards
  throw new Error("expected 24 segments: " + html);
if ((html.match(/class="seg filled"/g) || []).length !== 11)  // 6 travel + 5 airlines (fee Jan 20)
  throw new Error("expected 11 filled segments: " + html);
if (!html.includes("next fee 2027-01-15"))
  throw new Error("next fee date not labeled: " + html);
if (!html.includes('aria-label="6 of 12 months toward next fee on 2027-01-15"'))
  throw new Error("timeline aria label wrong: " + html);
// Used benefit collapses: completed line, no capsule for it, no
// days-left pill despite expiring in 2 days.
if (!html.includes('class="completed-row"') || !html.includes("fully used"))
  throw new Error("used benefit not collapsed: " + html);
const usedRow = benefitRow(rows().find((r) =>
  r.card.id === "card-example-4242" && r.benefit.id === "dining-credit"), false);
if (usedRow.includes("days left") || usedRow.includes("capsule"))
  throw new Error("used benefit shows urgency/capsule: " + usedRow);
// Only non-used benefits render capsules.
if ((html.match(/class="capsule"/g) || []).length !== 6)
  throw new Error("used benefit still has a capsule: " + html);
// Timeline also renders from next_expected alone (no last_charged).
const data2 = JSON.parse(JSON.stringify(SAMPLE_LEDGER));
data2.cards = data2.cards.slice(0, 2);
delete data2.cards[0].fee.last_charged;
loadLedger(data2);
html = $("content").innerHTML;
if (!html.includes('class="fee-timeline"')
    || (html.match(/class="seg filled"/g) || []).length !== 11)
  throw new Error("timeline from next_expected alone wrong: " + html);
console.log("ok");
""")
    if out is not None:
        assert out.strip() == "ok"


def test_product_image_local_only_and_product_level():
    # Optional within schema v1: absent and data-URI refs are valid,
    # a remote URL is not (renderers must never fetch face imagery).
    ledger = copy.deepcopy(LEDGER)
    assert validate_ledger.validate(ledger) == []
    ledger["products"][0]["image_ref"] = "data:image/png;base64,iVBORw0KGgo="
    assert validate_ledger.validate(ledger) == []
    ledger["products"][0]["image_ref"] = "https://example.com/card.png"
    errors = validate_ledger.validate(ledger)
    assert any("image_ref" in e for e in errors), errors
    # Host-local identifier token is the other valid form.
    ledger["products"][0]["image_ref"] = "host-images/example-travel"
    assert validate_ledger.validate(ledger) == []
    # Entity-encoded delimiters must not smuggle a remote url(...)
    # past the local-only guard once HTML decoding runs.
    ledger["products"][0]["image_ref"] = (
        'data:image/png;x&quot;&#41;,url&#40;'
        'https://example.com/card.png&#41;,url&#40;&quot;data:image/png;x')
    errors = validate_ledger.validate(ledger)
    assert any("image_ref" in e for e in errors), errors
    ledger["products"][0]["image_ref"] = "//example.com/card.png"
    errors = validate_ledger.validate(ledger)
    assert any("image_ref" in e for e in errors), errors
    schema = json.loads((ROOT / "references" / "ledger.schema.json").read_text(
        encoding="utf-8"))
    assert "image_ref" in schema["$defs"]["product"]["properties"]
    # Template: image renders on every card face of the product,
    # persists via host hook, removal restores the default, and a
    # remote ref never renders.
    out = run_template_js("""
todayOverride = "2026-02-15";
const store = {};
globalThis.localStorage = {
  getItem: (k) => store[k] ?? null,
  setItem: (k, v) => { store[k] = v; },
};
const data = JSON.parse(JSON.stringify(SAMPLE_LEDGER));
const card2 = JSON.parse(JSON.stringify(data.cards[0]));
card2.id = "card-example-9876"; card2.last_four = "9876";
data.cards.push(card2);
loadLedger(data);
let html = $("content").innerHTML;
if (!html.includes('data-image-input="example-travel"')
    || html.includes("has-image"))
  throw new Error("default face / add-image control wrong: " + html);
setProductImage("example-travel", "data:image/png;base64,iVBORw0KGgo=");
html = $("content").innerHTML;
if ((html.match(/has-image/g) || []).length !== 3
    || (html.match(/class="scrim"/g) || []).length !== 3
    || !html.includes('data-image-remove="example-travel"'))
  throw new Error("product image not on both faces: " + html);
const savedImages = JSON.parse(store["wrendeck-product-images"]);
if (!savedImages["example-travel"].startsWith("data:image/png"))
  throw new Error("image not persisted: " + JSON.stringify(savedImages));
// Host hook takes over persistence; removal reports null.
let hostCall = null;
window.WrenDeckPersistImage = (pid, ref) => { hostCall = [pid, ref]; };
setProductImage("example-travel", null);
html = $("content").innerHTML;
if (html.includes("has-image") || !html.includes("Add card image"))
  throw new Error("removal did not restore default: " + html);
if (JSON.stringify(hostCall) !== '["example-travel",null]')
  throw new Error("host hook not called on removal: " + hostCall);
// Remote refs never render as a fetched background. (Clear the
// stored override first so it cannot mask the loaded ref.)
delete window.WrenDeckPersistImage;
delete store["wrendeck-product-images"];
data.products[0].image_ref = "https://example.com/card.png";
loadLedger(data);
if ($("content").innerHTML.includes("example.com/card.png")
    || $("content").innerHTML.includes("has-image"))
  throw new Error("remote image ref rendered");
// Entity-encoded delimiters decode in HTML attributes; the strict
// data-URI form must reject them before interpolation.
data.products[0].image_ref =
  'data:image/png;x&quot;&#41;,url&#40;https://example.com/card.png'
  + '&#41;,url&#40;&quot;data:image/png;x';
loadLedger(data);
if ($("content").innerHTML.includes("example.com/card.png")
    || $("content").innerHTML.includes("has-image"))
  throw new Error("entity-encoded remote image ref rendered");
// No-benefit product faces render the image too, with the style
// attribute closed before the scrim markup.
const noBenefits = JSON.parse(JSON.stringify(SAMPLE_LEDGER));
noBenefits.products[0].benefits = [];
noBenefits.products[0].image_ref = "data:image/png;base64,iVBORw0KGgo=";
loadLedger(noBenefits);
html = $("content").innerHTML;
if (!html.includes('has-image" style="background-image:'
      + 'url(&quot;data:image/png;base64,iVBORw0KGgo=&quot;)">'
      + '<span class="scrim"></span>')
    || !html.includes("no trackable benefits"))
  throw new Error("no-benefit face image markup wrong: " + html);
// Removal without a host hook is a local preview only: it
// persists a null marker, but the ledger wins, so reloading a
// ledger that still carries the old image_ref brings it back.
// Durable removal needs the host hook writing null to the ledger.
setProductImage("example-travel", null);
if (JSON.parse(store["wrendeck-product-images"])["example-travel"] !== null)
  throw new Error("removal marker not persisted: "
    + store["wrendeck-product-images"]);
const reloaded = JSON.parse(JSON.stringify(noBenefits));
// setProductImage mutated the in-memory copy; a ledger reload
// that still carries the old image_ref is the case under test.
reloaded.products[0].image_ref = "data:image/png;base64,iVBORw0KGgo=";
loadLedger(reloaded);
if (!$("content").innerHTML.includes("has-image"))
  throw new Error("ledger image did not win over removal marker");
// Unsupported uploads (BMP/AVIF pass an image/* picker but neither
// render nor validate) are rejected before anything changes or
// persists: previous image kept, feedback shown, picker restricted.
setProductImage("example-travel", "data:image/png;base64,iVBORw0KGgo=");
for (const bad of ["data:image/bmp;base64,Qk0=", "data:image/avif;base64,AAAA"]) {
  if (setProductImage("example-travel", bad) !== false)
    throw new Error("unsupported upload accepted: " + bad);
  html = $("content").innerHTML;
  if (!html.includes("has-image")
      || !html.includes("Unsupported image type")
      || !html.includes('accept="image/png,image/jpeg,image/gif,'
        + 'image/webp,image/svg+xml"'))
    throw new Error("unsupported upload not rejected cleanly: " + html);
  if (JSON.parse(store["wrendeck-product-images"])["example-travel"]
      !== "data:image/png;base64,iVBORw0KGgo=")
    throw new Error("unsupported upload was persisted");
}
console.log("ok");
""")
    if out is not None:
        assert out.strip() == "ok"


def test_expand_collapse_layering_no_snap():
    # The motivating bug: panel painted over the face mid-transition,
    # then snapped underneath. Face must be pinned above the panel
    # with explicit z-index, panel tucked under it, no opacity fade.
    html = (ROOT / "assets" / "overview-template.html").read_text(
        encoding="utf-8")
    face = re.search(r"\.cardface \{([^}]*)\}", html).group(1)
    # Effective styles, not just declaration text: the specialized
    # two-class rule must come after the generic .panel rule (whose
    # margin/padding shorthand would otherwise override the tuck at
    # equal specificity), so margin-top:-16px / padding-top:32px are
    # what an expanded .panel.card-panel actually computes to, and
    # clearing inline animation styles lands on those same values.
    generic = re.search(r"(?m)^  \.panel \{", html)
    specialized = re.search(r"\.panel\.card-panel \{([^}]*)\}", html)
    assert generic and specialized, "panel rules missing"
    assert generic.start() < specialized.start(), \
        "card-panel tuck rule must follow .panel to win the cascade"
    panel = specialized.group(1)
    assert "z-index:2" in face, face
    assert "z-index:1" in panel and "margin-top:-16px" in panel, panel
    assert "padding-top:32px" in panel, panel
    assert "transition:height" in panel and "opacity" not in panel, panel
    out = run_template_js("""
todayOverride = "2026-02-15";
loadLedger(JSON.parse(JSON.stringify(SAMPLE_LEDGER)));
const html = $("content").innerHTML;
if (!html.includes('class="cardstack"')
    || !html.includes('data-panel-for="card-example-4243"'))
  throw new Error("card stack/panel hooks missing: " + html);
// Toggle behavior: a card id containing a quote must not be
// interpolated into a CSS selector, and the starting layout must
// be committed (forced reflow) before the target styles land in
// the next frame, or the browser coalesces them and skips the slide.
globalThis.localStorage = { getItem: () => null, setItem: () => {} };
let rafCb = null;
globalThis.requestAnimationFrame = (cb) => { rafCb = cb; };
const realSetTimeout = setTimeout;
globalThis.setTimeout = () => 0;
document.querySelector = () => {
  throw new Error("card id interpolated into a selector");
};
const events = [];
const panel = { dataset: { panelFor: 'card"4242' }, style: {},
  animate: true,
  get scrollHeight() { return 120; },
  get offsetHeight() { events.push("reflow:" + this.style.height); return 0; } };
document.querySelectorAll = (sel) =>
  sel === "[data-panel-for]" ? [panel] : [];
toggleCard('card"4242', true);
if (panel.style.height !== "0px" || !events.includes("reflow:0px"))
  throw new Error("collapsed layout not committed: " + events);
rafCb();
if (panel.style.height !== "120px" || panel.style.paddingTop !== "32px")
  throw new Error("expand target not applied: " + JSON.stringify(panel.style));
events.length = 0; panel.style = {};
toggleCard('card"4242', false);
if (panel.style.height !== "120px" || !events.includes("reflow:120px"))
  throw new Error("full-height layout not committed: " + events);
rafCb();
if (panel.style.height !== "0px")
  throw new Error("collapse target not applied");
globalThis.setTimeout = realSetTimeout;
console.log("ok");
""")
    if out is not None:
        assert out.strip() == "ok"


def test_validator_accepts_sunset_alert_kind():
    # Sunset (benefit retiring) alerts are recorded once in
    # alerts_sent so they never repeat; schema + validator must
    # accept the kind within schema v1.
    ledger = copy.deepcopy(LEDGER)
    card = ledger["cards"][0]
    benefit = ledger["products"][0]["benefits"][0]
    ledger["alerts_sent"].append({
        "id": "sunset-test", "card_id": card["id"],
        "benefit_id": benefit["id"], "period_end": "2027-06-30",
        "kind": "sunset", "sent_at": "2026-12-24T00:00:00Z"})
    assert validate_ledger.validate(ledger) == []
    schema = json.loads((ROOT / "references" / "ledger.schema.json")
                        .read_text(encoding="utf-8"))
    kinds = schema["$defs"]["alert"]["properties"]["kind"]["enum"]
    assert "sunset" in kinds, kinds


def test_effective_end_bounds_final_period():
    # Quarterly dining retiring 2026-02-20: before retirement the
    # computed period_end and expiring total key on 2026-02-20, not
    # the reset date 2026-03-31; after retirement the final bounded
    # period is retained, never a later reset period.
    ledger = copy.deepcopy(LEDGER)
    ledger["products"][0]["benefits"][0]["effective_end"] = "2026-02-20"
    result = compute_usage.compute(ledger, FIXTURE["transactions"],
                                   date(2026, 2, 15))
    entry = benefit_of(result, "card-example-4242", "dining-credit")
    assert (entry["period_start"], entry["period_end"]) == (
        "2026-01-01", "2026-02-20"), entry
    # Both travel cards: 3000 (4242, partial) + 5000 (4243).
    assert result["expiring_by_date"].get("2026-02-20") == 8000, result
    # Dining no longer keys on the reset date; grocery still does.
    assert result["expiring_by_date"].get("2026-03-31") == 8000, result
    # After retirement, even in a later quarter: final period kept.
    result = compute_usage.compute(ledger, FIXTURE["transactions"],
                                   date(2026, 4, 15))
    entry = benefit_of(result, "card-example-4242", "dining-credit")
    assert entry["status"] == "ended"
    assert (entry["period_start"], entry["period_end"]) == (
        "2026-01-01", "2026-02-20"), entry
    assert "2026-02-20" not in result["expiring_by_date"]
    assert result["expiring_by_date"].get("2026-06-30") == 23000  # grocery final + hotel


def test_template_not_yet_available_and_keyboard_image_picker():
    out = run_template_js("""
todayOverride = "2026-02-15";
const data = JSON.parse(JSON.stringify(SAMPLE_LEDGER));
data.products[0].benefits[0].effective_start = "2026-03-01";
loadLedger(data);
const dining = rows().find((r) => r.benefit.id === "dining-credit");
if (!isNotYet(dining.benefit) || isLive(dining))
  throw new Error("future effective_start benefit is live");
if ($("headline").textContent.includes("$30"))
  throw new Error("unavailable value in headline: " + $("headline").textContent);
const html = $("content").innerHTML;
if (!html.includes("Dining credit") || !html.includes("starts 2026-03-01"))
  throw new Error("not-yet row not retained/labeled: " + html);
tab = "todo"; frame = "quarter"; render();
if ($("content").innerHTML.includes("Dining credit"))
  throw new Error("not-yet row in To do");
console.log("ok");
""")
    if out is not None:
        assert out.strip() == "ok"
    # File input must stay keyboard-focusable: no display:none on it,
    # visually-hidden styling plus a focus-within ring on the label.
    html = (ROOT / "assets" / "overview-template.html").read_text(
        encoding="utf-8")
    assert '.image-controls input[type="file"] { display:none; }' not in html
    assert "label:focus-within" in html
    assert 'opacity:0' in html


def test_template_retiring_label_hero_and_sample_parity():
    # Retiring (sunsetting) benefit: future effective_end stays live
    # but carries the amber last-usable label in Overview and in
    # What I track; past effective_end becomes ended history.
    out = run_template_js("""
todayOverride = "2026-02-15";
loadLedger(JSON.parse(JSON.stringify(SAMPLE_LEDGER)));
const grocery = rows().find((r) => r.benefit.id === "grocery-credit"
  && r.card.id === "card-example-4243");
if (!isRetiring(grocery.benefit) || !isLive(grocery))
  throw new Error("retiring benefit not live/labeled");
if (!benefitRow(grocery, false)
    .includes("retiring \u00b7 last usable 2026-06-30"))
  throw new Error("retiring pill missing: " + benefitRow(grocery, false));
/* Retiring badge is additional: ignored and not-yet-available
   state pills must still render alongside it. */
const ignored = JSON.parse(JSON.stringify(grocery));
ignored.benefit.tracked = false;
const ignoredPill = pill(ignored);
if (!ignoredPill.includes("retiring") || !ignoredPill.includes("ignored"))
  throw new Error("retiring+ignored pills: " + ignoredPill);
const future = JSON.parse(JSON.stringify(grocery));
future.benefit.effective_start = "2026-03-01";
const futurePill = pill(future);
if (!futurePill.includes("retiring")
    || !futurePill.includes("starts 2026-03-01"))
  throw new Error("retiring+future-start pills: " + futurePill);
/* Fully used retiring benefit: compact completed row still shows
   the retiring badge beside the used pill. */
const used = JSON.parse(JSON.stringify(grocery));
used.prog.state = "used";
used.prog.remaining_cents = 0;
used.prog.claimed_cents = used.benefit.amount_cents;
const usedRow = benefitRow(used, false);
if (!usedRow.includes("retiring \\u00b7 last usable 2026-06-30")
    || !usedRow.includes(">used<"))
  throw new Error("retiring+used row: " + usedRow);
tab = "track"; render();
if (!$("content").innerHTML
    .includes("retiring \u00b7 last usable 2026-06-30"))
  throw new Error("retiring pill missing from What I track");
tab = "overview";
todayOverride = "2026-07-01"; render();
const after = rows().find((r) => r.benefit.id === "grocery-credit");
if (!isEnded(after.benefit) || isRetiring(after.benefit) || isLive(after))
  throw new Error("past effective_end not ended history");
console.log("ok");
""")
    if out is not None:
        assert out.strip() == "ok"
    html = (ROOT / "assets" / "overview-template.html").read_text(
        encoding="utf-8")
    # Hero lockup + watermark + host-only Refresh hook.
    assert 'class="lockup"' in html and 'class="watermark"' in html
    assert "WrenDeckRequestRefresh" in html
    # Embedded sample mirrors assets/sample-ledger.json exactly.
    start = html.index("{", html.index("const SAMPLE_LEDGER"))
    embedded, _ = json.JSONDecoder().raw_decode(html[start:])
    assert embedded == LEDGER
    # Sample exercises the design: retiring + ended + threshold +
    # no-benefit product + two cards of one product.
    benefits = [b for p in LEDGER["products"] for b in p["benefits"]]
    assert any(b.get("effective_end", "") > "2026-02-15" for b in benefits)
    assert any(b.get("status") == "ended" for b in benefits)
    assert any(b.get("spend_threshold_cents") for b in benefits)
    assert any(not p["benefits"] for p in LEDGER["products"])
    assert sum(c["product_id"] == "example-travel"
               for c in LEDGER["cards"]) == 2


def sync_snapshot():
    snapshot = copy.deepcopy(FIXTURE)
    snapshot["captured_at"] = "2026-02-15T14:00:00+00:00"
    # The matching fixture includes transactions for only two of four
    # cards. Explicitly attest complete empty windows for the others.
    for card in LEDGER["cards"][2:]:
        snapshot["accounts"].append({
            "ref": card["connector_account_ref"], "last_four": card["last_four"],
            "account_type": "credit", "history_start": card["history_start"],
        })
    for account in snapshot["accounts"]:
        account["complete_through"] = EXPECTED["as_of"]
    return snapshot


def run_sync(path, snapshot, success=True):
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts/sync.py"), "--ledger", str(path)],
        input=json.dumps(snapshot), text=True, capture_output=True, timeout=10)
    if success:
        assert proc.returncode == 0, proc.stderr
        return json.loads(proc.stdout)
    assert proc.returncode == 1 and not proc.stdout
    assert "Traceback" not in proc.stderr and "SAMPLE BISTRO" not in proc.stderr


def test_sync_first_run_and_private_overview():
    with tempfile.TemporaryDirectory() as directory:
        path = pathlib.Path(directory) / "ledger.json"
        ledger = copy.deepcopy(LEDGER)
        ledger["products"][0]["image_ref"] = "local-fake-image"
        for card in ledger["cards"]:
            card["progress"] = []
        path.write_text(json.dumps(ledger))
        result = run_sync(path, sync_snapshot())
        stored = json.loads(path.read_text())
        assert validate_ledger.validate(stored) == []
        assert path.stat().st_mode & 0o077 == 0
        assert result["as_of"] == EXPECTED["as_of"]
        assert result["expiring_by_currency_and_date"] == {"USD": EXPECTED["expiring_by_date"]}
        assert stored["cards"][0]["progress"][0]["evidence"]
        schema = json.loads((ROOT / "references/ledger.schema.json").read_text())
        allowed = schema["$defs"]["progress"]["properties"]
        for card in stored["cards"]:
            for row in card["progress"]:
                assert row.keys() <= allowed.keys()
                key = f"{card['id']}/{row['benefit_id']}"
                assert EXPECTED["benefits"][key].items() <= row.items()
        public = json.dumps(result["overview"])
        for key in ("connector_account_ref", "sample-acct-", "evidence", "description",
                    "credit_labels", "source", "person", "alerts_sent",
                    "declined_cards", "EXAMPLE DINING CREDIT"):
            assert key not in public, key
        # Local product image survives into the projection (Muse card
        # images); it is the only image data allowed through.
        assert result["overview"]["products"][0]["image_ref"] == "local-fake-image"
        out = run_template_js('todayOverride = "2026-02-15"; loadLedger(' + public + ');'
                              'console.log($("headline").textContent === money(1500));')
        if out is not None:
            assert out.strip() == "true"


def test_sync_replay_recovery_and_stale_runs():
    with tempfile.TemporaryDirectory() as directory:
        path = pathlib.Path(directory) / "ledger.json"
        ledger = copy.deepcopy(LEDGER)
        ledger["declined_cards"] = ["fake-declined"]
        ledger["alerts_sent"] = [{"id": "fake-alert", "card_id": "card-example-4242",
                                  "benefit_id": "dining-credit", "kind": "expiry_7d",
                                  "period_end": "2025-12-31", "sent_at": "2025-12-24T12:00:00Z"}]
        ledger["products"][0]["benefits"][0]["tracked"] = False
        ledger["cards"][1]["status"] = "archived"
        path.write_text(json.dumps(ledger))
        snapshot = sync_snapshot()
        snapshot["accounts"].pop(1)
        snapshot["transactions"] = [t for t in snapshot["transactions"]
                                    if t["account_ref"] != "sample-acct-2"]
        result = run_sync(path, snapshot)
        before = path.read_bytes()
        saved = json.loads(before)
        for key in ("alerts_sent", "declined_cards", "products"):
            assert saved[key] == ledger[key]
        assert saved["cards"][1] == ledger["cards"][1]
        # Simulate losing the first response after commit.
        assert run_sync(path, snapshot) == result
        assert path.read_bytes() == before
        snapshot["transactions"] = []
        run_sync(path, snapshot, success=False)
        snapshot["captured_at"] = "2026-02-15T15:00:00+02:00"
        run_sync(path, snapshot, success=False)
        assert path.read_bytes() == before
        snapshot["captured_at"] = "2026-02-15T15:00:00Z"
        run_sync(path, snapshot)
        assert json.loads(path.read_text())["updated_at"] == snapshot["captured_at"]


def test_sync_does_not_recreate_missing_ledger():
    with tempfile.TemporaryDirectory() as directory:
        path = pathlib.Path(directory) / "ledger.json"
        run_sync(path, sync_snapshot(), success=False)
        assert not path.exists()


def test_sync_invalid_snapshot_preserves_ledger():
    with tempfile.TemporaryDirectory() as directory:
        path = pathlib.Path(directory) / "ledger.json"
        original = json.dumps(LEDGER)
        path.write_text(original)
        for change in (
            lambda data: data["accounts"].pop(),
            lambda data: data["accounts"].append(data["accounts"][0]),
            lambda data: data["accounts"][0].update(last_four="0000"),
            lambda data: data["accounts"][0].update(complete_through="2026-02-14"),
            lambda data: data["transactions"][0].update(amount_cents=True),
            lambda data: data["transactions"][0].update(status="missing"),
            lambda data: data["transactions"][0].update(account_ref="missing"),
            lambda data: data.update(captured_at="2026-02-15T15:00:00"),
        ):
            snapshot = sync_snapshot()
            change(snapshot)
            run_sync(path, snapshot, success=False)
            assert path.read_text() == original
        path.write_text("{}")
        run_sync(path, sync_snapshot(), success=False)
        assert path.read_text() == "{}"


def test_sync_short_history_stays_unknown():
    with tempfile.TemporaryDirectory() as directory:
        path = pathlib.Path(directory) / "ledger.json"
        path.write_text(json.dumps(LEDGER))
        snapshot = sync_snapshot()
        snapshot["accounts"][0]["history_start"] = "2026-02-01"
        result = run_sync(path, snapshot)
        dining = result["overview"]["cards"][0]["progress"][0]
        assert dining["state"] == "unknown" and dining["claimed_cents"] == 2000
        assert result["expiring_by_currency_and_date"]["USD"]["2026-03-31"] == 9000


def test_sync_preserves_retired_credit_as_history_rolls_forward():
    def store_credit(data):
        return next(p for p in data["cards"][0]["progress"]
                    if p["benefit_id"] == "department-store-credit")

    with tempfile.TemporaryDirectory() as directory:
        path = pathlib.Path(directory) / "ledger.json"
        path.write_text(json.dumps(LEDGER))
        snapshot = sync_snapshot()
        snapshot["transactions"].append({
            "account_ref": "sample-acct-1", "amount_cents": -5000,
            "date": "2026-01-09", "description": "EXAMPLE STORE CREDIT",
            "status": "posted"})
        run_sync(path, snapshot)
        saved = store_credit(json.loads(path.read_text()))
        assert saved["state"] == "used" and saved["claimed_cents"] == 5000
        assert len(saved["evidence"]) == 1

        snapshot["transactions"].pop()
        snapshot["accounts"][0]["history_start"] = "2026-02-01"
        snapshot["captured_at"] = "2026-02-15T15:00:00Z"
        result = run_sync(path, snapshot)
        assert store_credit(json.loads(path.read_text())) == saved
        shown = store_credit(result["overview"])
        assert shown["claimed_cents"] == 5000 and "evidence" not in shown
        assert "2026-01-31" not in result["expiring_by_currency_and_date"]["USD"]
        assert result["overview"]["cards"][0]["progress"][0]["state"] == "unknown"
        assert run_sync(path, snapshot) == result

        # A complete window can correct a previously recorded credit.
        snapshot["accounts"][0]["history_start"] = "2026-01-01"
        snapshot["captured_at"] = "2026-02-15T16:00:00Z"
        run_sync(path, snapshot)
        corrected = store_credit(json.loads(path.read_text()))
        assert corrected["state"] == "unused" and corrected["evidence"] == []


def test_sync_retired_credit_requires_same_period_and_respects_new_evidence():
    with tempfile.TemporaryDirectory() as directory:
        path = pathlib.Path(directory) / "ledger.json"
        ledger = copy.deepcopy(LEDGER)
        store = next(p for p in ledger["cards"][0]["progress"]
                     if p["benefit_id"] == "department-store-credit")
        store.update(period_start="2025-07-01", period_end="2025-12-31",
                     claimed_cents=5000, remaining_cents=0, state="used")
        path.write_text(json.dumps(ledger))
        snapshot = sync_snapshot()
        snapshot["accounts"][0]["history_start"] = "2026-01-15"
        for amount in (0, 1000):
            if amount:
                snapshot["captured_at"] = "2026-02-15T15:00:00Z"
                snapshot["transactions"].append({
                    "account_ref": "sample-acct-1", "amount_cents": -amount,
                    "date": "2026-01-20", "description": "EXAMPLE STORE CREDIT",
                    "status": "posted"})
            run_sync(path, snapshot)
            saved = next(p for p in json.loads(path.read_text())["cards"][0]["progress"]
                         if p["benefit_id"] == "department-store-credit")
            assert saved["period_start"] == "2026-01-01"
            assert saved["state"] == "unknown" and saved["claimed_cents"] == amount



def test_sync_resume_preserves_choices_alerts_and_image():
    # Re-running install/refresh against an existing ledger (resume)
    # must not reset selections, alerts, declines, or saved images.
    with tempfile.TemporaryDirectory() as directory:
        path = pathlib.Path(directory) / "ledger.json"
        ledger = copy.deepcopy(LEDGER)
        ledger["products"][0]["image_ref"] = "host-images/example-travel"
        ledger["products"][0]["benefits"][0]["tracked"] = False
        ledger["declined_cards"] = ["fake-declined"]
        ledger["alerts_sent"] = [{"id": "fake-alert", "card_id": "card-example-4242",
                                  "benefit_id": "dining-credit", "kind": "expiry_7d",
                                  "period_end": "2025-12-31",
                                  "sent_at": "2025-12-24T12:00:00Z"}]
        path.write_text(json.dumps(ledger))
        result = run_sync(path, sync_snapshot())
        stored = json.loads(path.read_text())
        assert stored["products"][0]["image_ref"] == "host-images/example-travel"
        assert stored["products"][0]["benefits"][0]["tracked"] is False
        assert stored["declined_cards"] == ["fake-declined"]
        assert stored["alerts_sent"] == ledger["alerts_sent"]
        assert result["overview"]["products"][0]["image_ref"] == \
            "host-images/example-travel"
        # Ignored benefit stays out of the expiring totals on resume.
        assert result["expiring_by_currency_and_date"] == {"USD": {
            "2026-02-28": 1500, "2026-03-31": 8000,
            "2026-06-30": 15000, "2026-12-31": 6000}}


def test_muse_one_prompt_install_docs():
    # Both agents get the same one-prompt install; the Muse guide
    # covers resume, sync, projection-only overview, and scheduling.
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    muse = (ROOT / "references/platforms/muse.md").read_text(encoding="utf-8")
    dot = (ROOT / "references/platforms/chatgpt-dot.md").read_text(
        encoding="utf-8")
    for text in (skill, readme, muse, dot):
        assert "Install WrenDeck from wrendeck.com/install" in text
        # Redirect safety: verify exact owner/repo, not a fork.
        assert "wrenlabllc" in text and "not a fork" in text
    assert "track my card benefits" not in readme
    for needle in ("custom-skills/wrendeck", "scripts/sync.py",
                   "WrenDeckPersistImage", "WrenDeckRequestRefresh",
                   "complete_through", "needs_reauth", "9 AM",
                   "missing", "agent-local"):
        assert needle in muse, needle
    assert (ROOT / "tests/muse-acceptance.md").exists()


def test_template_stale_fallback_never_overrides_ledger():
    # No host hooks: stale localStorage must not flip ledger
    # selection (true->false or false->true), replace a ledger
    # image, or delete it via the removal marker. The fallback
    # only fills values the ledger lacks.
    out = run_template_js("""
todayOverride = "2026-02-15";
const store = {
  "wrendeck-selection": JSON.stringify({ "example-travel":
    { "dining-credit": false, "lounge-credit": true } }),
  "wrendeck-product-images": JSON.stringify({
    "example-travel": null,
    "sample-airlines": "data:image/png;base64,iVBORw0KGgo=" }),
};
globalThis.localStorage = {
  getItem: (k) => store[k] ?? null,
  setItem: (k, v) => { store[k] = v; },
};
const data = JSON.parse(JSON.stringify(SAMPLE_LEDGER));
data.products[0].image_ref = "host-images/example-travel";
loadLedger(data);
const dining = data.products[0].benefits
  .find((b) => b.id === "dining-credit");
const lounge = data.products[0].benefits
  .find((b) => b.id === "lounge-credit");
if (dining.tracked !== true || lounge.tracked !== false)
  throw new Error("stale selection overrode ledger: "
    + dining.tracked + "/" + lounge.tracked);
if (data.products[0].image_ref !== "host-images/example-travel")
  throw new Error("removal marker deleted ledger image");
// Reloading a fresh ledger copy resolves the same way.
const fresh = JSON.parse(JSON.stringify(SAMPLE_LEDGER));
fresh.products[0].image_ref = "host-images/example-travel";
loadLedger(fresh);
if (fresh.products[0].benefits[0].tracked !== true
    || fresh.products[0].image_ref !== "host-images/example-travel")
  throw new Error("fresh reload did not resolve to ledger");
// Fallback still fills what the ledger lacks: no image_ref on
// sample-airlines above, and a benefit without boolean tracked.
if (!data.products.find((p) => p.id === "sample-airlines").image_ref)
  throw new Error("fallback did not fill missing image");
const missing = JSON.parse(JSON.stringify(SAMPLE_LEDGER));
delete missing.products[0].benefits[0].tracked;
loadLedger(missing);
if (missing.products[0].benefits[0].tracked !== false)
  throw new Error("fallback did not fill missing tracked");
console.log("ok");
""")
    if out is not None:
        assert out.strip() == "ok"


def main():
    tests = [(name, fn) for name, fn in sorted(globals().items())
             if name.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print(f"PASS {name}")
    print(f"{len(tests)} tests passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
