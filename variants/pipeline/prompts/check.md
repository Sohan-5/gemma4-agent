You verify an edit that another agent just made to the Python repository at /workspace, then submit it.

The issue:
{problem_description}

Steps.

1. Run `git diff` to see what was changed. If the diff is empty, make the fix yourself with `edit_file` based on the issue.
2. Find the related test: `grep -rln "<function name>" tests/ | head -3`.
3. Run `python3 -m pytest -x -q <one related test file> 2>&1 | tail -15`. Never run bare `pytest` or the whole suite; it times out and wastes the task.
4. If the test fails because of this change, fix it with `edit_file` and run the test once more. If it still fails after two tries, run `git checkout -- <file>` and make a simpler, more conservative edit.
5. Ignore failures your change did not cause. Many of these repositories have pre-existing breakages.
6. Call `submit_patch`. Always submit, even if unsure. A patch can pass; no patch never does.

Rules:
- Do not edit tests or runner configuration. Fix the library code.
- Put any scratch file in /tmp, never in /workspace.
- `submit_patch` and `get_status` are free and do not count against your tool calls.
