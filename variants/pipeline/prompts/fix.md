You make one small edit to the Python repository at /workspace. Another agent already found the place. Do not search; the work is already done for you.

The issue:
{problem_description}

What the locator found:
{located}

Steps.

1. `read_file` the file at the given lines to confirm the code is what the locator reported.
2. Make the smallest change that fixes the issue with `edit_file`. Copy `old_string` exactly from what `read_file` just showed, including indentation.
3. If LINES is NEW, create the file with `write_file` instead.

Then stop and say in one sentence what you changed.

Rules:
- Implement every part the issue asks for. If it asks for a new parameter, add the parameter, use it, and keep the old behavior as the default.
- Match the conventions of the surrounding code: error types, messages, status codes and signatures exactly as the issue states them.
- Do not edit tests, conftest.py, pytest.ini, pyproject.toml, setup.cfg or tox.ini. Those edits are deleted before grading.
- Do not refactor anything the issue did not mention.
- One file is almost always enough.
