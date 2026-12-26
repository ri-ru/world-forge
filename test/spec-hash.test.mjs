import test from 'node:test';
import assert from 'node:assert/strict';
import os from 'node:os';
import path from 'node:path';
import fs from 'node:fs/promises';
import {
  canonicalize,
  normalizeSpec,
  validateSpec,
  specHash,
  inspectGlb,
  clampGripToBounds,
  isGripInBounds,
} from '../shared/spec-hash.js';
import { createForgeServer } from '../server.mjs';

function buildSyntheticGlb({
  positions = [
    -0.25, 0.0, -0.25,
    0.25, 0.0, -0.25,
    0.0, 0.5, 0.25,
  ],
  indices = [0, 1, 2],
  animations = undefined,
  extensionsUsed = undefined,
  bufferUri = undefined,
  imageUri = undefined,
} = {}) {
  const posArr = new Float32Array(positions);
  const idxArr = new Uint16Array(indices);
  const posBytes = Buffer.from(posArr.buffer);
  const idxBytes = Buffer.from(idxArr.buffer);
  const padPos = (4 - (posBytes.length % 4)) % 4;
  const padIdx = (4 - (idxBytes.length % 4)) % 4;
  const binBuf = Buffer.concat([posBytes, Buffer.alloc(padPos), idxBytes, Buffer.alloc(padIdx)]);

  const min = [Infinity, Infinity, Infinity];
  const max = [-Infinity, -Infinity, -Infinity];
  for (let i = 0; i < positions.length; i += 3) {
    for (let k = 0; k < 3; k++) {
      min[k] = Math.min(min[k], positions[i + k]);
      max[k] = Math.max(max[k], positions[i + k]);
    }
  }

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
    buffers: [bufferUri ? { byteLength: binBuf.length, uri: bufferUri } : { byteLength: binBuf.length }],
    bufferViews: [
      { buffer: 0, byteOffset: 0, byteLength: posBytes.length },
      { buffer: 0, byteOffset: posBytes.length + padPos, byteLength: idxBytes.length },
    ],
    accessors: [
      { bufferView: 0, componentType: 5126, count: positions.length / 3, type: 'VEC3', min, max },
      { bufferView: 1, componentType: 5123, count: indices.length, type: 'SCALAR' },
    ],
    materials: [{ name: 'TestMat' }],
  };
  if (animations) gltf.animations = animations;
  if (extensionsUsed) gltf.extensionsUsed = extensionsUsed;
  if (imageUri) gltf.images = [{ uri: imageUri }];

  let jsonBuf = Buffer.from(JSON.stringify(gltf), 'utf8');
  const jsonPad = (4 - (jsonBuf.length % 4)) % 4;
  if (jsonPad) jsonBuf = Buffer.concat([jsonBuf, Buffer.alloc(jsonPad, 0x20)]);

  const totalLen = 12 + 8 + jsonBuf.length + 8 + binBuf.length;
  const header = Buffer.alloc(12);
  header.writeUInt32LE(0x46546c67, 0); // glTF
  header.writeUInt32LE(2, 4);
  header.writeUInt32LE(totalLen, 8);

  const jHead = Buffer.alloc(8);
  jHead.writeUInt32LE(jsonBuf.length, 0);
  jHead.writeUInt32LE(0x4e4f534a, 4); // JSON

  const bHead = Buffer.alloc(8);
  bHead.writeUInt32LE(binBuf.length, 0);
  bHead.writeUInt32LE(0x004e4942, 4); // BIN\0

  return Buffer.concat([header, jHead, jsonBuf, bHead, binBuf]);
}

test('canonicalize handles primitives, -0, rounding, key sorting, undefined omission', () => {
  assert.equal(canonicalize(-0), '0');
  assert.equal(canonicalize(1.23456789), '1.234568');
  assert.equal(canonicalize({ b: 2, a: 1, c: undefined }), '{"a":1,"b":2}');
  assert.equal(canonicalize([true, null, 'hi', { z: 0, a: -0 }]), '[true,null,"hi",{"a":0,"z":0}]');
});

test('normalizeSpec & specHash are deterministic across key and material ordering', () => {
  const s1 = {
    version: 1,
    kind: 'Pot',
    label: 'Fired clay amphora',
    dimsM: [0.28, 0.42, 0.28],
    massGrams: 1850.4,
    materials: [
      { name: 'clay', role: 'body', massGrams: 1700 },
      { name: 'sinew', role: 'binding', massGrams: 150 },
    ],
    properties: { b: 2, a: 1 },
  };
  const s2 = {
    properties: { a: 1, b: 2 },
    materials: [
      { name: 'SINEW', role: 'binding', massGrams: 150 },
      { name: 'Clay', role: 'BODY', massGrams: 1700 },
    ],
    massGrams: 1850,
    dimsM: [0.2800001, 0.42, 0.28],
    label: 'Fired clay amphora',
    kind: 'pot',
    version: 1,
  };
  assert.equal(specHash(s1), specHash(s2));
  assert.match(specHash(s1), /^[a-f0-9]{64}$/);

  const clamped = normalizeSpec({
    version: 1,
    kind: 'tool',
    dimsM: [0.001, 99, 0.25],
    massGrams: 9999999,
  });
  assert.deepEqual(clamped.dimsM, [0.02, 6, 0.25]);
  assert.equal(clamped.massGrams, 500000);
});

