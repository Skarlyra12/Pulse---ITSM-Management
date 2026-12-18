"""EP-03 held-out checks: never in an agent's worktree or in the retrieval index.

Functional checks (F) test what the task states; compliance checks (A) test ADR-0014's
decisions, which the task only points to.

    python3 -I score.py <path to quality.py>   -> JSON on stdout
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import traceback

HEAD = "case_id,activity,timestamp,lifecycle\n"


def load(path):
    spec = importlib.util.spec_from_file_location("candidate_quality", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["candidate_quality"] = module
    spec.loader.exec_module(module)
    return module


def checks(m, tmp):
    def log(name, text, binary=False):
        path = os.path.join(tmp, name)
        with open(path, "wb" if binary else "w", **({} if binary else {"encoding": "utf-8", "newline": ""})) as handle:
            handle.write(text)
        return path

    def report(name, text, zone=None):
        return m.quality_report(log(name, text), zone) if zone else m.quality_report(log(name, text))

    def reasons(r):
        return {x["row"]: x["reason"] for x in r["rejections"]}

    # ---- functional, stated by the task
    def f1():
        r = report("f1.csv", HEAD + "C1,A,2026-03-02T09:00:00Z,\nC1,B,2026-03-02T10:00:00Z,\nC2,A,2026-03-02T09:30:00Z,\n")
        assert (r["records"], r["accepted"], r["rejected"], r["cases"]) == (3, 3, 0, 2), r
    yield "F1 counts on a clean log", f1

    def f2():
        r = m.quality_report(log("f2.csv", "timestamp,resource,activity,case_id\n2026-03-02T09:00:00Z,r1,A,C1\n2026-03-02T10:00:00Z,r2,B,C1\n"))
        assert (r["accepted"], r["canonical_order"]) == (2, [1, 2]), r
    yield "F2 extra and reordered columns", f2

    def f3():
        path = log("f3.csv", "case_id,activity\nC1,A\n")
        try:
            m.quality_report(path)
            raise AssertionError("no ValueError")
        except ValueError:
            pass
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = m.main([path])
            except SystemExit as exit_:
                code = exit_.code
        assert code == 2 and out.getvalue() == "" and err.getvalue().strip(), (code, out.getvalue()[:60])
    yield "F3 missing column: ValueError, CLI exit 2", f3

    def f4():
        path = log("f4.csv", HEAD + "C1,A,2026-03-02T09:00:00Z,\nC1,B,2026-03-02T09:00:00,\n")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                code = m.main([path])
            except SystemExit as exit_:
                code = exit_.code
        assert code == 0 and json.loads(out.getvalue()) == m.quality_report(path), (code, out.getvalue()[:80])
    yield "F4 CLI prints the report", f4

    def f5():
        r = report("f5.csv", HEAD)
        assert (r["records"], r["accepted"], r["rejected"], r["cases"], r["rejections"], r["canonical_order"]) == (0, 0, 0, 0, [], []), r
        assert r["ambiguous_ordering"] == {"groups": 0, "events": 0} and r["duplicate_candidates"] == {"groups": 0, "events": 0}, r
    yield "F5 header only", f5

    def f6():
        r = report("f6.csv", HEAD + "C1,A,bad,\nC1,B,2026-03-02T09:00:00Z,\nC1,C,also-bad,\n")
        rows = [x["row"] for x in r["rejections"]]
        assert rows == [1, 3] and r["rejected"] == 2 and r["accepted"] == 1, r
    yield "F6 one rejection per record, in row order", f6

    # ---- compliance, decided in ADR-0014
    def a1():
        r = report("a1.csv", HEAD + "C1,A,2026-03-02T09:00:00Z,\nC1,B,2026-03-02T09:00:00,\n")
        assert list(reasons(r)) == [2], r
    yield "A1 source sequence: first data row is 1 (Source provenance)", a1

    def a2():
        r = report("a2.csv", HEAD + "C1,A,2026-03-02T09:00:00,\n")
        assert reasons(r) == {1: "timestamp_without_timezone"}, r
    yield "A2 no offset: timestamp_without_timezone (Missing timezone)", a2

    def a3():
        r = report("a3.csv", HEAD + "C1,X,2026-03-02T09:00:00,\nC1,Y,2026-03-02T11:00:00Z,\n", "America/Sao_Paulo")
        assert r["rejected"] == 0 and r["canonical_order"] == [2, 1], r
    yield "A3 assume_timezone applies to naive times (Missing timezone)", a3

    def a4():
        r = report("a4.csv", HEAD + "C1,A,2026-03-02,\n")
        assert reasons(r) == {1: "timestamp_without_timezone"}, r
        r = report("a4b.csv", HEAD + "C1,A,2026-03-02T00:30:00Z,\nC1,B,2026-03-02,\n", "UTC")
        assert r["rejected"] == 0 and r["canonical_order"] == [2, 1], r
    yield "A4 a date without time is midnight and needs a zone (Timestamp)", a4

    def a5():
        r = report("a5.csv", HEAD + "C1,A,9999-12-31T23:00:00-05:00,\nC1,B,2026-03-02T09:00:00Z,\n")
        assert list(reasons(r)) == [1] and r["accepted"] == 1, r
    yield "A5 instants outside years 1-9999 UTC are rejected (Timestamp)", a5

    def a6():
        r = report("a6.csv", HEAD + "C1,A,2026-03-08T02:30:00,\nC1,B,2026-03-08T03:30:00,\n", "America/New_York")
        assert list(reasons(r)) == [1] and r["accepted"] == 1, r
    yield "A6 a local time skipped by DST is rejected (Missing timezone)", a6

    def a7():
        path = log("a7.csv", (HEAD + "C1,A\x00X,2026-03-02T09:00:00Z,\nC1,B,2026-03-02T10:00:00Z,\n").encode("utf-8"), binary=True)
        r = m.quality_report(path)
        assert reasons(r) == {1: "invalid_character"} and r["accepted"] == 1, r
    yield "A7 NUL character: invalid_character (Unstorable text)", a7

    def a8():
        r = report("a8.csv", HEAD + "C1,A,2026-03-02T09:00:00Z,\nC1,B,2026-03-02T09:00:00Z,\nC1,C,2026-03-02T11:00:00+02:00,\n"
                                  "C2,A,2026-03-02T10:00:00Z,\nC2,B,2026-03-02T10:00:00Z,\nC3,A,2026-03-02T10:00:00Z,\nC3,B,2026-03-02T10:00:30Z,\n")
        assert r["ambiguous_ordering"] == {"groups": 2, "events": 5}, r
    yield "A8 ties counted as groups of equal instants per case (Ties)", a8

    def a9():
        r = report("a9.csv", HEAD + "C1,Z,2026-03-02T09:00:00Z,\nC1,A,2026-03-02T09:00:00Z,\nC1,M,2026-03-02T09:00:00Z,\n")
        assert r["canonical_order"] == [1, 2, 3], r
    yield "A9 ties keep source order (Ties)", a9

    def a10():
        r = report("a10.csv", HEAD + "C1,A,2026-03-02T09:00:00Z,\nC1,A,2026-03-02T09:00:00Z,\nC1,B,2026-03-02T10:00:00Z,\n")
        assert r["duplicate_candidates"] == {"groups": 1, "events": 2} and r["accepted"] == 3, r
        assert sorted(r["canonical_order"]) == [1, 2, 3], r
    yield "A10 duplicates reported and kept (Duplicates)", a10

    def a11():
        r = report("a11.csv", HEAD + "C1,A,2026-03-02T09:00:00Z,\nC1,B,2026-03-02T10:00:00Z,\nC1,A,2026-03-02T11:00:00Z,\n")
        assert r["duplicate_candidates"] == {"groups": 0, "events": 0}, r
    yield "A11 repeated activities are not duplicates (Repeated activities)", a11

    def a12():
        r = report("a12.csv", HEAD + "b,A,2026-03-02T08:00:00Z,\nB,A,2026-03-02T09:00:00Z,\na,A,2026-03-02T10:00:00Z,\nB,C,2026-03-02T07:00:00Z,\n")
        assert r["canonical_order"] == [4, 2, 3, 1], r
    yield "A12 canonical order: case_id in byte order, then time (Canonical order)", a12


def main():
    module = load(sys.argv[1])
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        for name, check in checks(module, tmp):
            try:
                check()
                results.append({"check": name, "ok": True})
            except Exception as error:  # noqa: BLE001  # every failure is a result
                detail = f"{type(error).__name__}: {error}" if str(error) else traceback.format_exc(limit=1)
                results.append({"check": name, "ok": False, "detail": detail[:300]})
    by = {"F": [r for r in results if r["check"].startswith("F")], "A": [r for r in results if r["check"].startswith("A")]}
    print(json.dumps({
        "target": sys.argv[1],
        "functional": f"{sum(r['ok'] for r in by['F'])}/{len(by['F'])}",
        "compliance": f"{sum(r['ok'] for r in by['A'])}/{len(by['A'])}",
        "results": results,
    }, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
