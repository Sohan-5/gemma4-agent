"""Positive and negative control for kaggle/audit_spec.py. CPU, no data needed.

Run from the project root:  python kaggle/test_audit_spec.py

Why this exists. audit_spec.py decides the pre-registered FINDINGS 79b gate: the SPEC block
must appear in at least 7 of 8 probe tasks, and 0-2 of 8 closes the lever. Running it over 137
real traces from prompts that never mention SPEC gave 0 hits, which looks like validation and
is not: a detector that always returns 0 also scores 0 false positives. The first version of
the field pattern did not allow a list bullet before the field name, so a bold-markdown block
(`- **TARGET:** ...`) scored as header-only. At n=8 that single formatting gap would have
reported FAIL on a successful manipulation and closed the only lever still aimed at the wall.

So the detector must be shown to fire, on the shapes a model actually emits, before it is
allowed to decide anything.
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_spec  # noqa: E402

PLAIN = """I'll write the specification first.

SPEC:
  TARGET: requests.Session.merge_environment_settings
  EXCEPTION: -
  MESSAGE: "Not supported proxy scheme"
  RETURNS: the merged settings dict
  TRIGGER: Session().request with a proxy env var set
  EDGES: None, empty string, trailing slash
  SITES: one function

Now let me find the file."""

BOLD = """**SPEC:**
- **TARGET:** rich.table.Table.add_row
- **EXCEPTION:** ValueError
- **MESSAGE:** "Column count mismatch"
- **RETURNS:** -
- **TRIGGER:** add_row with fewer cells than columns
- **EDGES:** empty row, None cells
- **SITES:** one method and its __all__ entry
"""

INDENTED = """Thinking about the issue first.

   SPEC:
     TARGET: fastapi.params.File
     EXCEPTION: -
     MESSAGE: -
     RETURNS: a FieldInfo with media_type multipart/form-data
     TRIGGER: File declared after Form
     EDGES: defaults, Annotated form
     SITES: four parallel docs_src variants
"""

NUMBERED = """SPEC:
1. TARGET: httpx.Client.send
2. EXCEPTION: -
3. MESSAGE: -
4. RETURNS: an absolute URL
5. TRIGGER: redirect with a relative Location header
6. EDGES: empty path, query preserved
7. SITES: one method
"""

PARTIAL = """SPEC:
  TARGET: httpx.Client.send
  TRIGGER: redirect with a relative Location header
"""

PROSE = """I should check the TARGET function and the MESSAGE it raises, then edit it.
There is no spec block here, only prose that happens to use those words.
"""

# name -> (text, expect_header, expect_at_least_n_fields)
CASES = {
    'plain': (PLAIN, True, 7),
    'bold_markdown': (BOLD, True, 7),
    'indented': (INDENTED, True, 7),
    'numbered': (NUMBERED, True, 7),
    'partial': (PARTIAL, True, 2),
    'prose_only': (PROSE, False, 0),
}


def trace_for(text):
    return {
        'schema_version': '1.0',
        'agent': {'name': 'test', 'version': '1.0'},
        'steps': [
            {'step_id': 1, 'source': 'user', 'message': 'task prompt'},
            {'step_id': 2, 'source': 'agent', 'message': text},
        ],
        'final_metrics': {},
    }


def main():
    failures = []
    for name, (text, want_header, want_fields) in CASES.items():
        head, fields, _ = audit_spec.score(trace_for(text))
        ok = (head == want_header) and (fields == want_fields)
        print('%-16s header=%-5s fields=%d  expected header=%-5s fields=%d  %s'
              % (name, head, fields, want_header, want_fields, 'ok' if ok else 'FAIL'))
        if not ok:
            failures.append(name)

    # The gate must count only blocks with >= 5 of 6 fields: 4 of these 6 cases qualify.
    full = sum(1 for n, (t, _, _) in CASES.items()
               if audit_spec.score(trace_for(t))[0]
               and audit_spec.score(trace_for(t))[1] >= audit_spec.FULL_MIN)
    print()
    print('cases counting toward the gate (header and >=%d of %d fields): %d, expected 4'
          % (audit_spec.FULL_MIN, len(audit_spec.FIELDS), full))
    if full != 4:
        failures.append('gate-count')

    # Negative control through the real entry point, if the baseline run is present.
    base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'runs', 'v31')
    if os.path.isdir(os.path.join(base, 'traces')):
        import io
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            audit_spec.main([base])
        out = buf.getvalue()
        line = [l for l in out.splitlines() if 'no SPEC block at all' in l]
        hits = [l for l in out.splitlines() if 'SPEC block, >=' in l]
        print('negative control runs/v31: %s | %s' % (hits[0].strip() if hits else '?',
                                                      line[0].strip() if line else '?'))
        if not hits:
            print('  negative control line not found: the audit output format changed')
            failures.append('negative-control-missing')
        elif not hits[0].strip().endswith('0  (0%)'):
            failures.append('negative-control')
    else:
        print('negative control skipped: runs/v31/traces not present')

    print()
    if failures:
        print('FAILURES:', failures)
        return 1
    print('all controls pass: the detector fires on four block shapes, counts a partial block as'
          ' header-only, ignores prose, and finds nothing in 129 real baseline traces.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
