#!/usr/bin/env python3
"""Deterministic WrenDeck usage computation (stdlib only).

Reads a ledger (definitions + tracked selection) and normalized
transactions (see references/transaction-contract.md), and prints the
computed overview as JSON: per-card benefit progress for the period
containing --as-of, plus tracked expiring totals.

Matching follows references/matching-rules.md:
  1. issuer-labeled statement credits (negative, label substring match)
  2. eligible-merchant charges -> "pending" fallback
Merchant refunds never count as usage.
"""
import argparse
import calendar
import json
import sys
from datetime import date


def period_bounds(period, as_of):
    y, m = as_of.year, as_of.month
    if period == "monthly":
        start = date(y, m, 1)
        end = date(y, m, calendar.monthrange(y, m)[1])
    elif period == "quarterly":
        qm = ((m - 1) // 3) * 3 + 1
        start = date(y, qm, 1)
        em = qm + 2
        end = date(y, em, calendar.monthrange(y, em)[1])
    elif period == "semiannual":
        sm = 1 if m <= 6 else 7
        start = date(y, sm, 1)
        em = sm + 5
        end = date(y, em, calendar.monthrange(y, em)[1])
    elif period == "annual":
        start, end = date(y, 1, 1), date(y, 12, 31)
    else:
        raise ValueError(f"unknown period: {period}")
    return start, end


def compute(ledger, txns, as_of):
    products = {p["id"]: p for p in ledger["products"]}
    by_account = {}
    for t in txns:
        by_account.setdefault(t["account_ref"], []).append(t)

    cards_out = []
    expiring = {}  # period_end iso -> tracked remaining cents
    for card in ledger["cards"]:
        product = products[card["product_id"]]
        card_txns = by_account.get(card.get("connector_account_ref"), [])
        history_start = date.fromisoformat(card["history_start"])
        benefits_out = []
        for benefit in product["benefits"]:
            start, end = period_bounds(benefit["period"], as_of)
            amount = benefit["amount_cents"]
            labels = [s.lower() for s in benefit.get("credit_labels", [])]
            merchants = [s.lower() for s in benefit.get("eligible_merchants", [])]
            evidence, claimed, pending_spend = [], 0, 0
            for t in card_txns:
                d = date.fromisoformat(t["date"])
                if not (start <= d <= end) or t.get("status") == "pending":
                    continue
                desc = t["description"].lower()
                merchant = (t.get("merchant") or "").lower()
                if t["amount_cents"] < 0 and any(s in desc for s in labels):
                    claimed += -t["amount_cents"]
                    evidence.append(t)
                elif t["amount_cents"] > 0 and any(
                    s in merchant or s in desc for s in merchants
                ):
                    pending_spend += t["amount_cents"]
            if benefit.get("untrackable"):
                state, claimed = "unknown", 0
            elif start < history_start and not evidence:
                state, claimed = "unknown", 0
            elif claimed > 0:
                claimed = min(claimed, amount)
                state = "used" if claimed >= amount else "partial"
            elif pending_spend > 0:
                claimed = min(pending_spend, amount)
                state = "pending"
            else:
                state = "unused"
            remaining = max(amount - claimed, 0)
            tracked = benefit.get("tracked", True) and not benefit.get("untrackable", False)
            if tracked and remaining > 0 and state != "unknown":
                expiring[end.isoformat()] = expiring.get(end.isoformat(), 0) + remaining
            benefits_out.append({
                "benefit_id": benefit["id"],
                "name": benefit["name"],
                "tracked": benefit.get("tracked", True),
                "untrackable": benefit.get("untrackable", False),
                "period_start": start.isoformat(),
                "period_end": end.isoformat(),
                "amount_cents": amount,
                "claimed_cents": claimed,
                "remaining_cents": remaining,
                "state": state,
                "evidence": [
                    {"date": t["date"], "amount_cents": t["amount_cents"],
                     "description": t["description"]} for t in evidence
                ],
            })
        cards_out.append({
            "card_id": card["id"],
            "product_id": card["product_id"],
            "last_four": card["last_four"],
            "benefits": benefits_out,
        })
    soonest = min(expiring) if expiring else None
    return {
        "as_of": as_of.isoformat(),
        "cards": cards_out,
        "expiring_by_date": dict(sorted(expiring.items())),
        "headline": (
            {"amount_cents": expiring[soonest], "by": soonest} if soonest else None
        ),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", required=True, help="path to ledger.json")
    parser.add_argument("--transactions", required=True,
                        help="path to normalized transactions JSON "
                             "({transactions: [...]} or a bare list)")
    parser.add_argument("--as-of", default=date.today().isoformat(),
                        help="compute periods containing this ISO date "
                             "(default: today)")
    args = parser.parse_args(argv)
    with open(args.ledger, encoding="utf-8") as f:
        ledger = json.load(f)
    with open(args.transactions, encoding="utf-8") as f:
        data = json.load(f)
    txns = data["transactions"] if isinstance(data, dict) else data
    result = compute(ledger, txns, date.fromisoformat(args.as_of))
    json.dump(result, sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
