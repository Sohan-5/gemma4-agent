"""Test the chunked supervised loss on CPU, against the function text the notebook ships.

Why this is not a GPU job. The question a boundary test answers - does WHERE the chunk
boundaries fall change the loss or the gradient - is about slicing and summation. It has
nothing to do with Gemma, the device map or quantization. Trying to answer it on the GPU cost
four failed kernels: v5 and v6 compared against a reference that was really measuring LoRA
dropout, v8 handed a long window to the one-shot path whose memory cliff the change exists to
remove, and v9 OOMed asking for 196 MiB with GPU 1 at 21.97 of 22.03 GiB already in use.

What the GPU did establish, and what it should keep: the anchor. On the real model, one
chunk against one-shot came out at 1.46e-02 relative L2 against a measured noise floor of
1.54e-02 - equivalent. That needs the real model and stays in the notebook. Everything below
does not.

The function text is extracted from the builder rather than retyped, so this tests what the
kernel runs. `body` and `head` are stand-ins with the same shapes and the same autograd
behaviour; `tok`, the device map and the 8B weights are irrelevant to the property.

  python -I kaggle/test_chunk.py
"""
import io
import re
import sys

import torch
import torch.nn.functional as F
from torch.utils.checkpoint import checkpoint as ckpt

BUILDER = 'kaggle/build_train_nb.py'
VOCAB, HIDDEN = 512, 32          # small enough to be exact, large enough to be a real matmul

# Tolerances, from this suite's own first run rather than chosen. Summing per-chunk
# cross-entropies in different groupings reorders fp32 additions, so the loss moves a little
# with the chunk size: over 581 supervised positions and chunk sizes 1 to 1920 it spanned
# 6.25789022 to 6.25789499, which is 7.6e-07 relative. Gradients agreed to 5.1e-07. Both
# tolerances sit about an order of magnitude above that, and the discrimination case at the
# end of main() shows they still reject a wrong denominator - which shifts the loss by ~2e-03
# relative, three orders clear of the bar.
LOSS_TOL = 1e-5                  # relative
GRAD_TOL = 1e-5                  # relative L2


def load(path):
    """Pull _trunk, _chunk_ce and supervised_backward out of the builder and compile them."""
    src = io.open(path, encoding='utf-8').read()
    out = {}
    for name in ('_trunk', '_chunk_ce', 'supervised_backward', 'supervised_loss'):
        # Stop at the first line that starts in column 0: the body is indented and blank
        # lines inside it do not match the lookahead. A looser terminator swallowed the
        # equivalence-check code that follows and failed on `examples` not existing.
        m = re.search(r'\ndef %s\(.*?\n(?=[^\s])' % re.escape(name), src, re.S)
        assert m, 'could not find %s in %s' % (name, path)
        out[name] = m.group(0).replace('\\"\\"\\"', '"""')
    chunk = re.search(r'^LOGIT_CHUNK\s*=\s*(\d+)', src, re.M)
    assert chunk, 'LOGIT_CHUNK not found'
    return out, int(chunk.group(1))


class Body(torch.nn.Module):
    """Stands in for the transformer trunk: returns an object with .last_hidden_state."""

    def __init__(self):
        super().__init__()
        self.emb = torch.nn.Embedding(VOCAB, HIDDEN)
        self.lin = torch.nn.Linear(HIDDEN, HIDDEN)

    def forward(self, input_ids=None):
        h = self.lin(torch.tanh(self.emb(input_ids)))

        class Out:
            pass
        o = Out()
        o.last_hidden_state = h
        return o


def build(ns_src, chunk, seed=0):
    torch.manual_seed(seed)
    body, head = Body(), torch.nn.Linear(HIDDEN, VOCAB, bias=False)
    ns = {'torch': torch, 'F': F, 'ckpt': ckpt, 'body': body, 'head': head,
          'dev': 'cpu', 'LOGIT_CHUNK': chunk}
    for name in ('_trunk', '_chunk_ce', 'supervised_loss', 'supervised_backward'):
        exec(compile(ns_src[name], BUILDER, 'exec'), ns)
    return ns, body, head


def grads(mods):
    return [p.grad.detach().clone() for m in mods for p in m.parameters()]


def zero(mods):
    for m in mods:
        for p in m.parameters():
            p.grad = None


def reldiff(g1, g2):
    num = sum((a - b).pow(2).sum().item() for a, b in zip(g1, g2))
    den = sum(a.pow(2).sum().item() for a in g1)
    return (num ** 0.5) / max(den ** 0.5, 1e-12)


def sample(n_tok, n_sup, seed=1):
    g = torch.Generator().manual_seed(seed)
    ids = torch.randint(0, VOCAB, (n_tok,), generator=g).tolist()
    lab = [-100] * n_tok
    # Supervised positions in contiguous runs, the way real assistant spans sit.
    pos, k = 1, 0
    while k < n_sup and pos < n_tok:
        run = min(7, n_sup - k, n_tok - pos)
        for j in range(run):
            lab[pos + j] = ids[pos + j]
        k += run
        pos += run + 5
    assert sum(1 for v in lab if v != -100) == n_sup, 'window too short for %d' % n_sup
    return ids, lab


