#!/usr/bin/env node
/**
 * Forge 12 canonical showcase assets against a live World Forge server,
 * verify every returned .glb with inspectGlb(), and download previews into docs/previews/.
 */
import fs from 'node:fs/promises';
import http from 'node:http';
import https from 'node:https';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { inspectGlb, sha256Hex, isGripInBounds } from '../shared/spec-hash.js';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT = path.resolve(__dirname, '..');
const PREVIEW_DIR = path.join(ROOT, 'docs', 'previews');

const BASE_URL = (process.env.FORGE_URL || 'http://100.67.0.16:4195').replace(/\/+$/, '');
const FORCE = process.argv.includes('--force');

export const SHOWCASE_SPECS = [
  {
    slug: '01-cordage',
    spec: {
      version: 1,
      kind: 'cordage',
      label: 'Braided dry grass rope',
      materials: [
        { name: 'dry grass', role: 'body', massGrams: 380 },
        { name: 'sinew', role: 'binding', massGrams: 35 },
      ],
      dimsM: [0.34, 0.13, 0.28],
      massGrams: 415,
      properties: { tensile: 0.82 },
      shapeNotes: 'Coiled 3-strand twisted dry grass rope bundle cinched with sinew collar',
    },
  },
  {
    slug: '02-bow',
    spec: {
      version: 1,
      kind: 'bow',
      label: 'Recurve wooden hunting bow with grass cord',
      materials: [
        { name: 'yew hardwood', role: 'body', massGrams: 540 },
        { name: 'leather', role: 'grip', massGrams: 60 },
        { name: 'twisted grass', role: 'string', massGrams: 28 },
      ],
      dimsM: [0.33, 1.38, 0.065],
      massGrams: 628,
      shapeNotes: 'Carved recurve hunting bow with reflexed siyah tips, leather grip wrap, and taut grass bowstring',
    },
  },
  {
    slug: '03-pot',
    spec: {
      version: 1,
      kind: 'pot',
      label: 'Fired clay amphora pot',
      materials: [
        { name: 'terracotta clay', role: 'body', massGrams: 2100 },
        { name: 'terracotta clay', role: 'handle', massGrams: 320 },
      ],
      dimsM: [0.31, 0.46, 0.27],
      massGrams: 2420,
      properties: { containerMl: 4800 },
      shapeNotes: 'Thick-walled hollow terracotta amphora with rolled rim, shoulder bead, and twin curved loop handles',
    },
  },
  {
    slug: '04-basket',
    spec: {
      version: 1,
      kind: 'basket',
      label: 'Woven reed harvest basket',
      materials: [
        { name: 'reed', role: 'body', massGrams: 620 },
        { name: 'willow wood', role: 'handle', massGrams: 240 },
      ],
      dimsM: [0.42, 0.42, 0.41],
      massGrams: 860,
      properties: { containerMl: 9500 },
      shapeNotes: 'Flared woven reed harvest basket with radial warp ribs, braided weft rings, and arched carrying handle',
    },
  },
  {
    slug: '05-trap',
    spec: {
      version: 1,
      kind: 'trap',
      label: 'Figure-4 wooden deadfall snare trap',
      materials: [
        { name: 'slate stone', role: 'weight', massGrams: 4800 },
        { name: 'ash wood', role: 'frame', massGrams: 320 },
        { name: 'hemp cord', role: 'snare', massGrams: 45 },
      ],
      dimsM: [0.54, 0.38, 0.46],
      massGrams: 5165,
      shapeNotes: 'Figure-4 notched wooden deadfall trigger propping flat beveled stone slab with pegged cordage snare loop',
    },
  },
  {
    slug: '06-raft',
    spec: {
      version: 1,
      kind: 'raft',
      label: 'Lashed 6-log timber river raft',
      materials: [
        { name: 'pine bark timber', role: 'body', massGrams: 72000 },
        { name: 'oak wood', role: 'frame', massGrams: 8500 },
        { name: 'hemp rope', role: 'binding', massGrams: 2400 },
      ],
      dimsM: [2.34, 0.34, 1.35],
      massGrams: 82900,
      properties: { buoyancy: 0.94 },
      shapeNotes: '6 parallel bark logs with chamfered prow ends, 2 transverse hardwood cross-beams, braided lashings, and steering paddle',
    },
  },
  {
    slug: '07-clothing',
    spec: {
      version: 1,
      kind: 'clothing',
      label: 'Stitched woven-cloth hooded cloak',
      materials: [
        { name: 'woven wool cloth', role: 'body', massGrams: 1150 },
        { name: 'leather', role: 'trim', massGrams: 190 },
        { name: 'hemp cord', role: 'cord', massGrams: 35 },
      ],
      dimsM: [0.73, 1.36, 0.56],
      massGrams: 1375,
      shapeNotes: 'Draped standing hooded cloak with pleated hem, open front lapels, leather shoulder yoke, and knotted tie-cord',
    },
  },
  {
    slug: '08-wheel',
    spec: {
      version: 1,
      kind: 'wheel',
      label: '8-spoke wooden cart wheel with iron rim',
      materials: [
        { name: 'oak hardwood', role: 'body', massGrams: 9200 },
        { name: 'forged iron', role: 'rim', massGrams: 4600 },
      ],
      dimsM: [0.84, 0.84, 0.15],
      massGrams: 13800,
      shapeNotes: '8-spoke wooden cart wheel with chamfered felloe, riveted forged iron outer tire, and iron-banded hollow hub',
    },
  },
  {
    slug: '09-tool',
    spec: {
      version: 1,
      kind: 'tool',
      label: 'Flint-hafted chopping axe',
      materials: [
        { name: 'hickory hardwood', role: 'handle', massGrams: 680 },
        { name: 'knapped flint', role: 'head', massGrams: 540 },
        { name: 'rawhide leather', role: 'binding', massGrams: 95 },
      ],
      dimsM: [0.27, 0.68, 0.065],
      massGrams: 1315,
      properties: { sharpness: 0.78 },
      shapeNotes: 'Curved hardwood haft with knapped double-beveled flint blade and cross-hatched rawhide X-lashing',
    },
  },
  {
    slug: '10-spindle',
    spec: {
      version: 1,
      kind: 'spindle',
      label: 'Carved wooden drop spindle with spun yarn',
      materials: [
        { name: 'hardwood', role: 'body', massGrams: 65 },
        { name: 'oak wood', role: 'whorl', massGrams: 55 },
        { name: 'unbleached linen', role: 'fiber', massGrams: 42 },
      ],
      dimsM: [0.11, 0.34, 0.11],
      massGrams: 162,
      shapeNotes: 'Tapered wooden drop spindle with carved domed whorl disc, wound fiber cop, and top yarn catch notch',
    },
  },
  {
    slug: '11-braided-mat',
    spec: {
      version: 1,
      kind: 'braided_mat',
      label: 'Flat braided reed and grass floor mat',
      materials: [
        { name: 'reed', role: 'body', massGrams: 1200 },
        { name: 'dry grass', role: 'weft', massGrams: 950 },
        { name: 'leather', role: 'border', massGrams: 260 },
      ],
      dimsM: [1.45, 0.034, 0.92],
      massGrams: 2410,
      shapeNotes: 'Flat over-under woven reed and grass mat with braided leather border and whip-stitched edge loops',
    },
  },
  {
    slug: '12-custom-flute',
    spec: {
      version: 1,
      kind: 'custom',
      label: '6-hole carved wooden flute',
      materials: [
        { name: 'hardwood', role: 'body', massGrams: 148 },
        { name: 'sinew', role: 'binding', massGrams: 14 },
      ],
      dimsM: [0.44, 0.04, 0.04],
      massGrams: 162,
      shapeNotes: 'Open-ended Tier 2 declarative JSON recipe: transverse wooden flute with hollow axial bore, embouchure lip plate, 6 circular finger holes, and sinew bindings',
      recipe: {
        parts: [
          {
            type: 'boolean_diff',
            material: 'hardwood',
            target: {
              type: 'cylinder',
              radius: 0.016,
              height: 0.44,
              segments: 32,
              pos: [0, 0.018, 0],
              rotDeg: [0, 0, 90],
              material: 'hardwood',
            },
            cutters: [
              // Hollow bore open at foot end (+X), plugged at head end (-X)
              { type: 'cylinder', radius: 0.0108, height: 0.42, segments: 24, pos: [0.022, 0.018, 0], rotDeg: [0, 0, 90] },
              // Embouchure blow hole near head joint (-X)
              { type: 'cylinder', radius: 0.0056, height: 0.045, segments: 18, pos: [-0.148, 0.032, 0] },
              // 6 circular finger holes (grouped 3 + 3 like a real transverse flute)
              { type: 'cylinder', radius: 0.0044, height: 0.045, segments: 16, pos: [-0.048, 0.032, 0] },
              { type: 'cylinder', radius: 0.0044, height: 0.045, segments: 16, pos: [-0.016, 0.032, 0] },
              { type: 'cylinder', radius: 0.0044, height: 0.045, segments: 16, pos: [0.016, 0.032, 0] },
              { type: 'cylinder', radius: 0.0044, height: 0.045, segments: 16, pos: [0.056, 0.032, 0] },
              { type: 'cylinder', radius: 0.0044, height: 0.045, segments: 16, pos: [0.088, 0.032, 0] },
              { type: 'cylinder', radius: 0.0044, height: 0.045, segments: 16, pos: [0.120, 0.032, 0] },
            ],
          },
          // Sculpted embouchure lip plate collar (with matching hole cut out)
          {
            type: 'boolean_diff',
            material: 'wood',
            target: {
              type: 'bevel_box',
              size: [0.034, 0.006, 0.024],
              bevel: 0.0022,
              pos: [-0.148, 0.034, 0],
              material: 'wood',
            },
            cutters: [
              { type: 'cylinder', radius: 0.0056, height: 0.03, segments: 18, pos: [-0.148, 0.034, 0] },
            ],
          },
          // Sinew reinforcing rings wrapped cleanly around the horizontal X barrel
          { type: 'torus', majorRadius: 0.0168, minorRadius: 0.0028, pos: [-0.205, 0.018, 0], rotDeg: [0, 0, 90], material: 'sinew' },
          { type: 'torus', majorRadius: 0.0168, minorRadius: 0.0026, pos: [-0.095, 0.018, 0], rotDeg: [0, 0, 90], material: 'sinew' },
          { type: 'torus', majorRadius: 0.0168, minorRadius: 0.0028, pos: [0.205, 0.018, 0], rotDeg: [0, 0, 90], material: 'sinew' },
        ],
      },
    },
  },
];

