"""Compare query-construction strategies for the `locate` skill.

Checks out each task once, then ranks several query styles against the same
index, so the only thing that varies is the query. Scores function-level hit@k
against the gold definitions derived from the reference patch.

Usage: python -I kaggle/locate_queries.py --repos <dir> --tasks reference/tasks.jsonl
"""
import argparse, json, os, re, sys, tempfile, shutil
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "submission", "skills", "locate", "scripts"))
import locate                      # noqa: E402
from locate_bench import patch_targets, gold_defs, checkout, REPO_DIR  # noqa: E402

BACKTICK = re.compile(r"`([^`\n]{2,80})`")
QUOTED = re.compile(r"[\"']([^\"'\n]{6,120})[\"']")
DOTTED = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+\b")
SNAKE = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")
CAMEL = re.compile(r"\b[A-Z][a-z0-9]+(?:[A-Z][a-z0-9]+)+\b")
PATHS = re.compile(r"\b[\w/]+\.py\b")
TRACEBACK = re.compile(r'File "([^"]+\.py)", line (\d+), in (\S+)')


def code_terms(text):
    """Identifiers, quoted strings and code spans an engineer would grep for."""
    out = []
    for rx in (BACKTICK, QUOTED):
        out += [m.strip() for m in rx.findall(text)]
    for rx in (DOTTED, SNAKE, CAMEL, PATHS):
        out += rx.findall(text)
    out += [f"{fn} {func}" for fn, _, func in TRACEBACK.findall(text)]
    seen, uniq = set(), []
    for t in out:
        if t.lower() not in seen:
            seen.add(t.lower()); uniq.append(t)
    return uniq


def q_raw(t):       return t["problem_statement"]
def q_head(t):      return t["problem_statement"][:600]
def q_code(t):      return " ".join(code_terms(t["problem_statement"])) or t["problem_statement"]
def q_code_head(t): return (" ".join(code_terms(t["problem_statement"])) + " " +
                            t["problem_statement"][:600])
def q_code_x3(t):
    """Code terms repeated so BM25 weights them above prose, plus the prose."""
    c = " ".join(code_terms(t["problem_statement"]))
    return (c + " ") * 3 + t["problem_statement"]

MODES = {"raw": q_raw, "head600": q_head, "code_only": q_code,
         "code+head": q_code_head, "code_x3+full": q_code_x3}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repos", required=True)
    ap.add_argument("--tasks", required=True)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(a.tasks, encoding="utf-8") if l.strip()]
    if a.limit:
        rows = rows[:a.limit]

    hits = defaultdict(Counter); per_repo = defaultdict(lambda: defaultdict(Counter))
    n = 0
    for i, task in enumerate(rows, 1):
        tmp = tempfile.mkdtemp(prefix="locq_")
        try:
            checkout(os.path.join(a.repos, REPO_DIR[task["repo"]]), task["base_commit"], tmp)
            gold = gold_defs(tmp, patch_targets(task["patch"]))
            docs = locate.build_docs(tmp)
            n += 1
            line = []
            for mode, fn in MODES.items():
                names = [d["name"] for _, d in locate.rank(docs, fn(task))]
                for k in (1, 3, 10):
                    h = bool(gold & set(names[:k]))
                    hits[mode][k] += h
                    per_repo[mode][task["repo"]][k] += h
                per_repo[mode][task["repo"]]["n"] += 1
                line.append(f"{mode}:{next((j+1 for j,x in enumerate(names) if x in gold), 0)}")
            print(f"[{i}/{len(rows)}] {task['instance_id']:<20} " + " ".join(line), flush=True)
        except Exception as e:
            print(f"[{i}/{len(rows)}] {task['instance_id']:<20} ERROR {type(e).__name__}: {e}", flush=True)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    print(f"\n=== function-level hit@k over {n} tasks ===")
    print(f"{'query mode':16s} {'hit@1':>8s} {'hit@3':>8s} {'hit@10':>8s}")
    for mode in MODES:
        print(f"{mode:16s} " + "".join(f"{hits[mode][k]/n:8.1%}" for k in (1, 3, 10)))
    print("\nper-repo hit@3:")
    repos = sorted({r["repo"] for r in rows})
    print(f"{'query mode':16s} " + "".join(f"{r.split('/')[-1]:>12s}" for r in repos))
    for mode in MODES:
        print(f"{mode:16s} " + "".join(
            f"{per_repo[mode][r][3]:>5d}/{per_repo[mode][r]['n']:<6d}" for r in repos))


if __name__ == "__main__":
    main()
