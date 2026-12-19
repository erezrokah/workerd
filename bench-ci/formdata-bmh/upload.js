const rnd = (n) => {
  const a = new Uint8Array(n);
  let x = 2463534242;
  for (let i = 0; i < n; i++) {
    x ^= x << 13;
    x ^= x >>> 17;
    x ^= x << 5;
    a[i] = x;
  }
  return a;
};

async function upload(n) {
  const fd = new FormData();
  fd.append('title', 'hello');
  fd.append(
    'file',
    new File([rnd(n)], 'a.bin', { type: 'application/octet-stream' })
  );
  const r = new Response(fd);
  const ct = r.headers.get('content-type');
  return [new Uint8Array(await r.arrayBuffer()), ct];
}

export default {
  async bench(b) {
    for (const [n, sz] of [
      ['256KiB', 262144],
      ['4MiB', 4194304],
    ]) {
      const [body, ct] = await upload(sz);
      const req = () => new Response(body, { headers: { 'content-type': ct } });
      await b.run(`upload ${n}: arrayBuffer() only`, async () =>
        b.blackBox(await req().arrayBuffer())
      );
      await b.run(`upload ${n}: text() only`, async () =>
        b.blackBox(await req().text())
      );
      await b.run(`upload ${n}: formData()`, async () =>
        b.blackBox((await req().formData()).get('file'))
      );
      await b.run(`upload ${n}: formData()+file.arrayBuffer()`, async () =>
        b.blackBox(await (await req().formData()).get('file').arrayBuffer())
      );
    }
  },
};
