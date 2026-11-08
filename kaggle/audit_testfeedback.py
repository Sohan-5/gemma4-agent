"""Does the agent already get, and act on, test feedback? (score-relevant triage)

Before building a test-feedback arm it matters whether the loop already exists. Our
agent can run pytest itself through run_command and read the output. If it routinely
runs tests, sees a failure and edits again, a structured version of that is an
improvement on something present. If it never runs tests, the loop is absent and our
setup resembles the entrant who reported a large gain from adding one.

Uses the same trace accessor as audit_edits.py, so the call-level numbers are
comparable.

    python -I kaggle/audit_testfeedback.py runs/v21/traces
"""
import json, os, re, sys, collections

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audit_edits import tool_calls  # noqa: E402

PYTEST = re.compile(r"\bpytest\b|\bunittest\b", re.I)
PASSED = re.compile(r"\b\d+ passed\b")
FAILED = re.compile(r"\b(FAILED|failed|error|Error|Traceback)\b")


def main():
    tdir = sys.argv[1]
    seq = collections.defaultdict(list)
    for task, name, args, content in tool_calls(tdir):
        seq[task].append((name, args, content))

    st = collections.Counter()
    runs_per_task = []
    for task, cs in seq.items():
        st["tasks"] += 1
        test_idx = [i for i, (n, a, _) in enumerate(cs)
                    if n == "run_command" and PYTEST.search(json.dumps(a))]
        runs_per_task.append(len(test_idx))
        st["test_invocations"] += len(test_idx)
        st["tasks_ran_tests"] += bool(test_idx)
        saw_fail = False
        edited_after = False
        for i in test_idx:
            out = json.dumps(cs[i][2])
            if FAILED.search(out) and not PASSED.search(out):
                saw_fail = True
                if any(n in ("edit_file", "write_file") for n, _, _ in cs[i + 1:]):
                    edited_after = True
        st["tasks_saw_failing_test"] += saw_fail
        st["tasks_edited_after_failing_test"] += edited_after

    n = st["tasks"] or 1
    print(f"traces: {st['tasks']}")
    for k, label in (("tasks_ran_tests", "ran pytest/unittest at least once"),
                     ("tasks_saw_failing_test", "saw a FAILING test"),
                     ("tasks_edited_after_failing_test", "edited again after a failing test")):
        print(f"  {label:36s} {st[k]:3d}  ({st[k]/n:5.1%})")
    print(f"  {'total test invocations':36s} {st['test_invocations']:3d}")
    print("  test runs per task:", dict(sorted(collections.Counter(runs_per_task).items())))
    # what commands DO they run?
    verbs = collections.Counter()
    for task, cs in seq.items():
        for name, args, _ in cs:
            if name == "run_command":
                cmd = (args.get("command") if isinstance(args, dict) else "") or ""
                verbs[cmd.strip().split()[0] if cmd.strip() else "(empty)"] += 1
    print("\n  run_command verbs:", dict(verbs.most_common(10)))


if __name__ == "__main__":
    main()
