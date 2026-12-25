#!/usr/bin/env python3
"""Apply a complete local snapshot from stdin. See references/offline-sync.md."""
import argparse
import fcntl
import json
import os
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path

from compute_usage import compute
from validate_ledger import validate


PROGRESS = ("benefit_id", "period_start", "period_end", "claimed_cents",
            "remaining_cents", "eligible_spend_cents", "state")


def pick(obj, keys):
    return {key: obj[key] for key in keys if key in obj}


def timestamp(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("missing timezone")
    return stamp


def day(value):
    result = date.fromisoformat(value)
    if result.isoformat() != value:
        raise ValueError("expected YYYY-MM-DD")
    return result


def apply_coverage(cards, snapshot, as_of):
    accounts = {}
    for account in snapshot["accounts"]:
        ref = account["ref"]
        if (not isinstance(ref, str) or not ref or ref in accounts
                or account["account_type"] != "credit"
                or day(account["complete_through"]) != as_of
                or day(account["history_start"]) > as_of):
            raise ValueError("invalid coverage")
        accounts[ref] = account

    mapped = set()
    for card in cards:
        if card.get("status") == "archived":
            continue
        ref = card.get("connector_account_ref")
        if not ref:
            continue  # compute() marks these rows unknown
        if (ref in mapped or card["account_type"] != "credit"
                or card["last_four"] != accounts[ref]["last_four"]):
            raise ValueError("ambiguous mapping")
        mapped.add(ref)
        card["history_start"] = accounts[ref]["history_start"]
    if mapped != set(accounts):
        raise ValueError("unexpected account")

    for row in snapshot["transactions"]:
        account = accounts[row["account_ref"]]
        if (not day(account["history_start"]) <= day(row["date"]) <= as_of
                or type(row["amount_cents"]) is not int
                or row["status"] not in ("pending", "posted")
                or not isinstance(row["description"], str)
                or not row["description"].strip()
                or (row.get("merchant") is not None
                    and not isinstance(row["merchant"], str))):
            raise ValueError("invalid transaction")


def overview(ledger):
    """Select only template fields, including nested objects."""
    products, cards = [], []
    for product in ledger["products"]:
        item = pick(product, ("id", "name", "researched_at", "image_ref"))
        identity = product["identity"]
        item["identity"] = pick(identity, ("aliases", "network"))
        for field in ("issuing_bank", "co_brand_partner", "loyalty_program"):
            if field in identity:
                item["identity"][field] = {"name": identity[field]["name"]}
        item["benefits"] = [
            pick(b, ("id", "name", "amount_cents", "currency", "period", "reset",
                     "tracked", "untrackable", "untrackable_reason", "status",
                     "effective_start", "effective_end", "eligible_merchants",
                     "spend_threshold_cents"))
            for b in product["benefits"]
        ]
        products.append(item)
    for card in ledger["cards"]:
        item = pick(card, ("id", "product_id", "last_four", "status",
                           "harvested_cents", "harvested_partial"))
        if card.get("harvested_partial"):
            item["history_start"] = card["history_start"]
        item["fee"] = pick(card.get("fee", {}), ("amount_cents", "last_charged",
                                                "next_expected", "previous_amount_cents"))
        item["progress"] = [pick(p, PROGRESS) for p in card["progress"]]
        cards.append(item)
    return {"products": products, "cards": cards}


def merge_progress(card, benefits):
    """Keep retired credits when the connector rolls past their evidence."""
    previous = {p["benefit_id"]: p for p in card["progress"]}
    for row in benefits:
        saved = previous.get(row["benefit_id"])
        if (saved and row["status"] == "ended" and row["period_start"]
                and card.get("connector_account_ref") and not row["untrackable"]
                and row["period_start"] < card["history_start"]
                and saved["period_start"] == row["period_start"]
                and saved["period_end"] == row["period_end"]
                and saved["claimed_cents"] >= row["claimed_cents"]):
            row = saved
        yield pick(row, PROGRESS + ("evidence",))


def prepare(ledger, snapshot):
    if validate(ledger):
        raise ValueError("invalid ledger")
    if not all(isinstance(snapshot[k], list) for k in ("accounts", "transactions")):
        raise ValueError("expected lists")
    captured = timestamp(snapshot["captured_at"])
    if captured < timestamp(ledger["updated_at"]):
        raise ValueError("stale snapshot")
    apply_coverage(ledger["cards"], snapshot, captured.date())
    result = compute(ledger, snapshot["transactions"], captured.date())
    computed = {card["card_id"]: card for card in result["cards"]}
    for card in ledger["cards"]:
        if card.get("status") != "archived":
            card["progress"] = list(merge_progress(card, computed[card["id"]]["benefits"]))
    ledger["updated_at"] = snapshot["captured_at"]
    if validate(ledger):
        raise ValueError("invalid result")
    return {**pick(result, ("as_of", "expiring_by_currency_and_date")),
            "overview": overview(ledger)}


def replace_ledger(path, ledger):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8",
                                     delete=False) as tmp:
        try:
            json.dump(ledger, tmp, indent=2, allow_nan=False)
            tmp.write("\n")
            tmp.flush()
            os.fsync(tmp.fileno())
            os.replace(tmp.name, path)
        finally:
            if os.path.exists(tmp.name):
                os.unlink(tmp.name)


def sync(path, snapshot):
    # Lock the parent directory so atomic renames don't invalidate our lock.
    directory = os.open(path.parent, os.O_RDONLY)
    try:
        fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        original = path.read_bytes()
        ledger = json.loads(original)
        previous = timestamp(ledger["updated_at"])
        output = json.dumps(prepare(ledger, snapshot), allow_nan=False)
        if timestamp(ledger["updated_at"]) == previous:
            if ledger != json.loads(original):
                raise ValueError("conflicting replay")
        else:
            if path.read_bytes() != original:
                raise ValueError("concurrent edit")
            replace_ledger(path, ledger)
        return output
    finally:
        os.close(directory)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", required=True, type=Path)
    args = parser.parse_args()
    try:
        print(sync(args.ledger.resolve(strict=True), json.load(sys.stdin)))
    except (OSError, KeyError, ValueError, TypeError, AttributeError, OverflowError):
        # Connector payloads and validation errors may contain private details.
        print("Sync failed. Check local ledger, snapshot time, account coverage "
              "and transaction format before retrying.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
