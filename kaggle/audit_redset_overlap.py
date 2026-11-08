"""Are the 62 who submitted on red the SAME 62 as right_place_wrong_patch?

Two counts in v21 both equal 62: tasks that saw a failing test and never edited
again, and tasks whose band is right_place_wrong_patch. Equal counts are not the
same set, and the difference decides how much mass the red-test fix can address.
"""
import csv, json, os, re, sys, collections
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

red_no_retry = set()
for task, cs in seq.items():
    idx = [i for i, (n, a, _) in enumerate(cs) if n == "run_command" and PYTEST.search(json.dumps(a))]
    saw = any(FAILED.search(json.dumps(cs[i][2])) and not PASSED.search(json.dumps(cs[i][2])) for i in idx)
    retried = any(n in ("edit_file", "write_file") for i in idx for n, _, _ in cs[i + 1:])
    if saw and not retried:
        red_no_retry.add(task)

rpwp = {t for t, r in rows.items() if r.get("band") == "right_place_wrong_patch"}
print(f"submitted on red, never retried : {len(red_no_retry)}")
print(f"band == right_place_wrong_patch : {len(rpwp)}")
print(f"intersection                    : {len(red_no_retry & rpwp)}")
print(f"red-no-retry but NOT rpwp       : {len(red_no_retry - rpwp)}")
print(f"rpwp but did NOT submit on red  : {len(rpwp - red_no_retry)}")
print()
print("bands of the red-no-retry set:")
for b, c in collections.Counter(rows[t]["band"] for t in red_no_retry if t in rows).most_common():
    print(f"  {b:26s} {c:3d}")
print()
u = red_no_retry | rpwp
print(f"union (tasks the fix could plausibly touch): {len(u)} of {len(rows)}")
