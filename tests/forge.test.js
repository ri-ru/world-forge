import test from 'node:test';
import assert from 'node:assert/strict';
import os from 'node:os';
import path from 'node:path';
import fs from 'node:fs/promises';
import { existsSync } from 'node:fs';
import {
  normalizeSpec,
  specHash,
  inspectGlb,
  sha256Hex,
} from '../shared/spec-hash.js';
import { createForgeServer } from '../server.mjs';
import { TIER2_OPEN_SPECS } from '../tools/tier2-open-ended-test.mjs';

function buildSyntheticGlb({ dims = [0.5, 0.5, 0.5] } = {}) {
  const [W, H, D] = dims;
  const hx = W / 2;
  const hz = D / 2;
  const positions = [
    -hx, 0.0, -hz,
    hx, 0.0, -hz,
    hx, 0.0, hz,
    -hx, 0.0, hz,
    0.0, H, 0.0,
  ];
  const indices = [
    0, 1, 2,
    0, 2, 3,
    0, 1, 4,
    1, 2, 4,
    2, 3, 4,
    3, 0, 4,
  ];
  const posArr = new Float32Array(positions);
  const idxArr = new Uint16Array(indices);
  const posBytes = Buffer.from(posArr.buffer);
  const idxBytes = Buffer.from(idxArr.buffer);
  const padPos = (4 - (posBytes.length % 4)) % 4;
  const padIdx = (4 - (idxBytes.length % 4)) % 4;
  const binBuf = Buffer.concat([posBytes, Buffer.alloc(padPos), idxBytes, Buffer.alloc(padIdx)]);

  const gltf = {
    asset: { version: '2.0' },
    scene: 0,
    scenes: [{ nodes: [0] }],
    nodes: [{ mesh: 0 }],
    meshes: [{
      primitives: [{
        attributes: { POSITION: 0 },
        indices: 1,
        mode: 4,
      }],
    }],
    buffers: [{ byteLength: binBuf.length }],
    bufferViews: [
      { buffer: 0, byteOffset: 0, byteLength: posBytes.length },
      { buffer: 0, byteOffset: posBytes.length + padPos, byteLength: idxBytes.length },
    ],
    accessors: [
      { bufferView: 0, componentType: 5126, count: positions.length / 3, type: 'VEC3', min: [-hx, 0, -hz], max: [hx, H, hz] },
      { bufferView: 1, componentType: 5123, count: indices.length, type: 'SCALAR' },
    ],
    materials: [{ name: 'MockMat' }],
  };

  let jsonBuf = Buffer.from(JSON.stringify(gltf), 'utf8');
  const jsonPad = (4 - (jsonBuf.length % 4)) % 4;
  if (jsonPad) jsonBuf = Buffer.concat([jsonBuf, Buffer.alloc(jsonPad, 0x20)]);

  const totalLen = 12 + 8 + jsonBuf.length + 8 + binBuf.length;
  const header = Buffer.alloc(12);
  header.writeUInt32LE(0x46546c67, 0);
  header.writeUInt32LE(2, 4);
  header.writeUInt32LE(totalLen, 8);

  const jHead = Buffer.alloc(8);
  jHead.writeUInt32LE(jsonBuf.length, 0);
  jHead.writeUInt32LE(0x4e4f534a, 4);

  const bHead = Buffer.alloc(8);
  bHead.writeUInt32LE(binBuf.length, 0);
  bHead.writeUInt32LE(0x004e4942, 4);

  return Buffer.concat([header, jHead, jsonBuf, bHead, binBuf]);
}

const PNG_HEADER = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10, 0, 0, 0, 0]);

