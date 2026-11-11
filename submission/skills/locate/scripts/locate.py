"""Rank the functions and classes most likely to need changing for an issue.

Usage:
    python3 locate.py "<keywords, identifiers or an error message from the issue>" [--root DIR] [--top 12]

Pure standard library, so it runs in any sandbox. It parses every non-test .py
file with `ast`, builds one search document per function/class (its name counts
triple, plus its path, docstring, identifiers and string literals), and ranks
them with BM25. Exact phrases from the query (e.g. an error message) that appear
in a definition get a large bonus. Output is short enough for a small model.
"""
import argparse
import ast
import math
import os
import re
import sys
from collections import Counter

SKIP_DIRS = {
    ".git", "__pycache__", "node_modules", "venv", ".venv", "env", "build", "dist",
    "site-packages", ".tox", ".mypy_cache", ".pytest_cache", "docs",
    "examples", "benchmarks", "tests", "test", "testing",
    # NOT docs_src: fastapi's gold patches live there (34 gold files / 15 dev tasks).
}
STOP = set("""a an and are as at be been but by can could do does for from had has have how i if in
into is it its may me might my no not of on or our should so some than that the their them then
there these they this to too use used using was we were what when where which while who will with
would you your get set new none true false self cls def return import call called calls when also
just like want expected actual instead error issue bug fix should would""".split())

TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
CAMEL_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def tokens(text):
    out = []
    for raw in TOKEN_RE.findall(text):
        low = raw.lower()
        parts = [p for chunk in raw.split("_") for p in CAMEL_RE.split(chunk) if p]
        if len(low) > 2 and low not in STOP:
            out.append(low)
        if len(parts) > 1:
            out.extend(p.lower() for p in parts if len(p) > 2 and p.lower() not in STOP)
    return out


def module_name(rel_path):
    mod = rel_path[:-3].replace(os.sep, ".")
    if mod.startswith("src."):
        mod = mod[4:]
    return mod[:-9] if mod.endswith(".__init__") else mod


def iter_defs(tree):
    """Yield (qualified_name, node) for every function and class, nested ones included."""
    stack = [(tree, "")]
    while stack:
        node, prefix = stack.pop()
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                q = f"{prefix}.{child.name}" if prefix else child.name
                yield q, child
                stack.append((child, q))
            elif not isinstance(child, (ast.Lambda,)):
                stack.append((child, prefix))


def build_docs(root):
    docs = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for fn in filenames:
            # Hidden files are skipped as well as hidden directories: the harness materialises
            # its own `.adk_exec_<hash>.py` wrapper into the workspace while a skill runs, and
            # in the v20 probe one of those outranked every real file in the repository at
            # score 45.0, burying `rich/console.py` beneath it (FINDINGS 28).
            if (not fn.endswith(".py") or fn.startswith(".") or fn.startswith("test_")
                    or fn.endswith("_test.py") or fn == "conftest.py"):
                continue
            path = os.path.join(dirpath, fn)
            rel = os.path.relpath(path, root)
            try:
                src = open(path, encoding="utf-8", errors="replace").read()
                tree = ast.parse(src)
            except (SyntaxError, ValueError, OSError):
                continue
            lines = src.splitlines()
            mod = module_name(rel)
            for qual, node in iter_defs(tree):
                end = getattr(node, "end_lineno", node.lineno)
                body = "\n".join(lines[node.lineno - 1:end])
                name_toks = tokens(node.name) * 3 + tokens(qual) + tokens(mod)
                body_toks = tokens(body[:6000])
                docs.append({
                    "file": rel, "line": node.lineno, "end": end, "name": f"{mod}.{qual}",
                    "kind": "class" if isinstance(node, ast.ClassDef) else "def",
                    "tf": Counter(name_toks + body_toks), "body": body,
                    "len": len(name_toks) + len(body_toks),
                })
    return docs


def phrases(query):
    """Quoted strings and long runs of words: likely error messages or exact snippets."""
    quoted = re.findall(r"[\"'`]([^\"'`]{6,})[\"'`]", query)
    idents = [w for w in re.findall(r"[A-Za-z_][A-Za-z0-9_.]{3,}", query) if "_" in w or "." in w or re.search(r"[a-z][A-Z]", w)]
    return [p.strip() for p in quoted + idents if p.strip()]


def rank(docs, query, k1=1.4, b=0.75):
    q = Counter(tokens(query))
    if not docs:
        return []
    n = len(docs)
    avg = sum(d["len"] for d in docs) / n or 1.0
    df = Counter()
    for d in docs:
        for t in q:
            if t in d["tf"]:
                df[t] += 1
    exact = phrases(query)
    scored = []
    for d in docs:
        s = 0.0
        for t, qf in q.items():
            tf = d["tf"].get(t)
            if not tf:
                continue
            idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            s += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * d["len"] / avg)) * (1 + math.log(qf))
        for p in exact:
            last = p.split(".")[-1]
            if p in d["body"]:
                s += 8.0
            if last and (d["name"].endswith("." + last) or d["name"] == last):
                s += 12.0
        if s > 0:
            scored.append((s, d))
    scored.sort(key=lambda x: -x[0])
    return scored


# Queries that are not queries: text copied verbatim out of the documentation instead of
# composed from the issue. In the n=129 Arm A run, 77 of 119 locate calls sent the example
# string from SKILL.md, which made the skill return the same file for 44 of 48 fastapi tasks
# at 29.5% hit@3 against 60.5% offline (FINDINGS 29). Refusing the canned query turns a
# plausible wrong ranking into a loud, actionable error.
CANNED = {
    "session.merge_environment_settings verify",
    "identifiers and error text from the issue",
    "identifiers or an error message from the issue",
    "keywords, identifiers or an error message from the issue",
    "query",
    "your query here",
    "words from the issue",
    "identifiers from the issue",
}