function httpRequestOnce(urlStr, { method = 'GET', headers = {}, body = null, timeoutMs = 45000 } = {}) {
  return new Promise((resolve, reject) => {
    const u = new URL(urlStr);
    const mod = u.protocol === 'https:' ? https : http;
    const payload = body ? Buffer.from(body, 'utf8') : null;
    const reqHeaders = { Connection: 'close', ...headers };
    if (payload) reqHeaders['Content-Length'] = String(payload.byteLength);
    const req = mod.request(
      {
        hostname: u.hostname,
        port: u.port || (u.protocol === 'https:' ? 443 : 80),
        path: u.pathname + u.search,
        method,
        headers: reqHeaders,
        timeout: timeoutMs,
      },
      (res) => {
        const chunks = [];
        res.on('data', (c) => chunks.push(c));
        res.on('end', () => {
          const buf = Buffer.concat(chunks);
          resolve({
            ok: res.statusCode >= 200 && res.statusCode < 300,
            status: res.statusCode,
            json: async () => JSON.parse(buf.toString('utf8')),
            arrayBuffer: async () => buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength),
          });
        });
      }
    );
    req.on('timeout', () => {
      req.destroy(new Error(`HTTP timeout after ${timeoutMs}ms: ${urlStr}`));
    });
    req.on('error', reject);
    if (payload) req.write(payload);
    req.end();
  });
}

