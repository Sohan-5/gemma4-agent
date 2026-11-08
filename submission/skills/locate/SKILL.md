---
name: locate
description: Ranks the functions and classes most likely to need changing for an issue. Run it first, before grep or reading files.
---

# locate

Finds where an issue lives in the repository in under a second. It ranks every non-test function and class by how well it matches your query, and returns file paths with exact line ranges.

## How to run

```
run_skill_script(skill_name="locate", file_path="scripts/locate.py",
                 positional_args=["<replace this with names and error text from THIS issue>"])
```

**Write the query yourself from the issue in front of you.** The placeholder above is not a
query; neither is any example text. The script checks for copied example text and refuses to
search, costing you the call. Build the query from the issue: the function, class or parameter
names it mentions, and its error message in quotes.

**Both named arguments are required.** `skill_name` is always exactly `locate` and `file_path` is always exactly `scripts/locate.py`; the query is the **positional argument**, never `file_path`. Each mistake costs a whole call and was measured in v19–v20:

| If you call it like this | you get |
| --- | --- |
| no `skill_name` | `Argument 'skill_name' is required.` |
| `skill_name="scripts/locate.py"` | `Skill 'scripts/locate.py' not found.` |

One argument: a query made from the issue.

A good query is 3-8 words taken from the issue text, mixing:
- the identifiers it names (function, class or parameter names), written as they appear
- its error message, in quotes
- a few words for the behavior that is wrong

So an issue reporting that a header is dropped across a redirect, naming `rebuild_auth`,
becomes a query of that function name plus the words describing the loss - built from that
issue's own words, which are different in every task.

## How to use the output

Two lists come back. **"Top files" is the more reliable one** - use it to pick which file to work in. The definition list below it gives you a starting line range, but it is right less often, so treat it as a hint, not an answer.

Each definition looks like `path/to/file.py:120-158  def pkg.module.Class.method`.

1. Take the top file.
2. `grep -n "<identifier>" path/to/file.py` for names from the issue to find the exact line.
3. `read_file(path, start_line, end_line)` around that line.

If the file turns out to be wrong, move to the next file in the list rather than re-running with new words.
