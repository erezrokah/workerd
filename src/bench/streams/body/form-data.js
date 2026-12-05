// Copyright (c) 2026 Cloudflare, Inc.
// Licensed under the Apache 2.0 license found in the LICENSE file or at:
//     https://opensource.org/licenses/Apache-2.0

// formData() parsing multipart bodies: from a runtime-produced body, from a
// JavaScript stream delivering the body in chunks, and a FormData
// serialized into a body and parsed back.

import { chunkedValueStream, expectEqual } from 'helpers';

// Deterministic pseudo-random bytes (xorshift32), so that the file holds the
// CR, LF and '-' bytes the boundary search has to skip over, as real files do.
function randomBytes(size) {
  const bytes = new Uint8Array(size);
  let x = 0x9e3779b9;
  for (let i = 0; i < size; i++) {
    x ^= x << 13;
    x ^= x >>> 17;
    x ^= x << 5;
    bytes[i] = x & 0xff;
  }
  return bytes;
}

function formOf(fields, fileSize, random) {
  const form = new FormData();
  for (let i = 0; i < fields; i++) form.append(`field${i}`, `value ${i}`);
  if (fileSize > 0) {
    const data = random ? randomBytes(fileSize) : new Uint8Array(fileSize);
    form.append('file', new File([data], 'file.bin'));
  }
  return form;
}

async function parse(body, contentType, entries) {
  const form = await new Response(body, {
    headers: { 'content-type': contentType },
  }).formData();
  expectEqual([...form.keys()].length, entries, 'entries parsed');
}

export const formData = {
  async bench(b) {
    for (const [fields, fileSize, random] of [
      [16, 0, false],
      [256, 0, false],
      [16, 262144, false],
      [16, 4194304, true],
    ]) {
      const serialized = new Response(formOf(fields, fileSize, random));
      const contentType = serialized.headers.get('content-type');
      const bytes = new Uint8Array(await serialized.arrayBuffer());
      const entries = fields + (fileSize > 0 ? 1 : 0);
      const label =
        `${fields} fields` +
        (fileSize > 0
          ? ` and a ${fileSize / 1024} KiB${random ? ' random' : ''} file`
          : '');
      b.run(`parse ${label}`, () => parse(bytes, contentType, entries));
      b.run(`parse ${label}, from a value stream in 4 KiB chunks`, () =>
        parse(chunkedValueStream(bytes, 4096), contentType, entries)
      );
    }
    const form = formOf(16, 0);
    b.run('serialize 16 fields into a body and parse them', async () => {
      const parsed = await new Response(form).formData();
      expectEqual([...parsed.keys()].length, 16, 'entries parsed');
    });
  },
};
