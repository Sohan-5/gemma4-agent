"""Offline hit@k benchmark for the `locate` skill.

Scores locate against the 129 public dev tasks without using any GPU quota.
For each task it checks the repository out at `base_commit`, derives the gold
functions/classes from the reference patch, runs locate's ranking, and reports
file-level and function-level hit@1/3/10.

Repos come from ordinary GitHub clones (all 129 base_commits resolve), not the
20 GiB `snapshots/` download; file contents at a commit are identical either way.

Usage:
    python -I kaggle/locate_bench.py --repos <dir-of-clones> --tasks reference/tasks.jsonl
        [--limit N] [--out results_locate.csv]
"""
import argparse, ast, csv, json, os, re, subprocess, sys, tempfile, shutil, time
from collections import Counter, defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "submission", "skills", "locate", "scripts"))
import locate  # noqa: E402  (the skill under test)

REPO_DIR = {"fastapi/fastapi": "fastapi", "Textualize/rich": "rich",
            "psf/requests": "requests", "encode/httpx": "httpx"}
HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", re.M)
NEWFILE = re.compile(r"^\+\+\+ b/(\S+)", re.M)


def patch_targets(patch):
    """{file: set(line numbers touched in the post-patch file)} from a unified diff."""
    out = defaultdict(set)
    cur = None
    for line in patch.splitlines():
        m = NEWFILE.match(line)
        if m:
            cur = m.group(1)
            continue
        m = HUNK.match(line)
        if m and cur:
            start, count = int(m.group(1)), int(m.group(2) or 1)
            out[cur].update(range(start, start + count))
    return out


def gold_defs(root, targets):
    """Enclosing function/class names for the patched lines, as locate would name them."""
    gold = set()
    for rel, lines in targets.items():
        path = os.path.join(root, rel.replace("/", os.sep))
        if not (rel.endswith(".py") and os.path.exists(path)):
            continue
        try:
            tree = ast.parse(open(path, encoding="utf-8", errors="replace").read())
        except (SyntaxError, ValueError):
            continue
        mod = locate.module_name(rel.replace("/", os.sep))
        for qual, node in locate.iter_defs(tree):
            end = getattr(node, "end_lineno", node.lineno)
            if any(node.lineno <= ln <= end for ln in lines):
                gold.add(f"{mod}.{qual}")
    return gold


def checkout(repo_dir, commit, dest):
    """Extract the repo at `commit`. Tolerates per-entry tar failures (on Windows,
    symlinks such as requests' tests/certs/*/ca cannot be created) as long as the
    Python sources we actually rank came out; non-.py files are never indexed."""
    tar = subprocess.Popen(["git", "-C", repo_dir, "archive", commit], stdout=subprocess.PIPE)
    r = subprocess.run(["tar", "-x", "-C", dest], stdin=tar.stdout, capture_output=True)
    tar.stdout.close(); tar.wait()
    n_py = sum(1 for _, _, fs in os.walk(dest) for f in fs if f.endswith(".py"))
    if n_py == 0:
        raise RuntimeError(f"extraction produced no .py files: {r.stderr.decode()[:200]}")
    return n_py


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repos", required=True, help="directory holding the four clones")
    ap.add_argument("--tasks", required=True)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default="results_locate.csv")
    a = ap.parse_args()

    rows = [json.loads(l) for l in open(a.tasks, encoding="utf-8") if l.strip()]
    if a.limit:
        rows = rows[:a.limit]

    hits = Counter(); per_repo = defaultdict(Counter)
    records = []
    for i, task in enumerate(rows, 1):
        repo_dir = os.path.join(a.repos, REPO_DIR[task["repo"]])
        tmp = tempfile.mkdtemp(prefix="locbench_")
        rec = {"instance_id": task["instance_id"], "repo": task["repo"]}
        try:
            t0 = time.time()
            checkout(repo_dir, task["base_commit"], tmp)
            targets = patch_targets(task["patch"])
            gold_files = {f for f in targets if f.endswith(".py")}
            gold = gold_defs(tmp, targets)

            docs = locate.build_docs(tmp)
            ranked = locate.rank(docs, task["problem_statement"])
            names = [d["name"] for _, d in ranked]
            files = []
            for _, d in ranked:
                f = d["file"].replace(os.sep, "/")
                if f not in files:
                    files.append(f)

            rec.update(n_gold_defs=len(gold), n_gold_files=len(gold_files),
                       n_defs_indexed=len(docs), seconds=round(time.time() - t0, 2))
            for k in (1, 3, 10):
                fh = bool(gold_files & set(files[:k]))
                dh = bool(gold & set(names[:k]))
                rec[f"file_hit@{k}"] = int(fh); rec[f"def_hit@{k}"] = int(dh)
                hits[f"file@{k}"] += fh; hits[f"def@{k}"] += dh
                per_repo[task["repo"]][f"file@{k}"] += fh
                per_repo[task["repo"]][f"def@{k}"] += dh
            rec["gold_rank"] = next((j + 1 for j, n in enumerate(names) if n in gold), 0)
            per_repo[task["repo"]]["n"] += 1
        except Exception as e:  # keep going; a dead task should not kill the run
            rec["error"] = f"{type(e).__name__}: {e}"
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        records.append(rec)
        print(f"[{i}/{len(rows)}] {rec['instance_id']:<22} "
              f"rank={rec.get('gold_rank','-')} {rec.get('seconds','-')}s {rec.get('error','')}",
              flush=True)

    n = sum(1 for r in records if "error" not in r)
    print(f"\n=== {n}/{len(records)} tasks scored ===")
    for lvl in ("file", "def"):
        print(f"{lvl:>5} hit@1/3/10: " +
              "  ".join(f"{hits[f'{lvl}@{k}']/n:6.1%}" for k in (1, 3, 10)))
    print("\nper repo (def hit@3):")
    for repo, c in sorted(per_repo.items()):
        print(f"  {repo:20s} {c['def@3']}/{c['n']}")

    cols = sorted({k for r in records for k in r})
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(records)
    print(f"\nwrote {a.out}")


if __name__ == "__main__":
    main()
