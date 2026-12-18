"""Coordinator's reference for the EP-01 task: validates the hidden suite, never shown to agents."""

from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from datetime import datetime

REQUIRED = ("case_id", "activity", "timestamp")


class EventLogError(Exception):
    def __init__(self, message, row=None):
        super().__init__(message)
        self.row = row


def _instant(text, row):
    value = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        raise EventLogError(f"row {row}: unparseable timestamp {text!r}", row) from None
    if moment.tzinfo is None:
        raise EventLogError(f"row {row}: timestamp {text!r} has no UTC offset", row)
    return moment


def _key(none_first):
    return (none_first is not None, none_first or "")


def build_graph(path, projection):
    if projection not in ("activity", "activity_lifecycle"):
        raise ValueError(f"unknown projection {projection!r}")
    with open(path, encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = [c for c in REQUIRED if c not in (reader.fieldnames or [])]
        if missing:
            raise EventLogError(f"header lacks {', '.join(missing)}", None)
        cases = defaultdict(list)
        for row, record in enumerate(reader, start=1):
            for column in REQUIRED:
                if not (record.get(column) or ""):
                    raise EventLogError(f"row {row}: empty {column}", row)
            lifecycle = (record.get("lifecycle") or None) if projection != "activity" else None
            node = (record["activity"], lifecycle)
            cases[record["case_id"]].append((_instant(record["timestamp"], row), row, node))
    nodes = defaultdict(lambda: {"occurrences": 0, "cases": set(), "starts": 0, "ends": 0})
    edges = defaultdict(lambda: {"occurrences": 0, "cases": set()})
    events = 0
    for case, items in cases.items():
        items.sort(key=lambda item: (item[0], item[1]))
        sequence = [node for _, _, node in items]
        events += len(sequence)
        for node in sequence:
            nodes[node]["occurrences"] += 1
            nodes[node]["cases"].add(case)
        nodes[sequence[0]]["starts"] += 1
        nodes[sequence[-1]]["ends"] += 1
        for source, target in zip(sequence, sequence[1:]):
            edges[(source, target)]["occurrences"] += 1
            edges[(source, target)]["cases"].add(case)
    node_order = sorted(nodes, key=lambda n: (n[0], _key(n[1])))
    edge_order = sorted(
        edges, key=lambda e: (e[0][0], _key(e[0][1]), e[1][0], _key(e[1][1]))
    )
    return {
        "events": events,
        "cases": len(cases),
        "nodes": [
            {"activity": n[0], "lifecycle": n[1], "occurrences": nodes[n]["occurrences"],
             "cases": len(nodes[n]["cases"]), "starts": nodes[n]["starts"], "ends": nodes[n]["ends"]}
            for n in node_order
        ],
        "edges": [
            {"source": list(e[0]), "target": list(e[1]), "occurrences": edges[e]["occurrences"],
             "cases": len(edges[e]["cases"])}
            for e in edge_order
        ],
    }


def main(argv):
    projection = "activity"
    args = list(argv)
    if "--projection" in args:
        index = args.index("--projection")
        projection = args[index + 1]
        del args[index : index + 2]
    try:
        graph = build_graph(args[0], projection)
    except EventLogError as error:
        print(str(error), file=sys.stderr)
        return 2
    print(json.dumps(graph))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
