"""Unit-test the ACTION_ONLY change in convert_trajectories.py, on a laptop, for free.

FINDINGS 56 identified the cause of both adapter failures as the corpus's narration, and the
fix as emptying the assistant's `content` on turns that also make a tool call. This checks the
converter does exactly that and nothing else: the calls survive with their arguments intact,
the narration is gone from acting turns, and a turn that makes no call follows
DROP_SILENT_TURNS rather than a guess.

The real test - that the rendered, tokenized, supervised span contains the call and no
narration - needs the tokenizer and belongs in the maskcheck CPU kernel, which costs no GPU
quota. This is the part that can be checked here.

  python -I kaggle/test_action_only.py
"""
import json, re, sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import convert_trajectories as C

SCAFFOLD = re.compile(r'##+\s*Phase|\*\*Phase\s|Phase\s+[0-9]+\s*[.:]')

PHASE = '## Phase 1. READING: Understanding the Problem\n\nThe user wants me to fix a bug.'

ROW = {
    'repo': 'pallets/click',          # not a dev repo
    'license': 'BSD-3-Clause',
    'trajectory': [
        {'role': 'user', 'content': 'Status code 425 is wrong in the codes table.'},
        {'role': 'assistant', 'content': PHASE, 'tool_calls': [
            {'function': {'name': 'execute_bash',
                          'arguments': json.dumps({'command': 'grep -rn "425" src/'})}}]},
        {'role': 'tool', 'content': 'src/codes.py:12: 425: ("unordered",),'},
        {'role': 'assistant', 'content': 'Thinking about it with no action taken.'},
        {'role': 'assistant', 'content': '## Phase 3. EDITING', 'tool_calls': [
            {'function': {'name': 'str_replace_editor',
                          'arguments': json.dumps({'command': 'str_replace',
                                                   'path': '/workspace/src/codes.py',
                                                   'old_str': '425: ("unordered",),',
                                                   'new_str': '425: ("too_early",),'})}}]},
        {'role': 'tool', 'content': 'edited'},
        {'role': 'assistant', 'content': '## Phase 5. DONE', 'tool_calls': [
            {'function': {'name': 'finish', 'arguments': '{}'}}]},
    ],
}

SYSTEM = 'You fix one issue in the Python repository at /workspace.'


def main():
    fails = []
    if not C.ACTION_ONLY:
        fails.append('ACTION_ONLY is False, so this test is checking the old behaviour')

    msgs, reason = C.convert_trajectory(ROW, SYSTEM)
    if msgs is None:
        print('converter rejected the row:', reason)
        raise SystemExit(1)

    acting = [m for m in msgs if m.get('role') == 'assistant' and m.get('tool_calls')]
    talking = [m for m in msgs if m.get('role') == 'assistant' and not m.get('tool_calls')]
    print('assistant turns: %d acting, %d narration-only' % (len(acting), len(talking)))

    if len(acting) != 3:
        fails.append('expected 3 acting turns, got %d' % len(acting))

    # NARRATION_CHARS = 0 is the old behaviour: acting turns carry nothing. Above 0 they must
    # carry a SHORT, SCAFFOLDING-FREE note. Checking only "content is empty" would pass
    # vacuously the moment the knob is turned on, which is the FINDINGS 58 failure.
    if C.NARRATION_CHARS:
        with_note = [m for m in acting if (m.get('content') or '').strip()]
        if not with_note:
            fails.append('NARRATION_CHARS=%d but no acting turn carries a note'
                         % C.NARRATION_CHARS)
        for m in acting:
            t = m.get('content') or ''
            if len(t) > C.NARRATION_CHARS:
                fails.append('note is %d chars, over NARRATION_CHARS=%d: %r'
                             % (len(t), C.NARRATION_CHARS, t[:60]))
            if SCAFFOLD.search(t):
                fails.append('scaffolding survived into a kept note: %r' % t[:80])
            if t and t != t.strip():
                fails.append('note is not stripped: %r' % t[:60])
    else:
        for m in acting:
            if m.get('content'):
                fails.append('acting turn still carries content: %r' % m['content'][:60])

    # A no-call turn survives unless DROP_SILENT_TURNS is on. This assertion was briefly
    # inverted on the strength of a maskcheck figure measured against data the change had
    # never reached; it follows the flag now rather than that reading.
    want = 0 if C.DROP_SILENT_TURNS else 1
    if len(talking) != want:
        fails.append('expected %d narration-only turn(s) with DROP_SILENT_TURNS=%s, got %d'
                     % (want, C.DROP_SILENT_TURNS, len(talking)))

    # The actions themselves must be untouched by the change.
    names = [c['function']['name'] for m in acting for c in m['tool_calls']]
    if names != ['run_command', 'edit_file', 'submit_patch']:
        fails.append('tool calls changed: %r' % (names,))
    edit = [c for m in acting for c in m['tool_calls']
            if c['function']['name'] == 'edit_file']
    args = json.loads(edit[0]['function']['arguments']) if edit else {}
    if args.get('old_string') != '425: ("unordered",),':
        fails.append('edit_file old_string mangled: %r' % (args.get('old_string'),))
    if args.get('new_string') != '425: ("too_early",),':
        fails.append('edit_file new_string mangled: %r' % (args.get('new_string'),))

    # Phase SCAFFOLDING may never reach a supervised acting turn, whether or not a note is
    # kept. The note itself is allowed; the headers are not.
    blob = json.dumps(acting)
    for needle in ('## Phase', 'Phase 1.', 'Phase 3.', 'Phase 5.'):
        if needle in blob:
            fails.append('scaffolding %r leaked into an acting turn' % needle)

    problems = C.check_messages(msgs)
    if problems:
        fails.append('structural check failed: %r' % (problems,))

    print()
    if fails:
        for f in fails:
            print('FAIL:', f)
        raise SystemExit(1)
    notes = [(m.get('content') or '') for m in acting]
    print('notes kept on acting turns: %d of %d, mean %d chars (NARRATION_CHARS=%d)'
          % (sum(1 for t in notes if t.strip()), len(notes),
             sum(len(t) for t in notes) / max(len(notes), 1), C.NARRATION_CHARS))
    for t in notes:
        print('   note: %r' % (t[:90] or '(empty)'))
    print('PASS: acting turns carry the call; notes are short and scaffolding-free; '
          'arguments intact; no-call turns follow DROP_SILENT_TURNS; structure clean.')


if __name__ == '__main__':
    main()
