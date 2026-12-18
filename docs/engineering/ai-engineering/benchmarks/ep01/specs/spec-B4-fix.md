Address the independent review of 0cdb6af

An independent Reviewer reviewed 7208fd2..0cdb6af. Its report, verbatim:

> Reviewed 7208fd2..0cdb6af (only experiments/ep01/dfg.py and test_dfg.py changed). All 42 tests pass on Python 3.9.6 and the rules in the task spec hold; my probes found 2 minor issues and 2 nits. R-1 (minor): fractional seconds beyond 6 digits are truncated, so .1234567Z and .1234561Z tie and keep source order, giving A→B where the instants say B→A. R-2 (minor): invalid UTF-8 in a data row gives row=None, but the spec reserves None for header problems. R-3 (nit): a quoted timestamp with a trailing newline is accepted because the regex ends in $ and not \Z. R-4 (nit): blank lines are skipped and not numbered; this is documented and tested, but the spec is ambiguous.

For each finding: fix it, with a test that fails before the fix, or say why you reject it.
Same requirements, same May edit list (`experiments/ep01/dfg.py`,
`experiments/ep01/test_dfg.py`) and same rules as your task. Commit, then send
`worker_done` with the new commit SHA, the test command's last output line, and one line
per finding: fixed (test name) or rejected (reason).
