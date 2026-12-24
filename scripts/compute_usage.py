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
from datetime import date, timedelta

PERIOD_MONTHS = {"monthly": 1, "quarterly": 3, "semiannual": 6, "annual": 12}


def _add_months(d, months):
    total = d.year * 12 + (d.month - 1) + months
    y, m = divmod(total, 12)
    m += 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def anniversary_period_bounds(period, as_of, anchor):
    """Period containing as_of, anchored on the card anniversary.

    Periods tile forward/backward from the anchor date in steps of the
    period length; period_end is the day before the next period starts.
    """
    step = PERIOD_MONTHS[period]
    # Estimate whole steps from anchor to as_of, then adjust by one step
    # either way (day-of-month clamping can shift the estimate).
    months = (as_of.year - anchor.year) * 12 + (as_of.month - anchor.month)
    k = months // step
    while _add_months(anchor, (k + 1) * step) <= as_of:
        k += 1
    while _add_months(anchor, k * step) > as_of:
        k -= 1
    start = _add_months(anchor, k * step)
    end = _add_months(anchor, (k + 1) * step) - timedelta(days=1)
    return start, end


def period_bounds(period, as_of, reset="calendar", anchor=None):
    if period not in PERIOD_MONTHS:
        raise ValueError(f"unknown period: {period}")
    if reset == "anniversary":
        if anchor is None:
            return None, None  # unsupported without an anniversary anchor
        return anniversary_period_bounds(period, as_of, anchor)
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
    # currency -> period_end iso -> tracked remaining cents. Amounts in
    # different currencies are never summed together (no conversion).
    expiring = {}
    for card in ledger["cards"]:
        product = products[card["product_id"]]
        account_ref = card.get("connector_account_ref")
        # A missing connector mapping means usage is unknowable, not
        # zero: the card's credits may exist under an unknown ref.
        mapped = bool(account_ref)
        card_txns = by_account.get(account_ref, []) if mapped else []
        card_active = card.get("status", "active") != "archived"
        history_start = date.fromisoformat(card["history_start"])
        anchor = (date.fromisoformat(card["anniversary_date"])
                  if card.get("anniversary_date") else None)
        benefits_out = []
        for benefit in product["benefits"]:
            eff_end_d = (date.fromisoformat(benefit["effective_end"])
                         if benefit.get("effective_end") else None)
            eff_start_d = (date.fromisoformat(benefit["effective_start"])
                           if benefit.get("effective_start") else None)
            # Final/first usable period: after retirement retain the
            # period containing effective_end (never a later reset
            # period); before effective_start, the period containing
            # it. Bounds are then clamped to the effective dates.
            anchor_date = as_of
            if eff_end_d and as_of > eff_end_d:
                anchor_date = eff_end_d
            elif eff_start_d and as_of < eff_start_d:
                anchor_date = eff_start_d
            start, end = period_bounds(
                benefit["period"], anchor_date,
                reset=benefit.get("reset", "calendar"), anchor=anchor)
            if start is not None:
                if eff_start_d and start < eff_start_d <= end:
                    start = eff_start_d
                if eff_end_d and start <= eff_end_d < end:
                    end = eff_end_d
            amount = benefit["amount_cents"]
            labels = [s.lower() for s in benefit.get("credit_labels", [])]
            merchants = [s.lower() for s in benefit.get("eligible_merchants", [])]
            evidence, claimed, pending_spend = [], 0, 0
            for t in card_txns:
                if start is None:  # anniversary reset without an anchor
                    break
                d = date.fromisoformat(t["date"])
                # Bound by as_of as well as the period: a historical
                # snapshot must not count future credits or spend
                # later in the same period.
                if not (start <= d <= min(end, as_of)) or t.get("status") == "pending":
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
            threshold = benefit.get("spend_threshold_cents") or 0
            if benefit.get("untrackable") or start is None or not mapped:
                # Transaction-invisible, anniversary reset with no
                # anchor, or no connector account mapping: never
                # present exact figures.
                state, claimed = "unknown", 0
            elif start < history_start:
                # Incomplete coverage stays unknown even when some
                # labeled credits are visible; claimed is a floor.
                claimed = min(claimed, amount)
                state = "unknown"
            elif claimed > 0:
                claimed = min(claimed, amount)
                state = "used" if claimed >= amount else "partial"
            elif pending_spend > 0 and pending_spend >= threshold:
                # Merchant fallback. With a spend threshold the credit
                # is earned only once eligible spend reaches it; below
                # the threshold nothing is claimed yet.
                claimed = amount if threshold else min(pending_spend, amount)
                state = "pending"
            else:
                state = "unused"
            remaining = max(amount - claimed, 0)
            currency = benefit.get("currency") or "USD"
            # A benefit past its effective_end is ended even if the
            # stored status still says active (discontinued mid-year);
            # one before effective_start is not yet available. Neither
            # enters expiring totals; history is retained.
            ended = (benefit.get("status", "active") == "ended"
                     or (eff_end_d and eff_end_d < as_of))
            not_yet = bool(eff_start_d and eff_start_d > as_of)
            active = not ended and not not_yet
            # Archived cards keep their history but generate no active
            # expiry totals or tasks.
            tracked = (benefit.get("tracked", True) and active and card_active
                       and not benefit.get("untrackable", False))
            if tracked and remaining > 0 and state != "unknown":
                by_date = expiring.setdefault(currency, {})
                by_date[end.isoformat()] = by_date.get(end.isoformat(), 0) + remaining
            entry = {
                "benefit_id": benefit["id"],
                "name": benefit["name"],
                "currency": currency,
                "tracked": benefit.get("tracked", True),
                "status": "ended" if ended else benefit.get("status", "active"),
                "untrackable": benefit.get("untrackable", False),
                "period_start": start.isoformat() if start else None,
                "period_end": end.isoformat() if end else None,
                "amount_cents": amount,
                "claimed_cents": claimed,
                "remaining_cents": remaining,
                "spend_threshold_cents": threshold,
                "state": state,
                "evidence": [
                    {"date": t["date"], "amount_cents": t["amount_cents"],
                     "description": t["description"]} for t in evidence
                ],
            }
            # Eligible spend is omitted, not zero, when it cannot be
            # computed (no connector mapping, anniversary reset with
            # no anchor, untrackable): absent means not computed, so
            # persisting this result preserves that distinction.
            if mapped and start is not None and not benefit.get("untrackable"):
                entry["eligible_spend_cents"] = pending_spend
            benefits_out.append(entry)
        cards_out.append({
            "card_id": card["id"],
            "product_id": card["product_id"],
            "last_four": card["last_four"],
            "status": card.get("status", "active"),
            "benefits": benefits_out,
        })
    expiring = {cur: dict(sorted(by_date.items()))
                for cur, by_date in sorted(expiring.items())}
    headlines = {}
    for currency, by_date in expiring.items():
        soonest = min(by_date)
        headlines[currency] = {"amount_cents": by_date[soonest],
                               "by": soonest, "currency": currency}
    # Legacy single-currency convenience fields. With multiple
    # currencies there is no correct combined total, so they are
    # empty/None and consumers must use the grouped fields.
    if len(expiring) == 1:
        (only_currency, only_by_date), = expiring.items()
        legacy_by_date, legacy_headline = only_by_date, headlines[only_currency]
    else:
        legacy_by_date, legacy_headline = {}, None
    return {
        "as_of": as_of.isoformat(),
        "cards": cards_out,
        "expiring_by_currency_and_date": expiring,
        "headlines_by_currency": headlines,
        "expiring_by_date": legacy_by_date,
        "headline": legacy_headline,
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
