"""Wire the ACTION_ONLY in-harness probe, once the training kernel has produced an adapter.

Everything here is mechanical and easy to get wrong by hand at the moment a long run lands,
which is exactly when a mistake is most expensive. In particular ADAPTER_SHA256 must be the
real content hash: FINDINGS 39 records a substring match over mount paths picking the WRONG
adapter, and both adapters we hold are rank 16, so the path cannot tell them apart.

  python -I kaggle/prep_eval_ao.py <dir-with-the-downloaded-adapter>

The directory argument is the fresh, empty directory the kernel output was downloaded into.
It is treated as untrusted data: this script lives in kaggle/, reads the given path only as
an argument, and never imports from it.
"""
import hashlib, io, os, re, sys, glob


def main(argv):
    if len(argv) != 1:
        print(__doc__)
        return 2
    root = argv[0]
    hits = sorted(glob.glob(os.path.join(root, '**', 'adapter_model.safetensors'),
                            recursive=True))
    if not hits:
        print('no adapter_model.safetensors under', root)
        print('contents:', sorted(os.listdir(root))[:20] if os.path.isdir(root) else 'not a dir')
        return 1
    if len(hits) > 1:
        print('more than one adapter found; refusing to guess:')
        for h in hits:
            print('   ', h)
        return 1
    blob = io.open(hits[0], 'rb').read()
    sha = hashlib.sha256(blob).hexdigest()[:16]
    cfg = os.path.join(os.path.dirname(hits[0]), 'adapter_config.json')
    print('adapter :', hits[0])
    print('bytes   :', len(blob), '(%.1f MB)' % (len(blob) / 1e6))
    print('sha256  :', sha, '(first 16 hex - this is what pins identity)')
    print('config  :', 'present' if os.path.exists(cfg) else 'MISSING')

    p = 'kaggle/build_nb.py'
    s = io.open(p, encoding='utf-8').read()
    edits = [(r"^USE_ADAPTER = False", "USE_ADAPTER = True"),
             (r"^ADAPTER_KERNEL = '[^']*'", "ADAPTER_KERNEL = 'gemma4-train-ao'"),
             (r"^ADAPTER_SHA256 = '[0-9a-f]*'", "ADAPTER_SHA256 = '%s'" % sha)]
    for pat, rep in edits:
        s, n = re.subn(pat, rep, s, count=1, flags=re.M)
        if n != 1:
            print('FAILED to apply:', pat, '- matched', n, 'times')
            return 1
    io.open(p, 'w', encoding='utf-8', newline='').write(s)
    print()
    print('patched kaggle/build_nb.py: USE_ADAPTER=True, kernel gemma4-train-ao, sha', sha)
    print('next: python kaggle/build_nb.py  &&  kaggle kernels push -p kaggle/push_eval_ao')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