def main():
    ns_src, chunk = load(BUILDER)
    print('LOGIT_CHUNK in the builder:', chunk)
    fails = []

    # 1. ANCHOR, on CPU and exact: chunked == one-shot, several sizes, including sizes that
    #    cross boundaries and sizes that do not.
    for n_sup in (1, 7, chunk - 1, chunk, chunk + 1, 3 * chunk + 5):
        ids, lab = sample(max(600, 3 * n_sup + 40), n_sup)
        ns, body, head = build(ns_src, chunk)
        mods = [body, head]
        zero(mods)
        l1, k1 = ns['supervised_loss'](ids, lab)
        l1.backward()
        g1 = grads(mods)
        zero(mods)
        v2, k2 = ns['supervised_backward'](ids, lab, 1.0)
        g2 = grads(mods)
        rel = reldiff(g1, g2)
        tag = '%d supervised (%d chunks)' % (n_sup, -(-n_sup // chunk))
        if k1 != k2:
            fails.append('%s: counted %d vs %d positions' % (tag, k1, k2))
        if abs(l1.item() - v2) > LOSS_TOL * abs(l1.item()):
            fails.append('%s: loss %.8f vs %.8f' % (tag, l1.item(), v2))
        if rel > GRAD_TOL:
            fails.append('%s: gradient relative L2 %.2e' % (tag, rel))
        print('  anchor  %-28s loss %.6f/%.6f  grad %.1e' % (tag, l1.item(), v2, rel))

    # 2. BOUNDARIES: the same window at different chunk sizes must agree. This is what v9
    #    tried to measure on an L4 and could not afford.
    ids, lab = sample(1200, 3 * chunk + 5)
    ref = None
    for k in (1, 7, 64, chunk, 10 * chunk):
        ns, body, head = build(ns_src, chunk)
        mods = [body, head]
        zero(mods)
        v, n = ns['supervised_backward'](ids, lab, 1.0, chunk=k)
        g = grads(mods)
        if ref is None:
            ref = (v, g)
            print('  boundary  chunk %-6d loss %.6f  (reference)' % (k, v))
            continue
        rel = reldiff(ref[1], g)
        print('  boundary  chunk %-6d loss %.6f  grad %.1e' % (k, v, rel))
        if abs(v - ref[0]) > LOSS_TOL * abs(ref[0]):
            fails.append('chunk %d: loss %.8f vs %.8f' % (k, v, ref[0]))
        if rel > GRAD_TOL:
            fails.append('chunk %d: gradient relative L2 %.2e' % (k, rel))

    # 3. SCALE: the `scale` argument must multiply the gradient and leave the loss alone,
    #    because the loop passes 1/ACCUM and the check passes 1.0.
    ids, lab = sample(900, chunk + 20)
    ns, body, head = build(ns_src, chunk)
    mods = [body, head]
    zero(mods)
    v_a, _ = ns['supervised_backward'](ids, lab, 1.0)
    g_a = grads(mods)
    zero(mods)
    v_b, _ = ns['supervised_backward'](ids, lab, 0.25)
    g_b = grads(mods)
    if abs(v_a - v_b) > LOSS_TOL * abs(v_a):
        fails.append('scale changed the reported loss: %.8f vs %.8f' % (v_a, v_b))
    rel = reldiff([x * 0.25 for x in g_a], g_b)
    print('  scale     0.25 vs 1.0 x 0.25            grad %.1e' % rel)
    if rel > GRAD_TOL:
        fails.append('scale did not multiply the gradient: relative L2 %.2e' % rel)

    # 4. DISCRIMINATION: a deliberately wrong loop must fail, or none of the above means
    #    anything. Divide by the chunk count instead of the position count.
    bad = ns_src['supervised_backward'].replace('loss = total / n', 'loss = total / max(n - 1, 1)')
    ns2, body2, head2 = build(dict(ns_src, supervised_backward=bad), chunk)
    mods2 = [body2, head2]
    zero(mods2)
    l1, _ = ns2['supervised_loss'](ids, lab)
    l1.backward()
    gg1 = grads(mods2)
    zero(mods2)
    v2, _ = ns2['supervised_backward'](ids, lab, 1.0)
    gg2 = grads(mods2)
    caught = (abs(l1.item() - v2) > LOSS_TOL * abs(l1.item())
              or reldiff(gg1, gg2) > GRAD_TOL)
    print('            wrong-denominator loss shift: %.2e relative'
          % (abs(l1.item() - v2) / abs(l1.item())))
    print('  control   wrong denominator is caught:', caught)
    if not caught:
        fails.append('a wrong denominator passed every check, so the checks are vacuous')

    print()
    for f in fails:
        print('FAIL:', f)
    if fails:
        print('%d failure(s)' % len(fails))
        return 1
    print('chunked loss: equals one-shot, independent of chunk size, scales as asked,')
    print('and the suite rejects a deliberately wrong denominator')
    return 0


if __name__ == '__main__':
    sys.exit(main())
