"""Unit-test the ACTION_ONLY change in convert_trajectories.py, on a laptop, for free.

FINDINGS 56 identified the cause of both adapter failures as the corpus's narration, and the
fix as emptying the assistant's `content` on turns that also make a tool call. This checks the
converter does exactly that and nothing else: the calls survive with their arguments intact,
the narration is gone from acting turns, and a narration-only turn is still kept, because a
turn with no call is the model reasoning rather than imitating the corpus's scaffolding.

The real test - that the rendered, tokenized, supervised span contains the call and no
narration - needs the tokenizer and belongs in the maskcheck CPU kernel, which costs no GPU
quota. This is the part that can be checked here.

  python -I kaggle/test_action_only.py
"""
import json, sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import convert_trajectories as C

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
    for m in acting:
        if m.get('content'):
            fails.append('acting turn still carries content: %r' % m['content'][:60])

    # A turn with no call is the model's own reasoning, not the corpus's scaffolding, so it
    # stays. If this ever becomes 0 the converter is dropping reasoning it should keep.
    if len(talking) != 1:
        fails.append('expected the 1 narration-only turn to survive, got %d' % len(talking))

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

    # No narration may reach a supervised acting turn by any route.
    blob = json.dumps(acting)
    for needle in ('## Phase', 'Phase 1', 'Phase 3', 'Phase 5'):
        if needle in blob:
            fails.append('narration %r leaked into an acting turn' % needle)

    problems = C.check_messages(msgs)
    if problems:
        fails.append('structural check failed: %r' % (problems,))

    print()
    if fails:
        for f in fails:
            print('FAIL:', f)
        raise SystemExit(1)
    print('PASS: acting turns carry the call and no narration; arguments intact; '
          'a no-call reasoning turn survives; structure clean.')


if __name__ == '__main__':
    main()
