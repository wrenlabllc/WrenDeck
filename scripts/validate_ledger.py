#!/usr/bin/env python3
"""Validate a WrenDeck ledger against the schema rules (stdlib only).

Implements the checks in references/ledger.schema.json manually so no
third-party jsonschema package is needed. Prints one error per line;
exit code 0 means valid.
"""
import argparse
import json
import re
import sys
from datetime import date, datetime

PERIODS = {"monthly", "quarterly", "semiannual", "annual"}
STATES = {"unused", "partial", "used", "pending", "unknown"}
ALERT_KINDS = {"expiry_7d", "expiry_2d", "annual_fee_30d", "new_card", "new_benefit", "sunset"}
CONFIDENCE = {"high", "medium", "low"}


def is_date(s):
    try:
        date.fromisoformat(s)
        return True
    except (ValueError, TypeError):
        return False


def is_datetime(s):
    try:
        datetime.fromisoformat(s.replace("Z", "+00:00"))
        return True
    except (ValueError, TypeError, AttributeError):
        return False


def validate(ledger):
    errors = []

    def err(msg):
        errors.append(msg)

    def check_provenance(obj, label):
        # Every definition (product and benefit) must be traceable and
        # freshness-checkable: non-empty source + researched_at date
        # are required; ttl_days may be omitted (documented default
        # 90) but must be a positive integer when present.
        if not isinstance(obj.get("source"), str) or not obj["source"].strip():
            err(f"{label}: source is required (research provenance)")
        if not is_date(obj.get("researched_at") or ""):
            err(f"{label}: researched_at is required and must be an ISO date")
        if obj.get("ttl_days") is not None and (
            not isinstance(obj["ttl_days"], int)
            or isinstance(obj["ttl_days"], bool)
            or obj["ttl_days"] < 1
        ):
            err(f"{label}: ttl_days must be a positive integer")

    if not isinstance(ledger, dict):
        return ["ledger must be a JSON object"]
    for key in ("schema_version", "person", "products", "cards",
                "alerts_sent", "updated_at"):
        if key not in ledger:
            err(f"missing required key: {key}")
    if ledger.get("schema_version") != 1:
        err("schema_version must be 1")
    if not is_datetime(ledger.get("updated_at", "")):
        err("updated_at must be an ISO date-time")
    person = ledger.get("person") or {}
    if not person.get("id"):
        err("person.id is required")

    product_ids, benefit_ids = set(), {}
    for p in ledger.get("products", []):
        pid = p.get("id")
        if not pid or pid in product_ids:
            err(f"product id missing or duplicated: {pid!r}")
        product_ids.add(pid)
        if not p.get("name"):
            err(f"product {pid}: name is required")
        check_provenance(p, f"product {pid}")
        identity = p.get("identity")
        if not isinstance(identity, dict):
            err(f"product {pid}: identity object is required")
        else:
            for field in ("issuing_bank", "co_brand_partner", "loyalty_program"):
                inst = identity.get(field)
                if inst is not None:
                    if not inst.get("name"):
                        err(f"product {pid}: identity.{field}.name is required")
                    if inst.get("confidence") not in CONFIDENCE | {None}:
                        err(f"product {pid}: identity.{field}.confidence invalid")
        image_ref = p.get("image_ref")
        if image_ref is not None and not (
            isinstance(image_ref, str) and (
                re.fullmatch(
                    r"data:image/(png|jpeg|gif|webp|svg\+xml);base64,"
                    r"[A-Za-z0-9+/]+={0,2}", image_ref)
                or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]*", image_ref)
            ) and not re.match(r"(https?:)?//", image_ref, re.I)
        ):
            # Local reference only, in exactly two forms: a strict
            # base64 data:image URI, or a host-local identifier
            # token. Anything else (remote/protocol-relative URL,
            # whitespace, quotes, parentheses, entity-encoded
            # delimiters) could make renderers fetch user imagery
            # over the network, which the privacy rules forbid.
            err(f"product {pid}: image_ref must be a non-empty local "
                "reference, never a remote URL")
        if not isinstance(p.get("benefits"), list):
            err(f"product {pid}: benefits is required and must be an array")
        bids = set()
        for b in p.get("benefits") or []:
            bid = b.get("id")
            if not bid or bid in bids:
                err(f"product {pid}: benefit id missing or duplicated: {bid!r}")
            bids.add(bid)
            if not b.get("name"):
                err(f"benefit {pid}/{bid}: name is required")
            if not isinstance(b.get("amount_cents"), int) or b["amount_cents"] < 0:
                err(f"benefit {pid}/{bid}: amount_cents must be a non-negative integer")
            if b.get("period") not in PERIODS:
                err(f"benefit {pid}/{bid}: period must be one of {sorted(PERIODS)}")
            if b.get("reset", "calendar") not in {"calendar", "anniversary"}:
                err(f"benefit {pid}/{bid}: reset must be calendar or anniversary")
            if b.get("status", "active") not in {"active", "ended"}:
                err(f"benefit {pid}/{bid}: status must be active or ended")
            for field in ("effective_start", "effective_end"):
                if b.get(field) is not None and not is_date(b[field]):
                    err(f"benefit {pid}/{bid}: {field} must be an ISO date")
            if (is_date(b.get("effective_start"))
                    and is_date(b.get("effective_end"))
                    and b["effective_end"] < b["effective_start"]):
                err(f"benefit {pid}/{bid}: effective_end before "
                    "effective_start")
            if b.get("currency") is not None and not re.fullmatch(
                    r"[A-Z]{3}", b["currency"] if isinstance(b["currency"], str) else ""):
                err(f"benefit {pid}/{bid}: currency must be a 3-letter code")
            if b.get("spend_threshold_cents") is not None and (
                not isinstance(b["spend_threshold_cents"], int)
                or b["spend_threshold_cents"] < 0
            ):
                err(f"benefit {pid}/{bid}: spend_threshold_cents must be a "
                    "non-negative integer")
            if not isinstance(b.get("tracked"), bool):
                err(f"benefit {pid}/{bid}: tracked must be a boolean")
            check_provenance(b, f"benefit {pid}/{bid}")
        benefit_ids[pid] = bids

    card_ids = set()
    for c in ledger.get("cards", []):
        cid = c.get("id")
        if not cid or cid in card_ids:
            err(f"card id missing or duplicated: {cid!r}")
        card_ids.add(cid)
        if c.get("product_id") not in product_ids:
            err(f"card {cid}: product_id {c.get('product_id')!r} not in products")
        if not re.fullmatch(r"[0-9]{4}", c.get("last_four", "")):
            err(f"card {cid}: last_four must be exactly 4 digits")
        if c.get("account_type") not in {"credit", "debit", "other"}:
            err(f"card {cid}: account_type invalid")
        if not is_date(c.get("history_start", "")):
            err(f"card {cid}: history_start must be an ISO date")
        if c.get("anniversary_date") is not None and not is_date(
                c["anniversary_date"]):
            err(f"card {cid}: anniversary_date must be an ISO date")
        if c.get("status", "active") not in {"active", "archived"}:
            err(f"card {cid}: status must be active or archived")
        fee = c.get("fee") or {}
        for field in ("last_charged", "next_expected"):
            if fee.get(field) is not None and not is_date(fee[field]):
                err(f"card {cid}: fee.{field} must be an ISO date")
        if not isinstance(c.get("progress"), list):
            err(f"card {cid}: progress is required and must be an array")
        for prog in c.get("progress") or []:
            bid = prog.get("benefit_id")
            if bid not in benefit_ids.get(c.get("product_id"), set()):
                err(f"card {cid}: progress benefit_id {bid!r} not in product")
            # Null period dates are allowed only together and only for
            # state "unknown" (e.g. anniversary reset with no anchor):
            # the unsupported period must persist without fabricated
            # calendar boundaries.
            start, end = prog.get("period_start"), prog.get("period_end")
            if start is None or end is None:
                if start is not None or end is not None:
                    err(f"card {cid}/{bid}: period_start and period_end "
                        "must both be null or both be ISO dates")
                elif prog.get("state") != "unknown":
                    err(f"card {cid}/{bid}: null period dates require "
                        "state unknown")
            else:
                for field, value in (("period_start", start),
                                     ("period_end", end)):
                    if not is_date(value):
                        err(f"card {cid}/{bid}: {field} must be an ISO date")
            for field in ("claimed_cents", "remaining_cents"):
                if not isinstance(prog.get(field), int) or prog[field] < 0:
                    err(f"card {cid}/{bid}: {field} must be a non-negative integer")
            if prog.get("eligible_spend_cents") is not None and (
                not isinstance(prog["eligible_spend_cents"], int)
                or isinstance(prog["eligible_spend_cents"], bool)
                or prog["eligible_spend_cents"] < 0
            ):
                err(f"card {cid}/{bid}: eligible_spend_cents must be a "
                    "non-negative integer")
            if prog.get("state") not in STATES | {None}:
                err(f"card {cid}/{bid}: state invalid")

    for a in ledger.get("alerts_sent", []):
        if a.get("kind") not in ALERT_KINDS:
            err(f"alert {a.get('id')}: kind invalid")
        if not is_date(a.get("period_end", "")):
            err(f"alert {a.get('id')}: period_end must be an ISO date")
        if not is_datetime(a.get("sent_at", "")):
            err(f"alert {a.get('id')}: sent_at must be an ISO date-time")
    return errors


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", help="path to ledger.json")
    args = parser.parse_args(argv)
    with open(args.ledger, encoding="utf-8") as f:
        ledger = json.load(f)
    errors = validate(ledger)
    if errors:
        for e in errors:
            print(f"ERROR: {e}")
        return 1
    print(f"{args.ledger}: valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
