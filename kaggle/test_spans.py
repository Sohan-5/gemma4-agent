"""Unit-test assistant_char_spans against the template structure maskcheck v13 observed.

The function lives inside two notebook builders as a string, so it is never executed on this
laptop and a bug in it costs GPU hours to discover. v13 cost nothing only because a
diagnostic happened to print coverage; the assertions around it all passed at 2.3%
supervision. This extracts the function from the builder source and exercises it on the real
marker layout.

The layout, from maskcheck v13 section 5c (one `<|turn>model`, seven `<turn|>`):

    <|turn>system\\n...<turn|>\\n<|turn>user\\n...<turn|>\\n<|turn>model\\n
    <|tool_call>call:a{...}<tool_call|><|tool_response>response:a{...}<tool_response|>note<turn|>
    <|tool_call>call:b{...}<tool_call|><|tool_response>response:b{...}<tool_response|>note<turn|>
    ...

The second and later model messages have NO opener of their own. A region that ends at the
first `<turn|>` therefore sees one turn out of seven.

  python -I kaggle/test_spans.py
"""
import io
import re
import sys

TURN_OPEN, TURN_CLOSE = '<|turn>model', '<turn|>'
TR_OPEN, TR_CLOSE = '<|tool_response>', '<tool_response|>'


def load(path):
    """Pull assistant_char_spans out of a builder and compile it."""
    src = io.open(path, encoding='utf-8').read()
    m = re.search(r'def assistant_char_spans\(.*?\n    return spans', src, re.S)
    assert m, 'span finder not found in %s' % path
    body = m.group(0).replace('\\"\\"\\"', '"""')
    ns = {'TURN_OPEN': TURN_OPEN, 'TURN_CLOSE': TURN_CLOSE,
          'TR_OPEN': TR_OPEN, 'TR_CLOSE': TR_CLOSE, 'chr': chr, 'len': len, 'min': min}
    exec(compile(body, path, 'exec'), ns)
    return ns['assistant_char_spans']


def render(n_turns, note='Now let us test the fix:', closed=True, closers=True):
    """Build rendered text with the layout above: ONE model opener, n closers.

    `closers=False` omits EVERY `<turn|>` between turns, which is the inferred
    NARRATION_CHARS=0 layout. `closed=False` keeps the closers but drops only the final one,
    which is a trajectory that ends mid-turn. These are different cases and were conflated in
    the first version of this file: `closed=False` alone still emits n-1 closers, so a case
    labelled "no closers" was in fact testing "all but the last".
    """
    head = ('<|turn>system\nYou fix one issue.<turn|>\n'
            '<|turn>user\n[ISSUE] something is broken [/ISSUE]<turn|>\n'
            '<|turn>model\n')
    out = [head]
    for k in range(n_turns):
        out.append('<|tool_call>call:run_command{command:<|"|>cmd%d<|"|>}<tool_call|>' % k)
        out.append('<|tool_response>response:run_command{value:<|"|>out%d<|"|>}<tool_response|>' % k)
        out.append(note)
        if closers and (closed or k < n_turns - 1):
            out.append(TURN_CLOSE)
    return ''.join(out)


def check(fn, label):
    fails = []

    for n in (1, 3, 7):
        text = render(n)
        spans = fn(text)
        covered = ''.join(text[a:b] for a, b in spans)
        calls = covered.count('<|tool_call>')
        if calls != n:
            fails.append('%d turns: %d of %d calls covered' % (n, calls, n))
        # Tool responses must NOT be supervised: that is what the inner loop subtracts.
        if 'response:run_command' in covered:
            fails.append('%d turns: tool response leaked into the spans' % n)
        # The system prompt and issue must stay out.
        if 'You fix one issue' in covered or '[ISSUE]' in covered:
            fails.append('%d turns: prompt leaked into the spans' % n)
        # The note is the point of the change, so it must be present.
        if covered.count('Now let us test the fix:') != n:
            fails.append('%d turns: notes kept %d of %d'
                         % (n, covered.count('Now let us test the fix:'), n))
        # Closers are supervised on purpose: stopping is behaviour to learn.
        if covered.count(TURN_CLOSE) != n:
            fails.append('%d turns: %d of %d closers supervised'
                         % (n, covered.count(TURN_CLOSE), n))

    # A trajectory that ends mid-turn (no final closer) must still be supervised, not dropped.
    text = render(4, closed=False)
    spans = fn(text)
    covered = ''.join(text[a:b] for a, b in spans)
    if covered.count('<|tool_call>') != 4:
        fails.append('unclosed final turn: %d of 4 calls covered'
                     % covered.count('<|tool_call>'))

    # Turns with no note but closers still present. A hypothetical layout, kept because it is
    # the harder case for the finder, not because the template is known to produce it.
    text = render(5, note='')
    spans = fn(text)
    covered = ''.join(text[a:b] for a, b in spans)
    if covered.count('<|tool_call>') != 5:
        fails.append('no-note turns WITH closers: %d of 5 calls covered'
                     % covered.count('<|tool_call>'))

    # The inferred NARRATION_CHARS=0 layout: no notes AND no closers between turns, so the
    # whole trajectory is one region. Inferred, not observed - it is the only thing that
    # explains the v3 corpus reaching 22.7% supervision where this one reached 2.3% - so it
    # is tested as a layout the finder must handle, not asserted as a fact about the template.
    text = render(5, note='', closers=False)
    spans = fn(text)
    covered = ''.join(text[a:b] for a, b in spans)
    if covered.count('<|tool_call>') != 5:
        fails.append('inferred v3 layout (no notes, no closers): %d of 5 calls covered'
                     % covered.count('<|tool_call>'))

    # Must terminate.
    if len(fn(render(40))) > 200:
        fails.append('span count implausible on 40 turns - possible spin')

    print('=' * 70)
    print(label)
    for f in fails:
        print('  FAIL:', f)
    if not fails:
        text = render(7)
        spans = fn(text)
        cov = sum(b - a for a, b in spans)
        print('  PASS: all 7 calls and notes supervised, responses and prompt excluded,'
              '\n        unclosed turns kept, both no-note layouts kept. %d spans, %d of %d chars.'
              % (len(spans), cov, len(text)))
    return fails


def main():
    bad = 0
    for p in ('kaggle/build_mask_nb.py', 'kaggle/build_train_nb.py'):
        bad += len(check(load(p), p))
    print()
    if bad:
        print('%d failure(s)' % bad)
        return 1
    print('both builders agree with the observed template layout')
    return 0


if __name__ == '__main__':
    sys.exit(main())
