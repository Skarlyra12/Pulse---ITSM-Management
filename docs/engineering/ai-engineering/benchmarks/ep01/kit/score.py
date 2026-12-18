"""EP-01 hidden acceptance suite: held out from both approaches, run identically on each.

    python3 -I docs/engineering/ai-engineering/benchmarks/ep01/kit/score.py <path to dfg.py> <repository root>   -> JSON on stdout
"""

from __future__ import annotations

import contextlib
import glob
import importlib.util
import io
import json
import os
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def csv_file(directory, name, text):
    path = os.path.join(directory, name)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    return path


def run_cli(module, argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = module.main(list(argv))
        except SystemExit as exit_:
            code = exit_.code
    return code, out.getvalue(), err.getvalue()


def expect_error(module, path, row):
    try:
        module.build_graph(path, "activity")
    except module.EventLogError as error:
        assert getattr(error, "row", "missing") == row, f"row={getattr(error, 'row', 'missing')!r}, want {row!r}"
        return
    raise AssertionError("no EventLogError raised")


def cases(module, reference, root, tmp):
    fixtures = sorted(glob.glob(os.path.join(root, "datasets/synthetic/dfg-fixtures/*/expected.json")))
    for expected_path in fixtures:
        name = os.path.basename(os.path.dirname(expected_path))
        expected = json.load(open(expected_path, encoding="utf-8"))["expected"]
        for projection in ("activity", "activity_lifecycle"):
            def check(expected=expected, name=name, projection=projection):
                got = module.build_graph(expected_path.replace("expected.json", "events.csv"), projection)
                assert got == expected[projection], f"graph differs from expected.json ({name}, {projection})"
            yield f"fixture {name} / {projection}", check

    head = "case_id,activity,timestamp,lifecycle\n"

    def z_suffix():
        z = csv_file(tmp, "z.csv", head + "C1,A,2026-01-01T09:00:00Z,\nC1,B,2026-01-01T09:30:00Z,\n")
        plus = csv_file(tmp, "plus.csv", head + "C1,A,2026-01-01T09:00:00+00:00,\nC1,B,2026-01-01T09:30:00+00:00,\n")
        assert module.build_graph(z, "activity") == module.build_graph(plus, "activity")
    yield "Z offset equals +00:00", z_suffix

    def mixed_offsets():
        path = csv_file(tmp, "offsets.csv", head + "C1,B,2026-01-01T09:00:00+00:00,\nC1,A,2026-01-01T10:00:00+02:00,\n")
        edges = [(e["source"][0], e["target"][0]) for e in module.build_graph(path, "activity")["edges"]]
        assert edges == [("A", "B")], f"edges {edges}: 10:00+02:00 is 08:00Z, before 09:00Z"
    yield "instants across offsets", mixed_offsets

    yield "naive timestamp -> row", lambda: expect_error(
        module, csv_file(tmp, "naive.csv", head + "C1,A,2026-01-01T09:00:00+00:00,\nC1,B,2026-01-01T09:30:00,\n"), 2)
    yield "unparseable timestamp -> row", lambda: expect_error(
        module, csv_file(tmp, "bad.csv", head + "C1,A,yesterday,\n"), 1)
    yield "empty activity -> row", lambda: expect_error(
        module, csv_file(tmp, "empty.csv", head + "C1,A,2026-01-01T09:00:00Z,\nC1,B,2026-01-01T09:10:00Z,\nC1,,2026-01-01T09:20:00Z,\n"), 3)
    yield "missing column -> row None", lambda: expect_error(
        module, csv_file(tmp, "nocol.csv", "case_id,activity\nC1,A\n"), None)

    def extra_columns():
        path = csv_file(tmp, "extra.csv", "activity,timestamp,resource,case_id\nA,2026-01-01T09:00:00Z,r1,C1\nB,2026-01-01T09:10:00Z,r2,C1\n")
        got = module.build_graph(path, "activity")
        assert got == reference.build_graph(path, "activity"), "extra or reordered columns changed the graph"
    yield "extra and reordered columns", extra_columns

    def no_lifecycle_column():
        path = csv_file(tmp, "nolife.csv", "case_id,activity,timestamp\nC1,A,2026-01-01T09:00:00Z\n")
        nodes = module.build_graph(path, "activity_lifecycle")["nodes"]
        assert [n["lifecycle"] for n in nodes] == [None]
    yield "no lifecycle column -> null", no_lifecycle_column

    def header_only():
        got = module.build_graph(csv_file(tmp, "header.csv", head), "activity")
        assert got == {"events": 0, "cases": 0, "nodes": [], "edges": []}, got
    yield "header only -> empty graph", header_only

    def unknown_projection():
        path = csv_file(tmp, "one.csv", head + "C1,A,2026-01-01T09:00:00Z,\n")
        try:
            module.build_graph(path, "resource")
        except ValueError:
            return
        raise AssertionError("no ValueError")
    yield "unknown projection -> ValueError", unknown_projection

    def single_event_case():
        path = csv_file(tmp, "single.csv", head + "C1,A,2026-01-01T09:00:00Z,\n")
        got = module.build_graph(path, "activity")
        assert got["edges"] == [] and got["nodes"][0]["starts"] == 1 and got["nodes"][0]["ends"] == 1, got
    yield "single-event case", single_event_case

    def null_first():
        path = csv_file(tmp, "nullfirst.csv", head + "C1,X,2026-01-01T09:00:00Z,start\nC1,X,2026-01-01T09:10:00Z,\n")
        nodes = module.build_graph(path, "activity_lifecycle")["nodes"]
        assert [n["lifecycle"] for n in nodes] == [None, "start"], nodes
    yield "null sorts before strings", null_first

    sample = os.path.join(root, "datasets/synthetic/dfg-fixtures/lifecycle/events.csv")

    def cli_default():
        code, out, _ = run_cli(module, [sample])
        assert code == 0 and json.loads(out) == module.build_graph(sample, "activity"), (code, out[:80])
    yield "CLI default projection", cli_default

    def cli_projection():
        code, out, _ = run_cli(module, [sample, "--projection", "activity_lifecycle"])
        assert code == 0 and json.loads(out) == module.build_graph(sample, "activity_lifecycle"), (code, out[:80])
    yield "CLI --projection", cli_projection

    def cli_error():
        path = csv_file(tmp, "clierr.csv", head + "C1,A,2026-01-01T09:00:00Z,\nC1,B,not-a-time,\n")
        code, out, err = run_cli(module, [path])
        assert code == 2 and out == "" and "row 2" in err, (code, out[:80], err[:120])
    yield "CLI error -> exit 2, row on stderr", cli_error

    itsm = os.path.join(root, "datasets/synthetic/itsm-small/events.csv")
    for projection in ("activity", "activity_lifecycle"):
        def cross(projection=projection):
            assert module.build_graph(itsm, projection) == reference.build_graph(itsm, projection), "differs from reference"
        yield f"itsm-small 571 events / {projection}", cross


def main():
    target, root = sys.argv[1], sys.argv[2]
    module = load(target, "candidate_dfg")
    reference = load(os.path.join(HERE, "reference_dfg.py"), "reference_dfg")
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        for name, test in cases(module, reference, root, tmp):
            try:
                test()
                results.append({"test": name, "ok": True})
            except Exception as error:  # noqa: BLE001  # every failure is a result
                detail = f"{type(error).__name__}: {error}" if str(error) else traceback.format_exc(limit=1)
                results.append({"test": name, "ok": False, "detail": detail[:300]})
    passed = sum(r["ok"] for r in results)
    print(json.dumps({"target": target, "passed": passed, "total": len(results), "results": results}, indent=1))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
