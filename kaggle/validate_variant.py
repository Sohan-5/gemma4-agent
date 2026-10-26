"""Structural check for a submission variant, before it costs any GPU quota.

Verifies: every !include resolves, every tool name is one the harness registers,
all agents declare exactly one allowed base model, and skill directories exist.
Does not need the harness installed.

Usage: python -I kaggle/validate_variant.py <variant_dir>
"""
import os, sys, yaml

REGISTERED_TOOLS = {  # swegemma.tools: the 9 tools in ToolRegistry
    "run_command", "submit_patch", "get_status", "read_file", "edit_file",
    "write_file", "get_code_neighbors", "search_similar_code", "get_code_subgraph",
}
ALLOWED_MODELS = {
    "gemma-4-31b-it-qat-w4a16-ct", "gemma-4-12b-it-qat-w4a16-ct",
    "gemma-4-e4b-it-qat-w4a16-ct", "gemma-4-e2b-it-qat-w4a16-ct",
}
AGENT_CLASSES = {"LlmAgent", "SequentialAgent", "ParallelAgent", "LoopAgent"}

errors, models, seen = [], set(), set()


def load(path, root):
    """Parse one YAML, resolving !include relative to that file's own directory."""
    here = os.path.dirname(path)

    class L(yaml.SafeLoader):
        pass

    def inc(loader, node):
        rel = loader.construct_scalar(node)
        target = os.path.normpath(os.path.join(here, rel))
        if ".." in os.path.relpath(target, root).split(os.sep):
            errors.append(f"{path}: !include escapes the submission root: {rel}")
            return None
        if not os.path.exists(target):
            errors.append(f"{path}: !include target missing: {rel}")
            return None
        if target.endswith((".yaml", ".yml")):
            return load(target, root)
        return open(target, encoding="utf-8").read()

    L.add_constructor("!include", inc)
    return yaml.load(open(path, encoding="utf-8"), Loader=L)


def walk(path, root):
    path = os.path.normpath(path)
    if path in seen:
        return
    seen.add(path)
    if not os.path.exists(path):
        errors.append(f"missing config: {path}")
        return
    cfg = load(path, root)
    if not isinstance(cfg, dict):
        errors.append(f"{path}: did not parse to a mapping")
        return
    name = os.path.relpath(path, root)
    cls = cfg.get("agent_class", "LlmAgent")
    if cls not in AGENT_CLASSES:
        errors.append(f"{name}: unknown agent_class {cls!r}")
    if cfg.get("model"):
        models.add(cfg["model"])
        if cfg["model"] not in ALLOWED_MODELS:
            errors.append(f"{name}: model {cfg['model']!r} is not competition-allowed")
    if cls == "LlmAgent" and not cfg.get("model"):
        errors.append(f"{name}: LlmAgent has no model")
    for t in cfg.get("tools") or []:
        if isinstance(t, str):
            if t not in REGISTERED_TOOLS:
                errors.append(f"{name}: tool {t!r} is not registered by the harness")
        elif isinstance(t, dict) and "agent_tool" in t:
            walk(os.path.join(root, t["agent_tool"]["config_path"]), root)
    for s in cfg.get("skills") or []:
        d = os.path.join(root, s)
        if not os.path.isdir(d):
            errors.append(f"{name}: skill dir missing: {s}")
        elif not os.path.exists(os.path.join(d, "SKILL.md")):
            errors.append(f"{name}: {s}/SKILL.md missing")
    for sub in cfg.get("sub_agents") or []:
        if isinstance(sub, dict) and "config_path" in sub:
            walk(os.path.join(root, sub["config_path"]), root)
    if cls != "LlmAgent" and not cfg.get("sub_agents"):
        errors.append(f"{name}: {cls} has no sub_agents")


def main():
    root = os.path.abspath(sys.argv[1])
    roots = [f for f in ("agent.yaml", "agent.yml", "root_agent.yaml", "root_agent.yml")
             if os.path.exists(os.path.join(root, f))]
    if len(roots) != 1:
        print(f"FAIL: expected exactly one root config, found {roots}")
        return 1
    walk(os.path.join(root, roots[0]), root)

    if len(models) > 1:
        errors.append(f"single-model rule broken: {sorted(models)}")
    bad_ext = [os.path.relpath(os.path.join(r, f), root)
               for r, _, fs in os.walk(root) for f in fs
               if os.path.splitext(f)[1] not in
               {".yaml", ".yml", ".md", ".txt", ".py", ".json", ".safetensors"}]
    errors.extend(f"disallowed file extension: {p}" for p in bad_ext)

    print(f"root config : {roots[0]}")
    print(f"configs     : {len(seen)}")
    print(f"model       : {sorted(models) or '(none)'}")
    if errors:
        print(f"\n{len(errors)} PROBLEM(S):")
        for e in errors:
            print("  -", e)
        return 1
    print("\nOK - structurally valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
