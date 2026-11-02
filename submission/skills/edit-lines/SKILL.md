---
name: edit-lines
description: Replaces a range of lines in a file by line number, with no old_string to match. Use it instead of edit_file whenever an edit_file call has failed.
---

# edit-lines

Replaces lines in a file by **line number**, so you never have to reproduce the existing text. `edit_file` fails whenever your `old_string` does not match the file character for character; this cannot fail that way.

It also refuses to write a Python file that would no longer parse, and prints the exact lines back to you instead, so a broken indent costs you one call rather than your patch.

## How to run

```
run_skill_script(skill_name="edit-lines", file_path="scripts/edit_lines.py",
                 positional_args=["fastapi/params.py", "120", "124", "    if value is None:\n        return default\n"])
```

The four arguments are the path, the first line to replace, the last line to replace, and the replacement text.

- Both line numbers are **1-indexed and inclusive**, the same numbers `read_file` prints.
- The replacement text replaces those lines entirely. Include the leading indentation on every line.
- To **insert** without deleting, pass a last line one less than the first: `["x.py", "40", "39", "    new_line\n"]` inserts before line 40.

## How to use it

1. `read_file(path, start_line, end_line)` so you can see the line numbers.
2. Count the exact lines you want to replace.
3. Call `edit-lines` with those numbers and the new code.

If it answers `REFUSED`, your replacement would have broken the file. It prints the original lines; fix your indentation to match and call it again.
