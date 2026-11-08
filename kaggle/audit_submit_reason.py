"""Why does the agent submit on a red test? Read its own stated reasoning.

Looks at the thinking text immediately before submit_patch in tasks that watched a
test fail and never edited again, and counts which justification it gives.
"""
import json, os, re, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audit_edits import tool_calls  # noqa: E402

PYTEST = re.compile(r"\bpytest\b|\bunittest\b", re.I)
PASSED = re.compile(r"\b\d+ passed\b")
FAILED = re.compile(r"\b(FAILED|failed|error|Error|Traceback)\b")
PAT = {
    "unrelated/pre-existing": re.compile(r"unrelated|pre-?existing|not caused by|did not cause|unaffected", re.I),
    "always submit / instructed": re.compile(r"always submit|must submit|instructed to submit|submit (?:anyway|regardless|even if)", re.I),
    "budget/time": re.compile(r"running out|budget|tool calls remaining|limited time|out of time", re.I),
    "believes it is correct": re.compile(r"(fix|change|patch) is correct|confident|should (?:be )?(?:work|correct)", re.I),
}

tdir = sys.argv[1]
seq = collections.defaultdict(list)
for task, name, args, content in tool_calls(tdir):
    seq[task].append((name, args, content))

targets = []
for task, cs in seq.items():
    idx = [i for i, (n, a, _) in enumerate(cs) if n == "run_command" and PYTEST.search(json.dumps(a))]
    bad = any(FAILED.search(json.dumps(cs[i][2])) and not PASSED.search(json.dumps(cs[i][2])) for i in idx)
    if bad and not any(n in ("edit_file", "write_file")
                       for i in idx for n, _, _ in cs[i + 1:]):
        targets.append(task)

hits = collections.Counter()
examples = {}
for task in targets:
    t = json.load(open(os.path.join(tdir, f"trace_{task}.json"), encoding="utf-8"))
    think = " ".join(str(s.get("message") or "") for s in t.get("steps", [])
                     if (s.get("extra") or {}).get("event_type") == "thinking")
    tail = think[-2500:]
    for k, rx in PAT.items():
        m = rx.search(tail)
        if m:
            hits[k] += 1
            examples.setdefault(k, (task, tail[max(0, m.start() - 120):m.end() + 120]))
print(f"tasks that saw a failing test and never retried: {len(targets)}")
for k, c in hits.most_common():
    print(f"  {k:28s} {c:3d}  ({c/max(len(targets),1):5.1%})")
print()
for k, (task, snip) in examples.items():
    print(f"--- {k}  [{task}]")
    print("   ", " ".join(snip.split())[:260])