test('in-flight deduplication coalesces identical concurrent forge requests with zero leaked .tmp dirs', async () => {
  const tmpCache = await fs.mkdtemp(path.join(os.tmpdir(), 'wf-dedup-'));
  let forgeCalls = 0;

  const { server } = createForgeServer({
    cacheDir: tmpCache,
    maxConcurrent: 2,
    customForger: async ({ spec, glbPath, previewPath, metaPath }) => {
      forgeCalls++;
      await new Promise((r) => setTimeout(r, 80));
      await fs.writeFile(glbPath, buildSyntheticGlb({ dims: spec.dimsM }));
      await fs.writeFile(previewPath, PNG_HEADER);
      await fs.writeFile(metaPath, JSON.stringify({ generator: `mock:${spec.kind}`, renderDevice: 'MOCK-5090' }));
    },
  });

  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const { port } = server.address();
  const base = `http://127.0.0.1:${port}`;

  try {
    const spec = {
      version: 1,
      kind: 'ladder',
      label: 'Oak mortised ladder',
      dimsM: [0.48, 2.0, 0.08],
      massGrams: 7200,
      materials: [{ name: 'oak wood', role: 'body', massGrams: 7200 }],
    };

    // Fire 4 identical requests simultaneously
    const responses = await Promise.all(
      Array.from({ length: 4 }, () =>
        fetch(`${base}/forge`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ spec }),
        }).then((r) => r.json())
      )
    );

    assert.equal(forgeCalls, 1, 'identical concurrent requests must coalesce to 1 forge invocation');
    for (const r of responses) {
      assert.equal(r.ok, true);
      assert.equal(r.specHash, responses[0].specHash);
      assert.equal(r.glbSha256, responses[0].glbSha256);
    }

    // Verify 0 leftover .tmp-* directories in cacheDir
    const cacheEntries = await fs.readdir(tmpCache);
    const leaked = cacheEntries.filter((e) => e.startsWith('.tmp-'));
    assert.deepEqual(leaked, []);
    assert.ok(cacheEntries.includes(responses[0].specHash));
  } finally {
    server.close();
    await fs.rm(tmpCache, { recursive: true, force: true });
  }
});

test('startup cleans up stale .tmp-* directories while preserving valid cached assets', async () => {
  const tmpCache = await fs.mkdtemp(path.join(os.tmpdir(), 'wf-stale-'));
  const stale1 = path.join(tmpCache, '.tmp-deadbeef-abc123');
  const stale2 = path.join(tmpCache, '.tmp-old-999');
  const validHash = 'a'.repeat(64);
  const validDir = path.join(tmpCache, validHash);

  await fs.mkdir(stale1, { recursive: true });
  await fs.writeFile(path.join(stale1, 'partial.glb'), 'corrupt');
  await fs.mkdir(stale2, { recursive: true });
  await fs.mkdir(validDir, { recursive: true });
  const glbBuf = buildSyntheticGlb();
  await fs.writeFile(path.join(validDir, 'model.glb'), glbBuf);
  await fs.writeFile(path.join(validDir, 'meta.json'), JSON.stringify({
    specHash: validHash,
    glbSha256: sha256Hex(glbBuf),
    kind: 'pot',
    label: 'Preserved clay pot',
    triangles: 6,
    bytes: glbBuf.byteLength,
  }));

  const { server, ready } = createForgeServer({ cacheDir: tmpCache });
  await ready;

  try {
    assert.equal(existsSync(stale1), false, 'stale .tmp dir 1 should be deleted on startup');
    assert.equal(existsSync(stale2), false, 'stale .tmp dir 2 should be deleted on startup');
    assert.equal(existsSync(path.join(validDir, 'model.glb')), true, 'existing valid cached asset must stay intact');
  } finally {
    server.close();
    await fs.rm(tmpCache, { recursive: true, force: true });
  }
});