async function fetchWithRetry(url, init = {}, retries = 3) {
  let lastErr;
  for (let attempt = 1; attempt <= retries; attempt++) {
    try {
      return await httpRequestOnce(url, init);
    } catch (err) {
      lastErr = err;
      if (attempt < retries) {
        await new Promise((r) => setTimeout(r, 600 * attempt));
      }
    }
  }
  throw lastErr;
}

async function main() {
  await fs.mkdir(PREVIEW_DIR, { recursive: true });
  const results = [];

  for (const item of SHOWCASE_SPECS) {
    process.stdout.write(`Forging ${item.slug} (${item.spec.label})... `);
    const res = await fetchWithRetry(`${BASE_URL}/forge`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ spec: item.spec, maxTriangles: 4000, force: FORCE }),
    });
    const data = await res.json();
    if (!res.ok || !data.ok) {
      throw new Error(`Forge failed for ${item.slug}: HTTP ${res.status} ${JSON.stringify(data)}`);
    }

    // Download GLB and run local inspectGlb verification
    const glbRes = await fetchWithRetry(`${BASE_URL}${data.glbUrl}`);
    if (!glbRes.ok) throw new Error(`Failed to fetch GLB for ${item.slug}: HTTP ${glbRes.status}`);
    const glbBuf = Buffer.from(await glbRes.arrayBuffer());
    const check = inspectGlb(glbBuf, { maxTriangles: 4000 });
    if (!check.valid) {
      throw new Error(`inspectGlb failed for ${item.slug}: ${check.errors.join('; ')}`);
    }
    const localSha = sha256Hex(glbBuf);
    if (localSha !== data.glbSha256) {
      throw new Error(`glbSha256 mismatch for ${item.slug}: ${localSha} != ${data.glbSha256}`);
    }
    // Verify exact 3-axis dimsM match (<= 2mm), baseCenter (0,0,0) (<= 1mm), and gripM strictly in bounds
    for (let i = 0; i < 3; i++) {
      const diff = Math.abs(check.boundsM.size[i] - item.spec.dimsM[i]);
      if (diff > 0.002) {
        throw new Error(`dimsM mismatch on ${item.slug} axis ${i}: got=${check.boundsM.size[i]}, want=${item.spec.dimsM[i]}`);
      }
      const cOff = Math.abs(check.boundsM.baseCenter[i]);
      if (cOff > 0.001) {
        throw new Error(`baseCenter drift on ${item.slug} axis ${i}: ${check.boundsM.baseCenter[i]}`);
      }
    }
    if (!isGripInBounds(data.gripM, check.boundsM)) {
      throw new Error(`gripM out of bounds on ${item.slug}: gripM=${JSON.stringify(data.gripM)}, bounds=${JSON.stringify(check.boundsM)}`);
    }

    // Download 512x512 preview PNG
    const previewFile = path.join(PREVIEW_DIR, `${item.slug}.png`);
    if (data.previewUrl) {
      const pRes = await fetchWithRetry(`${BASE_URL}${data.previewUrl}`);
      if (!pRes.ok) throw new Error(`Failed to fetch preview for ${item.slug}: HTTP ${pRes.status}`);
      await fs.writeFile(previewFile, Buffer.from(await pRes.arrayBuffer()));
    }

    console.log(`OK (${data.triangles} tris, ${(data.bytes / 1024).toFixed(1)} KB, ${data.ms}ms, cached=${data.cached})`);
    results.push({
      slug: item.slug,
      kind: item.spec.kind,
      label: item.spec.label,
      specHash: data.specHash,
      glbSha256: data.glbSha256,
      dimsM: item.spec.dimsM,
      gripM: data.gripM,
      triangles: data.triangles,
      boundsM: check.boundsM,
      bytes: data.bytes,
      ms: data.ms,
      generator: data.generator,
      renderDevice: data.renderDevice,
      previewPath: `docs/previews/${item.slug}.png`,
    });
  }

  const reportPath = path.join(PREVIEW_DIR, 'showcase-manifest.json');
  await fs.writeFile(reportPath, JSON.stringify(results, null, 2), 'utf8');
  console.log(`\nWrote ${results.length} verified showcase assets -> ${reportPath}`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
