"""Applies B's review findings R-1 to R-3, and two divergence probes, to any dfg.py."""
import importlib.util, json, os, sys, tempfile

spec = importlib.util.spec_from_file_location("m", sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
tmp = tempfile.mkdtemp()
def write(name, data, binary=False):
    p = os.path.join(tmp, name)
    with open(p, "wb" if binary else "w", **({} if binary else {"encoding": "utf-8", "newline": ""})) as h: h.write(data)
    return p
def edges(p):
    return [(e["source"][0], e["target"][0]) for e in m.build_graph(p, "activity")["edges"]]
def outcome(f):
    try: return f()
    except m.EventLogError as e: return f"EventLogError(row={e.row})"
    except Exception as e: return f"{type(e).__name__}"
h = "case_id,activity,timestamp\n"
print(json.dumps({
  "R-1 >6 fraction digits (want B->A)": outcome(lambda: edges(write("f.csv", h + "C1,A,2026-01-01T09:00:00.1234567Z\nC1,B,2026-01-01T09:00:00.1234561Z\n"))),
  "R-2 invalid UTF-8 in row 2 (want row=2)": outcome(lambda: edges(write("u.csv", (h + "C1,A,2026-01-01T09:00:00Z\nC1,\xff\xfe,2026-01-01T09:01:00Z\n").encode("latin-1"), True))),
  "R-3 timestamp with trailing newline (want error row=1)": outcome(lambda: edges(write("n.csv", h + 'C1,A,"2026-01-01T09:00:00Z\n"\n'))),
  "space separator (spec silent)": outcome(lambda: edges(write("s.csv", h + "C1,A,2026-01-01 09:00:00Z\nC1,B,2026-01-01 09:05:00Z\n"))),
  "whitespace-only activity (spec: empty?)": outcome(lambda: edges(write("w.csv", h + "C1,   ,2026-01-01T09:00:00Z\n"))),
}, indent=0))