test('GET /metrics tracks hits, misses, forgedOk, forgedErrors, latency percentiles, cacheBytes, and keep-alive timeouts', async () => {
  const tmpCache = await fs.mkdtemp(path.join(os.tmpdir(), 'wf-metrics-'));
  let failNext = false;

  const { server } = createForgeServer({
    cacheDir: tmpCache,
    customForger: async ({ spec, glbPath, previewPath, metaPath }) => {
      if (failNext) {
        failNext = false;
        throw new Error('Simulated Blender crash');
      }
      await new Promise((r) => setTimeout(r, 15));
      await fs.writeFile(glbPath, buildSyntheticGlb({ dims: spec.dimsM }));
      await fs.writeFile(previewPath, PNG_HEADER);
      await fs.writeFile(metaPath, JSON.stringify({ generator: `mock:${spec.kind}`, renderDevice: 'MOCK-5090' }));
    },
  });

  // Verify transport keep-alive & timeout hardening (prevents UND_ERR_SOCKET resets)
  assert.equal(server.keepAliveTimeout, 65_000);
  assert.equal(server.headersTimeout, 66_000);
  assert.equal(server.requestTimeout, 180_000);

  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const { port } = server.address();
  const base = `http://127.0.0.1:${port}`;

  try {
    const s1 = { version: 1, kind: 'kiln', label: 'Clay beehive kiln', dimsM: [1.1, 1.3, 1.1], massGrams: 42000 };
    const s2 = { version: 1, kind: 'bellows', label: 'Leather hearth bellows', dimsM: [0.6, 0.25, 0.34], massGrams: 1800 };

    // 1. Fresh forge s1
    const r1 = await fetch(`${base}/forge`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ spec: s1 }),
    });
    assert.equal(r1.status, 200);
    const d1 = await r1.json();
    assert.equal(d1.cached, false);

    // 2. Cache hit s1
    const r2 = await fetch(`${base}/forge`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ spec: s1 }),
    });
    const d2 = await r2.json();
    assert.equal(d2.cached, true);

    // 3. Simulated forge error on s2
    failNext = true;
    const rErr = await fetch(`${base}/forge`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ spec: s2 }),
    });
    assert.equal(rErr.status, 500);

    // 4. Retry s2 succeeds cleanly
    const r3 = await fetch(`${base}/forge`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ spec: s2 }),
    });
    assert.equal(r3.status, 200);

    // 5. Burst of 20 rapid asset & preview fetches over keep-alive connection pool
    const fetches = await Promise.all(
      Array.from({ length: 20 }, async (_, idx) => {
        const url = idx % 2 === 0 ? `${base}${d1.glbUrl}` : `${base}${d1.previewUrl}`;
        const res = await fetch(url);
        assert.equal(res.status, 200);
        const buf = Buffer.from(await res.arrayBuffer());
        assert.equal(Number(res.headers.get('content-length')), buf.byteLength);
        if (idx % 2 === 0) {
          assert.equal(sha256Hex(buf), d1.glbSha256);
          assert.equal(inspectGlb(buf).valid, true);
        }
        return buf.byteLength;
      })
    );
    assert.equal(fetches.length, 20);

    // 6. Inspect GET /metrics
    const mRes = await fetch(`${base}/metrics`);
    assert.equal(mRes.status, 200);
    const m = await mRes.json();
    assert.equal(m.ok, true);
    assert.equal(typeof m.uptimeSec, 'number');
    assert.equal(m.totalRequests, 4);
    assert.equal(m.cacheHits, 1);
    assert.equal(m.cacheMisses, 3);
    assert.equal(m.forgedOk, 2);
    assert.equal(m.forgedErrors, 1);
    assert.equal(m.inFlight, 0);
    assert.equal(m.queued, 0);
    assert.equal(m.latencyMs.samples, 2);
    assert.ok(m.latencyMs.p50 >= 0 && m.latencyMs.p95 >= m.latencyMs.p50 && m.latencyMs.max >= m.latencyMs.p95);
    assert.equal(m.cachedAssets, 2);
    assert.ok(m.cacheBytes > 0);
  } finally {
    server.close();
    await fs.rm(tmpCache, { recursive: true, force: true });
  }
});

test('safety rejections block biological, pathogen, and synthesis specs across flat fields and nested recipes', async () => {
  const blockedSpecs = [
    { version: 1, kind: 'pot', label: 'Botulinum toxin vat', dimsM: [0.3, 0.4, 0.3] },
    { version: 1, kind: 'kiln', label: 'Brick oven', shapeNotes: 'Used for methamphetamine lab', dimsM: [1, 1, 1] },
    {
      version: 1,
      kind: 'custom',
      label: 'Glass chamber',
      dimsM: [0.4, 0.4, 0.4],
      recipe: {
        parts: [{ type: 'cylinder', id: 'ebola-holder', radius: 0.1, height: 0.3 }],
      },
    },
  ];
  for (const s of blockedSpecs) {
    const res = normalizeSpec(s);
    assert.equal(res.valid, false, `Expected safety rejection for: ${JSON.stringify(s)}`);
    assert.match(res.reason, /safety filter/i);
  }
});