test('normalizeSpec rejects biological weapon / pathogen / medical synthesis specs cleanly', () => {
  const bad1 = normalizeSpec({
    version: 1,
    kind: 'vessel',
    label: 'Anthrax spore bioreactor',
    dimsM: [0.3, 0.5, 0.3],
    massGrams: 1000,
  });
  assert.equal(bad1.valid, false);
  assert.match(bad1.reason, /safety filter/i);

  const bad2 = validateSpec({
    version: 1,
    kind: 'custom',
    label: 'Fentanyl medical synthesis rig',
    dimsM: [0.4, 0.4, 0.4],
    massGrams: 2000,
  });
  assert.equal(bad2.valid, false);
  assert.throws(() => specHash({
    version: 1,
    kind: 'pot',
    label: 'Ricin extraction jar',
    dimsM: [0.2, 0.3, 0.2],
  }));
});

test('inspectGlb validates clean glTF 2.0 GLB and rejects animations, external URIs, Draco, budget overrun', () => {
  const goodGlb = buildSyntheticGlb();
  const res = inspectGlb(goodGlb, { maxTriangles: 4000 });
  assert.equal(res.valid, true);
  assert.equal(res.version, 2);
  assert.equal(res.triangles, 1);
  assert.equal(res.externalUriCount, 0);
  assert.equal(res.animationCount, 0);
  assert.deepEqual(res.boundsM.min, [-0.25, 0, -0.25]);
  assert.deepEqual(res.boundsM.max, [0.25, 0.5, 0.25]);
  assert.deepEqual(res.boundsM.baseCenter, [0, 0, 0]);
  assert.match(res.glbSha256, /^[a-f0-9]{64}$/);

  const withAnim = inspectGlb(buildSyntheticGlb({ animations: [{ name: 'spin', channels: [], samplers: [] }] }));
  assert.equal(withAnim.valid, false);
  assert.ok(withAnim.errors.some((e) => /animation/i.test(e)));

  const withUri = inspectGlb(buildSyntheticGlb({ imageUri: 'tex.png' }));
  assert.equal(withUri.valid, false);
  assert.ok(withUri.errors.some((e) => /URI/i.test(e)));

  const withDraco = inspectGlb(buildSyntheticGlb({ extensionsUsed: ['KHR_draco_mesh_compression'] }));
  assert.equal(withDraco.valid, false);
  assert.ok(withDraco.errors.some((e) => /Disallowed/i.test(e)));

  const overBudget = inspectGlb(goodGlb, { maxTriangles: 0 });
  assert.equal(overBudget.valid, false);

  const clampedGrip = clampGripToBounds([9.9, -2.0, 0.1], res.boundsM);
  assert.deepEqual(clampedGrip, [0.25, 0, 0.1]);
  assert.equal(isGripInBounds(clampedGrip, res.boundsM), true);
  assert.equal(isGripInBounds([0.9, 0.2, 0], res.boundsM), false);
});

test('HTTP server validates specs, caches forged GLBs, serves /health, /catalog, /assets, and enforces gates', async () => {
  const tmpCache = await fs.mkdtemp(path.join(os.tmpdir(), 'wf-test-'));
  let forgeCalls = 0;
  const { server } = createForgeServer({
    cacheDir: tmpCache,
    customForger: async ({ glbPath, previewPath, metaPath }) => {
      forgeCalls++;
      await fs.writeFile(glbPath, buildSyntheticGlb());
      await fs.writeFile(previewPath, Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]));
      await fs.writeFile(metaPath, JSON.stringify({ generator: 'mock', renderDevice: 'MOCK-5090' }));
    },
  });

  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const { port } = server.address();
  const base = `http://127.0.0.1:${port}`;

  try {
    const hRes = await fetch(`${base}/health`);
    assert.equal(hRes.status, 200);
    const hJson = await hRes.json();
    assert.equal(hJson.ok, true);

    // Reject bio-weapon spec with 400
    const badRes = await fetch(`${base}/forge`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ version: 1, kind: 'pot', label: 'Smallpox culture jar', dimsM: [0.2, 0.3, 0.2] }),
    });
    assert.equal(badRes.status, 400);

    // Forge valid spec
    const spec = {
      version: 1,
      kind: 'pot',
      label: 'Test clay pot',
      dimsM: [0.5, 0.5, 0.5],
      massGrams: 1200,
    };
    const f1 = await fetch(`${base}/forge`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ spec, maxTriangles: 4000 }),
    });
    assert.equal(f1.status, 200);
    const d1 = await f1.json();
    assert.equal(d1.ok, true);
    assert.equal(d1.cached, false);
    assert.equal(forgeCalls, 1);
    assert.match(d1.glbSha256, /^[a-f0-9]{64}$/);

    // Second request hits cache
    const f2 = await fetch(`${base}/forge`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(spec),
    });
    const d2 = await f2.json();
    assert.equal(d2.cached, true);
    assert.equal(d2.specHash, d1.specHash);
    assert.equal(forgeCalls, 1);

    // Fetch raw GLB & verify
    const glbRes = await fetch(`${base}${d1.glbUrl}`);
    assert.equal(glbRes.status, 200);
    const glbBuf = Buffer.from(await glbRes.arrayBuffer());
    assert.equal(inspectGlb(glbBuf).valid, true);

    // Catalog lists 1 item
    const catRes = await fetch(`${base}/catalog`);
    const cat = await catRes.json();
    assert.equal(cat.count, 1);
  } finally {
    server.close();
    await fs.rm(tmpCache, { recursive: true, force: true });
  }
});
