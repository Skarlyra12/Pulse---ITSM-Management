"""Which reading of peak memory belongs to a process on Linux (Phase 05, T7).

Prints ``ru_maxrss`` and ``VmHWM`` in a child that does the same work under a small parent, a
large one, and a large one that freed its memory. Linux only: run it in the API container.
"""
import resource, subprocess, sys
CHILD = r'''
import re, resource
def hwm(): return int(re.search(r"VmHWM:\s+(\d+)", open("/proc/self/status").read())[1])/1024
def fields(): 
    s=open("/proc/self/status").read()
    return {k:round(int(re.search(k+r":\s+(\d+)", s)[1])/1024,1) for k in ("VmHWM","VmRSS","RssAnon","RssFile","RssShmem")}
def ru(): return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
print("  start      ", "ru_maxrss", round(ru(),1), fields())
import polars as pl
print("  with polars", "ru_maxrss", round(ru(),1), fields())
f=pl.DataFrame({"a":range(3_000_000)}).with_columns((pl.col("a")%1000).cast(pl.String).alias("b"))
g=f.group_by("b").agg(pl.len()).sort("b")
print("  after work ", "ru_maxrss", round(ru(),1), fields())
del f,g
print("  after free ", "ru_maxrss", round(ru(),1), fields())
'''
def run(label):
    print(label, "parent ru_maxrss", round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1), flush=True)
    subprocess.run([sys.executable,"-c",CHILD],check=True)
print("smaps_rollup:", open("/proc/self/smaps_rollup").read().split("\n")[1], flush=True)
run("small parent:")
ballast=bytearray(b"x")*(600*2**20)
run("large parent:")
del ballast
run("large parent, freed:")
