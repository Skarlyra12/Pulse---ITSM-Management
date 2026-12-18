"""EP-04: mutation check of the layout worker tests. Each mutant breaks one ADR-0024
obligation; the test file must fail for every one. The file is restored after each run."""
import subprocess, sys
P = "apps/web/src/lib/layout.worker.ts"
original = open(P).read()
MUTANTS = {
    "M1 superseded requests not skipped (no id < latest check)": ("  if (id < latest) return;\n", ""),
    "M2 reply without the request id": ("self.postMessage({ id, layout, ms:", "self.postMessage({ layout, ms:"),
    "M3 error message dropped": ("error: error instanceof Error ? error.message : String(error)", "error: \"failed\""),
    "M4 non-Error failure not stringified": (": String(error) })", ": \"unknown\" })"),
    "M5 no deferral: queued requests not allowed to arrive first": ("setTimeout(() => void run(event.data), 0);", "void run(event.data);"),
    "M6 newest id overwritten by an older one": ("latest = Math.max(latest, event.data.id);", "latest = event.data.id;"),
    "M7 deferral by a microtask instead of a task (R-2)": ("setTimeout(() => void run(event.data), 0);", "queueMicrotask(() => void run(event.data));"),
    "M8 deferral delayed to 50 ms (R-2)": ("setTimeout(() => void run(event.data), 0);", "setTimeout(() => void run(event.data), 50);"),
}
results = {}
try:
    for name, (old, new) in MUTANTS.items():
        assert original.count(old) == 1, name
        open(P, "w").write(original.replace(old, new))
        run = subprocess.run(["npm", "run", "test", "-w", "@pulse/web", "--", "src/lib/layout.worker.test.ts"], capture_output=True, text=True)
        out = run.stdout + run.stderr
        failed = [l.strip() for l in out.splitlines() if "Tests " in l]
        results[name] = ("caught" if run.returncode != 0 else "SURVIVED", failed[-1] if failed else "")
finally:
    open(P, "w").write(original)
for name, (verdict, line) in results.items():
    print(f"{verdict:8} {name}: {line}")
