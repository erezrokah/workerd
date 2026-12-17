#!/usr/bin/env python3
"""Turns macOS `sample` call graphs or Linux `perf script` output into SVG flame graphs.

Usage: flame.py <sample.txt|perf.txt> <out.svg> <title> [width_fraction] [subtitle]
Idle frames (waiting in kevent, condition variables, etc.) are dropped so the graph shows CPU only.
width_fraction scales the graph's total width, so two graphs can share one scale.
"""
import html, re, sys, zlib
from collections import defaultdict

IDLE = re.compile(r'^(kevent|__psynch_cvwait|__psynch_mutexwait|__semwait_signal|mach_msg2_trap|'
                  r'__workq_kernreturn|__ulock_wait2?|__select|poll|kevent64|kevent_id|semaphore_wait_trap|'
                  r'__recvmsg_nocancel|epoll_wait|__GI_epoll_wait|futex_wait|__futex_abstimed_wait_common|syscall)$')
LINE = re.compile(r'^(?P<prefix>[ +!:|]*)(?P<count>\d+) (?P<name>.*)$')


def clean(name):
    name = re.sub(r'\s+\(in [^)]*\).*$', '', name)
    name = re.sub(r'\s+\[0x[0-9a-f]+\].*$', '', name)
    name = re.sub(r'\s+\+ \d+.*$', '', name)
    # Drop C++ parameter lists and template arguments to keep labels readable.
    out, depth = [], 0
    for ch in name:
        if ch in '<(':
            if depth == 0:
                out.append('<…>' if ch == '<' else '()')
            depth += 1
        elif ch in '>)':
            depth = max(0, depth - 1)
        elif depth == 0:
            out.append(ch)
    s = ''.join(out).replace('()()', '()')
    return s[:160]


def parse_perf(text):
    stacks = defaultdict(int)
    for block in text.split('\n\n'):
        lines = [l for l in block.splitlines() if l.strip()]
        if len(lines) < 2:
            continue
        frames = []
        for l in lines[1:]:
            parts = l.strip().split(None, 1)
            sym = parts[1] if len(parts) > 1 else '?'
            sym = re.sub(r'\+0x[0-9a-f]+', '', sym)
            sym = re.sub(r'\s+\(.*\)$', '', sym)
            frames.append(clean(sym) if sym != '[unknown]' else '[unknown]')
        frames.reverse()
        if frames and not IDLE.match(frames[-1]):
            stacks[';'.join(['thread ' + lines[0].split()[0]] + frames)] += 1
    return stacks


def parse(path):
    text = open(path, errors='replace').read()
    if 'Call graph:' not in text:
        return parse_perf(text)
    graph = text.split('Call graph:', 1)[1].split('Total number in stack', 1)[0]
    stacks = defaultdict(int)
    path_stack = []  # (indent, name, count, childsum)

    def pop_to(indent):
        while path_stack and path_stack[-1][0] >= indent:
            ind, name, count, child = path_stack.pop()
            self_ = count - child
            if self_ > 0:
                frames = [p[1] for p in path_stack] + [name]
                if not IDLE.match(frames[-1]):
                    stacks[';'.join(frames)] += self_

    for raw in graph.splitlines():
        if not raw.strip():
            continue
        m = LINE.match(raw.rstrip())
        if not m:
            continue
        indent = len(m.group('prefix'))
        count = int(m.group('count'))
        name = m.group('name')
        if indent <= 4 and 'Thread_' in name:
            name = 'thread ' + (name.split(':', 1)[1].strip().split('  ')[0] if ':' in name else 'main')
        else:
            name = clean(name)
        pop_to(indent)
        if path_stack:
            path_stack[-1][3] += count
        path_stack.append([indent, name, count, 0])
    pop_to(-1)
    return stacks


def build_tree(stacks):
    root = {'n': 'all', 'v': 0, 'c': {}}
    for st, v in stacks.items():
        root['v'] += v
        node = root
        for f in st.split(';'):
            node = node['c'].setdefault(f, {'n': f, 'v': 0, 'c': {}})
            node['v'] += v
    return root


def color(name):
    h = zlib.crc32(name.encode())
    if 'FormData' in name or 'parseFormData' in name or 'DelimiterSearcher' in name or 'splitAtSubString' in name:
        return '#e0533a'
    if name.startswith('v8::') or 'Builtins_' in name or name.startswith('Builtin'):
        return f'hsl(210,{50 + h % 20}%,{62 + h % 12}%)'
    if name.startswith('_platform_mem') or name.startswith('__bzero') or 'memmove' in name or 'memcpy' in name:
        return '#f2b134'
    if name.startswith('__recv') or name.startswith('recv') or 'tcp_' in name or name.startswith('writev') or name.startswith('__send') or name.startswith('read'):
        return '#9b7fd1'
    return f'hsl({20 + h % 30},{60 + h % 25}%,{58 + (h >> 8) % 14}%)'


def render(root, out, title, frac=1.0, subtitle=''):
    W, ROW, PAD = 1400, 17, 10
    inner = (W - 2 * PAD) * frac
    rows = []

    def walk(node, x, depth):
        w = inner * node['v'] / root['v']
        rows.append((x, depth, w, node))
        cx = x
        for ch in sorted(node['c'].values(), key=lambda c: c['n']):
            walk(ch, cx, depth + 1)
            cx += inner * ch['v'] / root['v']

    walk(root, PAD, 0)
    maxd = max(d for _, d, _, _ in rows)
    H = (maxd + 1) * ROW + 70
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" font-family="Menlo,monospace" font-size="11">',
         f'<rect width="100%" height="100%" fill="#fbfaf7"/>',
         f'<text x="{PAD}" y="20" font-size="15" font-family="Helvetica,Arial" font-weight="bold">{html.escape(title)}</text>',
         f'<text x="{PAD}" y="38" font-size="12" font-family="Helvetica,Arial" fill="#555">{html.escape(subtitle)}</text>']
    for x, d, w, n in rows:
        if w < 0.4:
            continue
        y = H - 12 - (d + 1) * ROW
        pct = 100 * n['v'] / root['v']
        tip = html.escape(f"{n['n']} — {n['v']} samples, {pct:.1f}% of CPU")
        o.append(f'<g><title>{tip}</title><rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{ROW - 1}" fill="{color(n["n"])}" rx="1"/>')
        if w > 40:
            label = n['n'][: int(w / 6.6)]
            o.append(f'<text x="{x + 3:.1f}" y="{y + 12}">{html.escape(label)}</text>')
        o.append('</g>')
    o.append('</svg>')
    open(out, 'w').write('\n'.join(o))


if __name__ == '__main__':
    src, out, title = sys.argv[1:4]
    frac = float(sys.argv[4]) if len(sys.argv) > 4 else 1.0
    sub = sys.argv[5] if len(sys.argv) > 5 else ''
    stacks = parse(src)
    with open(out.replace('.svg', '.folded'), 'w') as f:
        for k, v in sorted(stacks.items()):
            f.write(f'{k} {v}\n')
    render(build_tree(stacks), out, title, frac, sub)
    print(out, sum(stacks.values()), 'busy samples')
