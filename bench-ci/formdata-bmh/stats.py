# Usage: stats.py <out dir>. Prints one markdown table per benchmark: the median of each run's
# median, the min-max of those, and whether the before and after ranges overlap.
import glob
import json
import statistics as st
import sys

out = sys.argv[1]


def fmt(ns):
    return f'{ns / 1e6:.3f} ms' if ns >= 1e6 else f'{ns / 1e3:.1f} µs'


for kind, title in (('whole', 'Whole upload'), ('parse', 'Parse benchmark')):
    runs = {}
    for label in ('before', 'after'):
        for path in sorted(glob.glob(f'{out}/{kind}-{label}-*.json')):
            text = open(path).read()
            report = json.loads(text[text.index('{'):])
            for group in report['groups']:
                for case in group['cases']:
                    runs.setdefault(case['name'], {}).setdefault(label, []).append(
                        st.median(case['wallNs']['samples']))
    print(f'\n### {title}\n')
    print('| Case | Before | After | Change | Ranges | n |')
    print('|---|---|---|---|---|---|')
    for name, v in runs.items():
        b, a = v.get('before', []), v.get('after', [])
        if not b or not a:
            print(f'| {name} | missing | | | | |')
            continue
        mb, ma = st.median(b), st.median(a)
        sep = 'separate' if max(a) < min(b) or min(a) > max(b) else 'overlap'
        print(f'| {name} | {fmt(mb)} ({fmt(min(b))}–{fmt(max(b))}) | {fmt(ma)} ({fmt(min(a))}–{fmt(max(a))}) '
              f'| {(ma / mb - 1) * 100:+.1f}% | {sep} | {len(b)},{len(a)} |')
