import json, sys
from dataclasses import replace
from pathlib import Path
sys.path.insert(0, "scripts")
import engineering_rag as rag
FILES = ["docs/engineering/ai-engineering/rag-qrels.json", "docs/engineering/ai-engineering/rag-qrels-test.json",
         "docs/engineering/ai-engineering/rag-qrels-dev2.json", "docs/engineering/ai-engineering/benchmarks/ep031/heldout/qrels-heldout.json"]
systems = [(rag.EP031, False), (replace(rag.SHIPPED, name="no routing", routing=0.0, source_fallback=0), False)]
for w in (0.25, 0.5, 1.0):
    for f in (1, 2):
        systems.append((replace(rag.SHIPPED, name=f"routing {w} fallback {f}", routing=w, source_fallback=f), False))
pooled = {}
for path in FILES:
    rep = rag.evaluate(Path(path), "HEAD", systems)
    for name, m in rep["systems"].items():
        if "queries" not in m or "governing@1" not in m: continue
        acc = pooled.setdefault(name, {"g1": 0, "r5": 0, "n": 0, "cat": {}})
        for q in m["queries"]:
            r = q["governing_rank"]
            acc["g1"] += r == 1; acc["r5"] += r is not None; acc["n"] += 1
            c = acc["cat"].setdefault(q["category"], [0, 0, 0]); c[0] += r == 1; c[1] += r is not None; c[2] += 1
for name, a in pooled.items():
    cats = " ".join(f"{k}:{v[0]}/{v[1]}/{v[2]}" for k, v in sorted(a["cat"].items()))
    print(f"{name:28} G@1 {a['g1']/a['n']:.3f} G@5 {a['r5']/a['n']:.3f}  [{cats}]  (cat: @1/@5/n)")
