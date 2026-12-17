#!/usr/bin/env python3
"""Writes the request bodies for the FormData load test into the given directory."""
import base64, hashlib, hmac, json, os, random, sys

out = sys.argv[1]
os.makedirs(out, exist_ok=True)
BOUNDARY = 'loadtestboundary7d3f2a'
rng = random.Random(20261217)


def part(name, data, filename=None, ctype=None):
    head = f'--{BOUNDARY}\r\nContent-Disposition: form-data; name="{name}"'
    if filename:
        head += f'; filename="{filename}"'
    head += '\r\n'
    if ctype:
        head += f'Content-Type: {ctype}\r\n'
    return head.encode() + b'\r\n' + data + b'\r\n'


def body(files, title=False):
    parts = [part(f'field{i}', f'value {i}'.encode()) for i in range(5)]
    if title:
        parts.append(part('title', b'Holiday photo'))
    parts += files
    return b''.join(parts) + f'--{BOUNDARY}--\r\n'.encode()


def rand(n):
    return rng.randbytes(n)


def csv(n):
    words = ['alpha', 'beta', 'gamma', 'delta', 'hello world', '2026-12-01', '3.14', '42']
    rows, size = [], 0
    while size < n:
        row = ','.join(rng.choice(words) for _ in range(8)) + '\n'
        rows.append(row)
        size += len(row)
    return ''.join(rows).encode()[:n]


def write(name, data):
    with open(os.path.join(out, name), 'wb') as f:
        f.write(data)


KiB, MiB = 1024, 1024 * 1024
for label, size in [('64k', 64 * KiB), ('256k', 256 * KiB), ('1m', MiB), ('4m', 4 * MiB), ('16m', 16 * MiB)]:
    write(f'bin-{label}.body', body([part('file', rand(size), 'data.bin', 'application/octet-stream')]))
write('text-1m.body', body([part('file', csv(MiB), 'data.csv', 'text/csv')]))
write('multi-5x1m.body', body([part('file' if i == 0 else f'file{i}', rand(MiB), f'img{i}.png', 'image/png') for i in range(5)]))
for label, size in [('256k', 256 * KiB), ('4m', 4 * MiB)]:
    write(f'upload-{label}.body', body([part('file', rand(size), 'photo.jpg', 'image/jpeg')], title=True))

b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b'=').decode()
h = b64(json.dumps({'alg': 'HS256', 'typ': 'JWT'}).encode())
p = b64(json.dumps({'sub': 'user-123', 'exp': 1828948180}).encode())
sig = b64(hmac.new(b'loadtest-jwt-secret', f'{h}.{p}'.encode(), hashlib.sha256).digest())
write('jwt.txt', f'{h}.{p}.{sig}'.encode())
write('boundary.txt', BOUNDARY.encode())
