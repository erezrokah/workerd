#!/usr/bin/env python3
"""Summarizes run.sh results: median CPU per request, spread, and whether the variants separate."""
import csv, statistics as st, sys
from collections import defaultdict

path, base, new = sys.argv[1], sys.argv[2], sys.argv[3]
d, errors = defaultdict(list), 0
for r in csv.DictReader(open(path)):
    d[(r['endpoint'], r['body'], r['variant'])].append(float(r['cpu_us_per_req']))
    errors += int(r['failed'] or 0)

med = {k: st.median(v) for k, v in d.items()}
cases = sorted({(e, b) for e, b, _ in d}, key=lambda k: (k[0] != 'parse-only', k[0], k[1]))
print(f'Failed or non-2xx requests: {errors}\n')
if errors:
    sys.exit(1)
print(f"{'endpoint':10} {'body':12} {base:>9} {new:>9} {'change':>7}  {base + ' range':>19}  {new + ' range':>19}  separated")
for e, b in cases:
    x, y = d.get((e, b, base)), d.get((e, b, new))
    if not x or not y:
        continue
    sep = max(y) < min(x) or max(x) < min(y)
    print(f'{e:10} {b:12} {med[(e, b, base)]:8.0f}µ {med[(e, b, new)]:8.0f}µ {100 * (med[(e, b, new)] / med[(e, b, base)] - 1):+6.0f}%  '
          f'{min(x):8.0f}-{max(x):8.0f}µ  {min(y):8.0f}-{max(y):8.0f}µ  {sep}')
print('\nformData() cost on top of reading the body (parse-only minus body-only):')
for b in ('bin-64k', 'bin-256k', 'bin-1m', 'bin-4m', 'bin-16m'):
    try:
        o = med[('parse-only', b, base)] - med[('body-only', b, base)]
        n = med[('parse-only', b, new)] - med[('body-only', b, new)]
    except KeyError:
        continue
    print(f'  {b:9} {base} {o:7.0f}µs  {new} {n:7.0f}µs  -> {o / max(n, 0.1):4.1f}x less')