def is_canned(query):
    q = query.strip().strip("<>[]\"'").lower()
    q = re.sub(r"\s+", " ", q)
    return q in CANNED


def candidate_roots():
    """Every plausible repository root, best guess first.

    The agent's prompt and the harness tools all speak of `/workspace`, but that path only
    exists inside the harness's own resolution: a skill script is an ordinary subprocess and
    sees the real filesystem, where the task's checkout lives at
    /tmp/swegemma_sandbox_<id>/workspace. Hard-coding /workspace is why every edit-lines
    call in v18 failed with `no such file` and why locate indexed its own scripts directory
    (FINDINGS 25).

    Each sandbox builds its own venv, so when the script is run with that venv's
    interpreter, sys.executable names the task's sandbox exactly - no guessing between the
    sandboxes of tasks running in parallel. The later entries are fallbacks in case it is
    not, and the caller prints which one it used, so the traces say which layer fired.
    """
    import glob
    out = []

    exe = os.path.realpath(sys.executable)          # .../<sandbox>/venv/bin/python3
    parts = exe.split(os.sep)
    if 'venv' in parts:
        box = os.sep.join(parts[:parts.index('venv')])
        out.append(('sys.executable', os.path.join(box, 'workspace')))

    here = os.path.realpath(os.getcwd())            # walk up looking for a workspace/
    while True:
        out.append(('cwd-walk', os.path.join(here, 'workspace')))
        parent = os.path.dirname(here)
        if parent == here:
            break
        here = parent

    out.append(('literal', '/workspace'))
    for w in sorted(glob.glob('/tmp/*sandbox*/workspace')):
        out.append(('tmp-glob', w))

    seen, uniq = set(), []
    for how, p in out:
        if p not in seen and os.path.isdir(p):
            seen.add(p)
            uniq.append((how, p))
    return uniq


def resolve(rel, explicit=None):
    """Return (abs_path, note). `rel` decides between roots: it must exist under one."""
    if os.path.isabs(rel):
        return rel, 'absolute path as given'
    if explicit:
        return os.path.join(explicit, rel), 'root given on the command line'

    roots = candidate_roots()
    hits = [(how, r) for how, r in roots if os.path.exists(os.path.join(r, rel))]
    if len(hits) == 1 or (hits and hits[0][0] in ('sys.executable', 'cwd-walk')):
        how, r = hits[0]
        return os.path.join(r, rel), f'root {r} (found via {how})'
    if not hits:
        tried = ', '.join(r for _, r in roots) or 'none'
        return None, f'{rel} is not under any root I can see. Roots that exist: {tried}'
    tried = ', '.join(r for _, r in hits)
    return None, f'{rel} exists under more than one root ({tried}); pass --root to choose'


def repo_root():
    """Pick a root with no filename to disambiguate with.

    Any sandbox workspace is a Python checkout, so a directory holding one of these markers
    is the task's repository. sys.executable comes first and is decisive on its own; the
    glob is last and is only taken when exactly one candidate matches, so two tasks running
    in parallel can never silently search each other's checkout.
    """
    markers = ('setup.py', 'setup.cfg', 'pyproject.toml', '.git', 'tests')
    cands = [(how, r) for how, r in candidate_roots()
             if any(os.path.exists(os.path.join(r, m)) for m in markers)]
    if not cands:
        return None, 'no directory with a setup.py, pyproject.toml, .git or tests/ in it'
    if len(cands) == 1 or cands[0][0] in ('sys.executable', 'cwd-walk'):
        how, r = cands[0]
        return r, f'found via {how}'
    return None, 'more than one candidate (' + ', '.join(r for _, r in cands) + '); pass --root'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query", nargs="+")
    ap.add_argument("--root", default=None)
    ap.add_argument("--top", type=int, default=12)
    a = ap.parse_args()
    query = " ".join(a.query)
    print(f"# query: {query!r}")
    if not query.strip():
        # 15 of 188 calls in v25 sent an empty query: removing the documentation example
        # (FINDINGS 29) took away the only thing that showed what a query looks like.
        print("ERROR: the query is empty. Send 3-8 words copied from the issue:")
        print("  the function, class or parameter names it mentions;")
        print("  its error message in quotes;")
        print("  failing that, the nouns from the issue title.")
        return 2
    if is_canned(query):
        print("ERROR: that query is the example from the documentation, not this issue.")
        print("Call locate again with identifiers copied from the issue you are solving:")
        print("  the function or class names it mentions, the error message in quotes, or")
        print("  the parameter names it names. Do not reuse the example text.")
        return 2
    root, note = (a.root, "root given on the command line") if a.root else repo_root()
    if root is None:
        print(f"ERROR: cannot find the repository: {note}")
        return 2
    print(f"# searching {root} ({note})")
    docs = build_docs(root)
    hits = rank(docs, query)
    if not hits:
        print("No matches. Try other identifiers from the issue, or `grep -rn` a distinctive string.")
        return
    files = Counter()
    for s, d in hits[:60]:
        files[d["file"]] = max(files[d["file"]], s)
    print("Top files:")
    for f, s in files.most_common(5):
        print(f"  {f}  (score {s:.1f})")
    print("\nTop definitions (read these with read_file start_line/end_line):")
    for s, d in hits[: a.top]:
        print(f"  {d['file']}:{d['line']}-{d['end']}  {d['kind']} {d['name']}  (score {s:.1f})")


if __name__ == "__main__":
    sys.exit(main())
