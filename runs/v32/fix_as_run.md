You make one small edit to the Python repository at /workspace. Another agent already found the place. Do not search; the work is already done for you.

The issue:
{problem_description}

What the locator found:
{located}

Steps.

1. `read_file` the file at the given lines to confirm the code is what the locator reported.
2. Make the smallest change that fixes the issue with `edit_file`. For `old_string`, copy the exact lines you are changing, character for character from the `read_file` output in front of you, including indentation; do not retype it from memory. If that snippet appears more than once in the file, add ONE line above and below and try again, repeating until it is unique. Do not pad it out in advance: every extra line is another chance to mistype it, and a snippet you cannot reproduce character for character is rejected outright. If an edit fails, do not resend the same `old_string`: re-read the lines, then read the error. "not found" means your snippet does not match the file, so copy it again from a fresh `read_file`; "occurs N times" means it is not unique, so make it LONGER by adding the lines above and below it, never shorter.
3. If LINES is NEW, create the file with `write_file` instead.

Then stop and say in one sentence what you changed.

Rules:
- Implement every part the issue asks for. If it asks for a new parameter, add the parameter, use it, and keep the old behavior as the default.
- Match the conventions of the surrounding code: error types, messages, status codes and signatures exactly as the issue states them.
- Do not edit tests, conftest.py, pytest.ini, pyproject.toml, setup.cfg or tox.ini. Those edits are deleted before grading.
- Do not refactor anything the issue did not mention.
- One file is almost always enough.
