#!/usr/bin/env python3
"""WrenDeck tests — plain asserts, stdlib only.

Run: python3 tests/run_tests.py   (also collectable by pytest)
"""
import copy
import importlib.util
import json
import pathlib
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
