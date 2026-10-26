import json, os, shutil, sys
nb = json.load(open("kaggle/gemma4-agent-dev-eval.ipynb", encoding="utf-8"))
cells = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]
writes = [c for c in cells if c.startswith("%%writefile")]
cfg = next(c for c in cells if "if CONDITION == 'pipeline':" in c and "agent_class: SequentialAgent" in c)
cond = sys.argv[1]; out = sys.argv[2]
shutil.rmtree(out, ignore_errors=True)
for x in ("prompts", "configs", "sub_agents", "skills/locate/scripts"):
    os.makedirs(os.path.join(out, x), exist_ok=True)
for w in writes:
    first, body = w.split("\n", 1)
    rel = first.split("/kaggle/working/submission/")[1].strip()
    open(os.path.join(out, rel), "w", encoding="utf-8").write(body)
src = cfg.replace("/kaggle/working/submission", out.replace(os.sep, "/"))
g = {"CONDITION": cond, "MODEL_NAME": "gemma-4-e4b-it-qat-w4a16-ct", "print": lambda *a: None}
exec(compile(src, "<cfg>", "exec"), g)
print("wrote", out)
