"""Coordinator's reference for the EP-03 task (ADR-0014 semantics); never shown to agents."""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

REQUIRED = ("case_id", "activity", "timestamp")


def _instant(text, zone):
    value = text.strip()
    value = value[:-1] + "+00:00" if value.endswith(("Z", "z")) else value
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return None, "invalid_timestamp"
    if moment.tzinfo is None:
        if zone is None:
            return None, "timestamp_without_timezone"
        local = moment.replace(tzinfo=zone)
        back = local.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None)
        if back != moment:
            return None, "nonexistent_local_time"
        moment = local
    try:
        utc = moment.astimezone(timezone.utc)
    except OverflowError:
        return None, "timestamp_out_of_range"
    if not 1 <= utc.year <= 9999:
        return None, "timestamp_out_of_range"
    return utc, None


def quality_report(path, assume_timezone=None):
    zone = ZoneInfo(assume_timezone) if assume_timezone else None
    with open(path, encoding="utf-8", newline="") as handle:
        text = handle.read()
    rows = list(csv.reader(text.replace("\x00", "\ufffe").splitlines()))
    header = rows[0] if rows else []
    missing = [c for c in REQUIRED if c not in header]
    if missing:
        raise ValueError(f"header lacks {', '.join(missing)}")
    col = {name: header.index(name) for name in header}
    events, rejections = [], []
    for row_number, cells in enumerate(rows[1:], start=1):
        record = {name: (cells[i] if i < len(cells) else "") for name, i in col.items()}
        if any("\ufffe" in value for value in record.values()):
            rejections.append({"row": row_number, "reason": "invalid_character"})
            continue
        if not record["case_id"] or not record["activity"] or not record["timestamp"]:
            rejections.append({"row": row_number, "reason": "missing_required_field"})
            continue
        instant, reason = _instant(record["timestamp"], zone)
        if reason:
            rejections.append({"row": row_number, "reason": reason})
            continue
        events.append((record["case_id"], instant, row_number, record["activity"], record.get("lifecycle") or None))
    ties = Counter((e[0], e[1]) for e in events)
    dups = Counter((e[0], e[1], e[3], e[4]) for e in events)
    tie_groups = [n for n in ties.values() if n > 1]
    dup_groups = [n for n in dups.values() if n > 1]
    order = sorted(events, key=lambda e: (e[0].encode("utf-8"), e[1], e[2]))
    return {
        "records": len(rows) - 1 if rows else 0,
        "accepted": len(events),
        "rejected": len(rejections),
        "cases": len({e[0] for e in events}),
        "rejections": rejections,
        "ambiguous_ordering": {"groups": len(tie_groups), "events": sum(tie_groups)},
        "duplicate_candidates": {"groups": len(dup_groups), "events": sum(dup_groups)},
        "canonical_order": [e[2] for e in order],
    }


def main(argv):
    args = list(argv)
    zone = None
    if "--assume-timezone" in args:
        i = args.index("--assume-timezone"); zone = args[i + 1]; del args[i : i + 2]
    try:
        report = quality_report(args[0], zone)
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 2
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
