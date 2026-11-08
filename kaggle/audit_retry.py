"""Of the tasks that watched a test fail, how many retried - and could they have?

Pairs the trace-level test outcome with the run's per-task band and budget use, so we
can see whether "saw it fail and submitted anyway" is a capability problem or a
budget problem.

    python -I kaggle/audit_retry.py runs/v21/traces runs/v21/results_e4b_full_n129_r1.csv
"""
import csv, json, os, re, sys, collections, statistics

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audit_edits import tool_calls  # noqa: E402

PYTEST = re.compile(r"\bpytest\b|\bunittest\b", re.I)
PASSED = re.compile(r"\b\d+ passed\b")
FAILED = re.compile(r"\b(FAILED|failed|error|Error|Traceback)\b")

tdir, csvp = sys.argv[1], sys.argv[2]
rows = {r["id"]: r for r in csv.DictReader(open(csvp, encoding="utf-8"))}
seq = collections.defaultdict(list)
for task, name, args, content in tool_calls(tdir):
    seq[task].append((name, args, content))

saw_fail, retried = set(), set()
for task, cs in seq.items():
    idx = [i for i, (n, a, _) in enumerate(cs)
           if n == "run_command" and PYTEST.search(json.dumps(a))]
    for i in idx:
        out = json.dumps(cs[i][2])
        if FAILED.search(out) and not PASSED.search(out):
            saw_fail.add(task)
            if any(n in ("edit_file", "write_file") for n, _, _ in cs[i + 1:]):
                retried.add(task)

def band(t): return rows.get(t, {}).get("band", "?")
def tc(t):
    try: return int(rows.get(t, {}).get("tool_calls", 0))
    except ValueError: return 0

print(f"tasks with traces: {len(seq)}")
print(f"saw a failing test: {len(saw_fail)}   of those, retried an edit: {len(retried)}"
      f"  ({len(retried)/max(len(saw_fail),1):.1%})")
print()
print("band breakdown of the tasks that saw a failing test:")
for b, c in collections.Counter(band(t) for t in saw_fail).most_common():
    print(f"  {b:26s} {c:3d}")
print()
no_retry = saw_fail - retried
used = [tc(t) for t in no_retry if tc(t)]
if used:
    print(f"tasks that saw a failure and did NOT retry: {len(no_retry)}")
    print(f"  tool calls used: median {statistics.median(used):.0f}, max {max(used)}  (cap 60)")
    print(f"  with >=15 calls of headroom left: {sum(1 for u in used if u <= 45)}/{len(used)}")
print()
print("resolved among those that retried:",
      sum(1 for t in retried if str(rows.get(t, {}).get("resolved", "")).lower() == "true"),
      "/", len(retried))
print("resolved among those that did not:",
      sum(1 for t in no_retry if str(rows.get(t, {}).get("resolved", "")).lower() == "true"),
      "/", len(no_retry))