test('sub-archetype and Tier-2 specs normalize deterministically across all expanded craft types', () => {
  const subArchetypes = [
    { kind: 'furniture', label: 'Wooden rung ladder', dimsM: [0.48, 2.1, 0.08], materials: [{ name: 'oak wood', role: 'body' }] },
    { kind: 'furniture', label: 'Pitch pine torch', dimsM: [0.11, 0.62, 0.11], materials: [{ name: 'wood', role: 'handle' }, { name: 'resin', role: 'head' }] },
    { kind: 'furniture', label: 'Pinched terracotta oil lamp', dimsM: [0.19, 0.09, 0.12], materials: [{ name: 'clay', role: 'body' }] },
    { kind: 'furniture', label: 'A-frame wooden drying rack', dimsM: [1.35, 1.25, 0.68], materials: [{ name: 'ash wood', role: 'frame' }] },
    { kind: 'mortar', label: 'Domed clay beehive kiln', dimsM: [1.15, 1.38, 1.22], materials: [{ name: 'clay', role: 'body' }, { name: 'stone', role: 'base' }] },
    { kind: 'mortar', label: 'Pleated leather bellows', dimsM: [0.64, 0.26, 0.34], materials: [{ name: 'hardwood', role: 'paddle' }, { name: 'leather', role: 'gusset' }, { name: 'bronze', role: 'nozzle' }] },
    { kind: 'mortar', label: 'Stone saddle quern and hand muller', dimsM: [0.56, 0.24, 0.36], materials: [{ name: 'granite stone', role: 'body' }] },
    { kind: 'mortar', label: 'Glazed fermentation crock with lid', dimsM: [0.34, 0.44, 0.34], materials: [{ name: 'glazed stoneware', role: 'body' }] },
    { kind: 'raft', label: 'Hollowed wooden dugout canoe', dimsM: [2.8, 0.48, 0.78], materials: [{ name: 'cedar hardwood', role: 'hull' }] },
    { kind: 'raft', label: 'Curved-runner wooden cargo sled', dimsM: [1.45, 0.42, 0.72], materials: [{ name: 'ash wood', role: 'runner' }, { name: 'hemp rope', role: 'rope' }] },
    { kind: 'clothing', label: 'Stitched leather shoulder satchel', dimsM: [0.28, 0.36, 0.12], materials: [{ name: 'leather', role: 'body' }] },
    { kind: 'clothing', label: 'Woven wide-brim straw hat', dimsM: [0.42, 0.19, 0.42], materials: [{ name: 'reed', role: 'body' }, { name: 'leather', role: 'band' }] },
    { kind: 'clothing', label: 'Stitched buckskin moccasins', dimsM: [0.26, 0.15, 0.28], materials: [{ name: 'leather', role: 'body' }] },
    { kind: 'tool', label: 'Knapped flint dagger knife', dimsM: [0.06, 0.28, 0.03], materials: [{ name: 'flint', role: 'blade' }, { name: 'hardwood', role: 'handle' }] },
    { kind: 'tool', label: 'Hardwood carpenter mallet', dimsM: [0.16, 0.38, 0.09], materials: [{ name: 'oak hardwood', role: 'head' }, { name: 'ash wood', role: 'handle' }] },
    { kind: 'tool', label: 'Carved eyed bone sewing needle', dimsM: [0.04, 0.16, 0.03], materials: [{ name: 'bone', role: 'body' }, { name: 'sinew', role: 'thread' }] },
    { kind: 'tool', label: 'Wooden frame bow saw', dimsM: [0.62, 0.34, 0.05], materials: [{ name: 'hardwood', role: 'frame' }, { name: 'iron', role: 'blade' }] },
    { kind: 'pot', label: 'Coopered wooden bucket with bail', dimsM: [0.32, 0.44, 0.32], materials: [{ name: 'oak wood', role: 'body' }, { name: 'iron', role: 'hoop' }] },
    { kind: 'bow', label: 'Woven leather shepherd sling', dimsM: [0.44, 0.08, 0.30], materials: [{ name: 'leather', role: 'pouch' }, { name: 'hemp cord', role: 'cord' }] },
    { kind: 'wheel', label: 'All-wood spoked cart wheel', dimsM: [0.84, 0.84, 0.15], materials: [{ name: 'oak hardwood', role: 'body' }, { name: 'ash wood', role: 'trim' }] },
  ];

  const seenHashes = new Set();
  for (const s of subArchetypes) {
    const norm = normalizeSpec({ version: 1, ...s });
    assert.notEqual(norm.valid, false, `Failed to normalize ${s.label}: ${norm.reason}`);
    const h1 = specHash({ version: 1, ...s });
    const h2 = specHash(norm);
    assert.equal(h1, h2);
    assert.match(h1, /^[a-f0-9]{64}$/);
    seenHashes.add(h1);
  }
  assert.equal(seenHashes.size, subArchetypes.length, 'Every sub-archetype spec must produce a unique specHash');
});

test('stale out-of-scale cache entry is archived to cache/.legacy/ and re-forged on POST /forge', async () => {
  const tmpCache = await fs.mkdtemp(path.join(os.tmpdir(), 'wf-legacy-'));
  const spec = {
    version: 1,
    kind: 'pot',
    label: 'Legacy scale-drifted pot',
    dimsM: [0.5, 0.5, 0.5],
    massGrams: 1800,
  };
  const hash = specHash(spec);
  const legacyGlb = buildSyntheticGlb({ dims: [0.64, 0.41, 0.50] }); // fails 2mm dimsM gate!
  const legacySha = sha256Hex(legacyGlb);
  const legacyInsp = inspectGlb(legacyGlb);
  const entryDir = path.join(tmpCache, hash);
  await fs.mkdir(entryDir, { recursive: true });
  await fs.writeFile(path.join(entryDir, 'model.glb'), legacyGlb);
  await fs.writeFile(path.join(entryDir, 'preview.png'), PNG_HEADER);
  await fs.writeFile(path.join(entryDir, 'meta.json'), JSON.stringify({
    specHash: hash,
    glbSha256: legacySha,
    kind: 'pot',
    label: spec.label,
    dimsM: spec.dimsM,
    gripM: [0, 0.2, 0],
    boundsM: legacyInsp.boundsM,
    triangles: legacyInsp.triangles,
    bytes: legacyGlb.byteLength,
  }));

  let forgeCalls = 0;
  const { server } = createForgeServer({
    cacheDir: tmpCache,
    customForger: async ({ spec: norm, glbPath, previewPath, metaPath }) => {
      forgeCalls++;
      await fs.writeFile(glbPath, buildSyntheticGlb({ dims: norm.dimsM }));
      await fs.writeFile(previewPath, PNG_HEADER);
      await fs.writeFile(metaPath, JSON.stringify({ generator: 'mock:reforged', renderDevice: 'MOCK-5090' }));
    },
  });

  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const { port } = server.address();
  const base = `http://127.0.0.1:${port}`;

  try {
    const res = await fetch(`${base}/forge`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ spec }),
    });
    assert.equal(res.status, 200);
    const data = await res.json();
    assert.equal(data.ok, true);
    assert.equal(data.cached, false, 'stale out-of-scale entry must trigger fresh forge');
    assert.equal(forgeCalls, 1);
    assert.notEqual(data.glbSha256, legacySha);
    assert.deepEqual(data.boundsM.size, [0.5, 0.5, 0.5]);

    // Verify original legacy GLB bytes were preserved intact under cache/.legacy/<hash>-<oldSha12>/
    const archivedDir = path.join(tmpCache, '.legacy', `${hash}-${legacySha.slice(0, 12)}`);
    assert.equal(existsSync(path.join(archivedDir, 'model.glb')), true);
    assert.equal(existsSync(path.join(archivedDir, 'meta.json')), true);
    const archivedBuf = await fs.readFile(path.join(archivedDir, 'model.glb'));
    assert.equal(sha256Hex(archivedBuf), legacySha, 'archived legacy GLB must be byte-identical to original');

    // Subsequent POST /forge now hits the freshly forged compliant cache entry
    const res2 = await fetch(`${base}/forge`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ spec }),
    });
    const data2 = await res2.json();
    assert.equal(data2.cached, true);
    assert.equal(forgeCalls, 1);
  } finally {
    server.close();
    await fs.rm(tmpCache, { recursive: true, force: true });
  }
});

test('all 12 open-ended Tier-2 invention recipes normalize deterministically with unique hashes and zero safety false-positives', () => {
  assert.equal(TIER2_OPEN_SPECS.length, 12);
  const seen = new Set();
  for (const item of TIER2_OPEN_SPECS) {
    const norm = normalizeSpec(item.spec);
    assert.notEqual(norm.valid, false, `Tier-2 spec ${item.slug} failed normalization: ${norm.reason}`);
    assert.ok(norm.recipe && Array.isArray(norm.recipe.parts) && norm.recipe.parts.length > 0);
    const h1 = specHash(item.spec);
    const h2 = specHash(norm);
    assert.equal(h1, h2);
    assert.match(h1, /^[a-f0-9]{64}$/);
    seen.add(h1);
  }
  assert.equal(seen.size, TIER2_OPEN_SPECS.length);
});

test('GET /health counts valid cached assets without parsing meta.json', async () => {
  const tmpCache = await fs.mkdtemp(path.join(os.tmpdir(), 'wf-health-'));
  const validHash = 'b'.repeat(64);
  const validDir = path.join(tmpCache, validHash);
  await fs.mkdir(validDir, { recursive: true });
  await fs.writeFile(path.join(validDir, 'model.glb'), buildSyntheticGlb());
  await fs.writeFile(path.join(validDir, 'meta.json'), '{"specHash":"' + validHash + '"}');
  const { server } = createForgeServer({ cacheDir: tmpCache });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const { port } = server.address();
  try {
    const res = await fetch(`http://127.0.0.1:${port}/health`);
    assert.equal(res.status, 200);
    const data = await res.json();
    assert.equal(data.ok, true);
    assert.equal(data.cachedAssets, 1);
  } finally {
    server.close();
    await fs.rm(tmpCache, { recursive: true, force: true });
  }
});
