import http from 'node:http';
import fs from 'node:fs/promises';
import { existsSync, createReadStream } from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import {
  normalizeSpec,
  specHash,
  inspectGlb,
  sha256Hex,
  clampMaxTriangles,
  clampGripToBounds,
  isGripInBounds,
  DEFAULT_MAX_TRIANGLES,
} from './shared/spec-hash.js';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

export const DEFAULT_PORT = 4195;
export const DEFAULT_HOST = '0.0.0.0';
const MAX_BODY_BYTES = 512 * 1024; // 512 KB JSON cap (prevents abuse while fitting large recipes)

function resolveDefaultBlenderBin() {
  if (process.env.BLENDER_BIN) return process.env.BLENDER_BIN;
  if (process.platform === 'win32') {
    const winDefault = 'C:\\opt\\blender-5.2.5-windows-x64\\blender.exe';
    if (existsSync(winDefault)) return winDefault;
  }
  return 'blender';
}

export class JobQueue {
  constructor(maxConcurrent = 2) {
    this.maxConcurrent = Math.max(1, maxConcurrent);
    this.active = 0;
    this.pending = [];
  }

  enqueue(fn) {
    return new Promise((resolve, reject) => {
      this.pending.push({ fn, resolve, reject });
      this._drain();
    });
  }

  _drain() {
    while (this.active < this.maxConcurrent && this.pending.length > 0) {
      const task = this.pending.shift();
      this.active++;
      Promise.resolve()
        .then(task.fn)
        .then(task.resolve, task.reject)
        .finally(() => {
          this.active--;
          this._drain();
        });
    }
  }

  stats() {
    return {
      active: this.active,
      queued: this.pending.length,
      maxConcurrent: this.maxConcurrent,
    };
  }
}

function sendJson(res, statusCode, payload) {
  const body = JSON.stringify(payload);
  res.writeHead(statusCode, {
    'Content-Type': 'application/json; charset=utf-8',
    'Content-Length': Buffer.byteLength(body),
    'Access-Control-Allow-Origin': '*',
    'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type, Authorization',
    'Cache-Control': 'no-store',
  });
  res.end(body);
}

function setCorsHeaders(res) {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type, Authorization');
}

async function readJsonBody(req) {
  const chunks = [];
  let total = 0;
  for await (const chunk of req) {
    total += chunk.length;
    if (total > MAX_BODY_BYTES) {
      const err = new Error(`Request body exceeds ${MAX_BODY_BYTES} bytes`);
      err.statusCode = 413;
      throw err;
    }
    chunks.push(chunk);
  }
  const raw = Buffer.concat(chunks).toString('utf8').trim();
  if (!raw) {
    const err = new Error('Empty request body');
    err.statusCode = 400;
    throw err;
  }
  try {
    return JSON.parse(raw);
  } catch (parseErr) {
    const err = new Error(`Invalid JSON body: ${parseErr.message}`);
    err.statusCode = 400;
    throw err;
  }
}

function runBlenderForge({ blenderBin, scriptPath, specPath, glbPath, previewPath, metaPath, maxTriangles, timeoutMs }) {
  return new Promise((resolve, reject) => {
    const args = [
      '--background',
      '--factory-startup',
      '--python-exit-code', '1',
      '--python', scriptPath,
      '--',
      specPath,
      glbPath,
      previewPath,
      metaPath,
      String(maxTriangles),
    ];

    const child = spawn(blenderBin, args, {
      stdio: ['ignore', 'pipe', 'pipe'],
      windowsHide: true,
    });

    let stdout = '';
    let stderr = '';
    const timer = setTimeout(() => {
      try { child.kill('SIGKILL'); } catch {}
      reject(new Error(`Blender forge timed out after ${timeoutMs}ms`));
    }, timeoutMs);

    child.stdout.on('data', (d) => {
      stdout += d.toString('utf8');
      if (stdout.length > 64000) stdout = stdout.slice(-64000);
    });
    child.stderr.on('data', (d) => {
      stderr += d.toString('utf8');
      if (stderr.length > 64000) stderr = stderr.slice(-64000);
    });

    child.on('error', (err) => {
      clearTimeout(timer);
      reject(new Error(`Failed to spawn Blender (${blenderBin}): ${err.message}`));
    });

    child.on('close', (code) => {
      clearTimeout(timer);
      if (code !== 0) {
        const tail = (stderr || stdout).slice(-2000);
        reject(new Error(`Blender exited with code ${code}: ${tail}`));
        return;
      }
      resolve({ stdout, stderr });
    });
  });
}

export function createForgeServer(options = {}) {
  const cacheDir = options.cacheDir || process.env.FORGE_CACHE_DIR || path.join(__dirname, 'cache');
  const publicDir = options.publicDir || path.join(__dirname, 'public');
  const blenderBin = options.blenderBin || resolveDefaultBlenderBin();
  const scriptPath = options.scriptPath || path.join(__dirname, 'blender', 'forge_mesh.py');
  const maxConcurrent = Number(options.maxConcurrent || process.env.FORGE_CONCURRENCY || 2);
  const timeoutMs = Number(options.timeoutMs || process.env.FORGE_TIMEOUT_MS || 120000);
  const customForger = options.customForger || null; // optional injection for unit tests

  const queue = new JobQueue(maxConcurrent);
  const inFlight = new Map(); // specHash -> Promise
  const startedAt = new Date().toISOString();
  let lastDevice = null;

  async function ensureCacheDir() {
    await fs.mkdir(cacheDir, { recursive: true });
  }

  async function readCachedEntry(hash) {
    const dir = path.join(cacheDir, hash);
    const metaPath = path.join(dir, 'meta.json');
    const glbPath = path.join(dir, 'model.glb');
    const previewPath = path.join(dir, 'preview.png');
    if (!existsSync(metaPath) || !existsSync(glbPath)) return null;
    try {
      const meta = JSON.parse(await fs.readFile(metaPath, 'utf8'));
      return {
        ...meta,
        cached: true,
        hasPreview: existsSync(previewPath),
        glbUrl: `/assets/${hash}.glb`,
        previewUrl: existsSync(previewPath) ? `/previews/${hash}.png` : null,
      };
    } catch {
      return null;
    }
  }

  async function forgeSpec(rawInput, { maxTriangles = DEFAULT_MAX_TRIANGLES, force = false } = {}) {
    const norm = normalizeSpec(rawInput);
    if (norm && norm.valid === false) {
      const err = new Error(norm.reason || 'Invalid spec');
      err.statusCode = 400;
      throw err;
    }

    const triBudget = clampMaxTriangles(maxTriangles);
    const hash = specHash(norm);

    await ensureCacheDir();

    if (!force) {
      const cached = await readCachedEntry(hash);
      if (cached && cached.triangles <= triBudget) {
        return cached;
      }
    }

    if (inFlight.has(hash)) {
      return inFlight.get(hash);
    }

    const jobPromise = queue.enqueue(async () => {
      const t0 = Date.now();
      const targetDir = path.join(cacheDir, hash);
      const tmpDir = await fs.mkdtemp(path.join(os.tmpdir(), `world-forge-${hash.slice(0, 8)}-`));
      const specPath = path.join(tmpDir, 'spec.json');
      const glbPath = path.join(tmpDir, 'model.glb');
      const previewPath = path.join(tmpDir, 'preview.png');
      const metaPath = path.join(tmpDir, 'meta.json');

      try {
        await fs.writeFile(specPath, JSON.stringify(norm, null, 2), 'utf8');

        if (customForger) {
          await customForger({ spec: norm, specPath, glbPath, previewPath, metaPath, maxTriangles: triBudget });
        } else {
          await runBlenderForge({
            blenderBin,
            scriptPath,
            specPath,
            glbPath,
            previewPath,
            metaPath,
            maxTriangles: triBudget,
            timeoutMs,
          });
        }

        const glbBuf = await fs.readFile(glbPath);
        const inspection = inspectGlb(glbBuf, { maxTriangles: triBudget });
        if (!inspection.valid) {
          throw new Error(`Post-export GLB gate failed: ${inspection.errors.join('; ')}`);
        }

        // Verify base center tolerance: min Y = 0, X & Z centered at 0 (< 2mm)
        const [cx, minY, cz] = inspection.boundsM.baseCenter;
        if (Math.abs(minY) > 0.002 || Math.abs(cx) > 0.002 || Math.abs(cz) > 0.002) {
          throw new Error(
            `Post-export baseCenter gate failed: baseCenter=[${cx}, ${minY}, ${cz}] (expected [0, 0, 0] ± 0.002m)`
          );
        }

        // Verify all 3 dimsM axes match requested dimsM within 2mm
        for (let axis = 0; axis < 3; axis++) {
          const got = inspection.boundsM.size[axis];
          const want = norm.dimsM[axis];
          if (Math.abs(got - want) > 0.002) {
            throw new Error(
              `Post-export dimsM gate failed on axis ${axis}: got=${got}m, expected=${want}m (±0.002m)`
            );
          }
        }

        let blenderMeta = {};
        if (existsSync(metaPath)) {
          try {
            blenderMeta = JSON.parse(await fs.readFile(metaPath, 'utf8'));
          } catch {}
        }
        if (blenderMeta.renderDevice) {
          lastDevice = blenderMeta.renderDevice;
        }

        const rawGrip = norm.gripM || blenderMeta.gripM || [0, Number((inspection.boundsM.size[1] * 0.5).toFixed(4)), 0];
        const gripM = clampGripToBounds(rawGrip, inspection.boundsM);
        if (!isGripInBounds(gripM, inspection.boundsM)) {
          throw new Error(`Post-export gripM gate failed: gripM=${JSON.stringify(gripM)} outside boundsM`);
        }

        const elapsedMs = Date.now() - t0;
        const glbSha256 = sha256Hex(glbBuf);
        const hasPreview = existsSync(previewPath);

        const finalMeta = {
          specHash: hash,
          glbSha256,
          version: 1,
          kind: norm.kind,
          label: norm.label,
          dimsM: norm.dimsM,
          massGrams: norm.massGrams,
          gripM,
          boundsM: inspection.boundsM,
          triangles: inspection.triangles,
          maxTriangles: triBudget,
          bytes: glbBuf.byteLength,
          meshCount: inspection.meshCount,
          materialCount: inspection.materialCount,
          generator: blenderMeta.generator || `blender:${norm.kind}`,
          archetype: blenderMeta.archetype || norm.kind,
          renderEngine: blenderMeta.renderEngine || null,
          renderDevice: blenderMeta.renderDevice || null,
          ms: elapsedMs,
          createdAt: new Date().toISOString(),
          spec: norm,
        };

        await fs.mkdir(targetDir, { recursive: true });
        await fs.copyFile(glbPath, path.join(targetDir, 'model.glb'));
        if (hasPreview) {
          await fs.copyFile(previewPath, path.join(targetDir, 'preview.png'));
        }
        await fs.writeFile(path.join(targetDir, 'meta.json'), JSON.stringify(finalMeta, null, 2), 'utf8');

        return {
          ...finalMeta,
          cached: false,
          hasPreview,
          glbUrl: `/assets/${hash}.glb`,
          previewUrl: hasPreview ? `/previews/${hash}.png` : null,
        };
      } finally {
        await fs.rm(tmpDir, { recursive: true, force: true }).catch(() => {});
      }
    }).finally(() => {
      inFlight.delete(hash);
    });

    inFlight.set(hash, jobPromise);
    return jobPromise;
  }

  async function listCatalog() {
    await ensureCacheDir();
    const entries = await fs.readdir(cacheDir, { withFileTypes: true }).catch(() => []);
    const items = [];
    for (const ent of entries) {
      if (!ent.isDirectory() || !/^[a-f0-9]{64}$/.test(ent.name)) continue;
      const entry = await readCachedEntry(ent.name);
      if (entry) items.push(entry);
    }
    items.sort((a, b) => (b.createdAt || '').localeCompare(a.createdAt || ''));
    return items;
  }

  const server = http.createServer(async (req, res) => {
    try {
      const reqUrl = new URL(req.url || '/', `http://${req.headers.host || 'localhost'}`);
      const pathname = reqUrl.pathname;

      if (req.method === 'OPTIONS') {
        setCorsHeaders(res);
        res.writeHead(204);
        res.end();
        return;
      }

      if (req.method === 'GET' && pathname === '/health') {
        const items = await listCatalog();
        sendJson(res, 200, {
          ok: true,
          service: 'world-forge',
          version: '1.0.0',
          host: os.hostname(),
          platform: process.platform,
          node: process.version,
          blenderBin,
          blenderExists: existsSync(blenderBin) || blenderBin === 'blender',
          renderDevice: lastDevice,
          queue: queue.stats(),
          cachedAssets: items.length,
          startedAt,
          uptimeSec: Math.round(process.uptime()),
        });
        return;
      }

      if (req.method === 'GET' && pathname === '/catalog') {
        const items = await listCatalog();
        sendJson(res, 200, { ok: true, count: items.length, items });
        return;
      }

      if (req.method === 'POST' && pathname === '/forge') {
        const body = await readJsonBody(req);
        const specInput = body && typeof body === 'object' && body.spec && typeof body.spec === 'object'
          ? body.spec
          : body;
        const maxTriangles = body?.maxTriangles ?? body?.spec?.maxTriangles ?? DEFAULT_MAX_TRIANGLES;
        const force = Boolean(body?.force);

        const result = await forgeSpec(specInput, { maxTriangles, force });
        sendJson(res, 200, { ok: true, ...result });
        return;
      }

      const glbMatch = pathname.match(/^\/assets\/([a-f0-9]{64})\.glb$/);
      if (req.method === 'GET' && glbMatch) {
        const hash = glbMatch[1];
        const glbPath = path.join(cacheDir, hash, 'model.glb');
        if (!existsSync(glbPath)) {
          sendJson(res, 404, { ok: false, error: 'GLB asset not found' });
          return;
        }
        const stat = await fs.stat(glbPath);
        setCorsHeaders(res);
        res.writeHead(200, {
          'Content-Type': 'model/gltf-binary',
          'Content-Length': stat.size,
          'Cache-Control': 'public, max-age=31536000, immutable',
          'ETag': `"${hash}"`,
        });
        createReadStream(glbPath).pipe(res);
        return;
      }

      const pngMatch = pathname.match(/^\/previews\/([a-f0-9]{64})\.png$/);
      if (req.method === 'GET' && pngMatch) {
        const hash = pngMatch[1];
        const pngPath = path.join(cacheDir, hash, 'preview.png');
        if (!existsSync(pngPath)) {
          sendJson(res, 404, { ok: false, error: 'Preview PNG not found' });
          return;
        }
        const stat = await fs.stat(pngPath);
        setCorsHeaders(res);
        res.writeHead(200, {
          'Content-Type': 'image/png',
          'Content-Length': stat.size,
          'Cache-Control': 'public, max-age=31536000, immutable',
          'ETag': `"${hash}-png"`,
        });
        createReadStream(pngPath).pipe(res);
        return;
      }

      if (req.method === 'GET' && (pathname === '/' || pathname === '/index.html')) {
        const indexPath = path.join(publicDir, 'index.html');
        const html = await fs.readFile(indexPath, 'utf8');
        setCorsHeaders(res);
        res.writeHead(200, {
          'Content-Type': 'text/html; charset=utf-8',
          'Content-Length': Buffer.byteLength(html),
        });
        res.end(html);
        return;
      }

      sendJson(res, 404, { ok: false, error: `Not found: ${req.method} ${pathname}` });
    } catch (err) {
      const code = err.statusCode || 500;
      sendJson(res, code, { ok: false, error: err.message || 'Internal server error' });
    }
  });

  return { server, forgeSpec, listCatalog, queue };
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === __filename;
if (isMain) {
  const host = process.env.HOST || DEFAULT_HOST;
  const port = Number(process.env.PORT || DEFAULT_PORT);
  const { server } = createForgeServer();
  server.listen(port, host, () => {
    console.log(`[world-forge] listening on http://${host}:${port} (blender=${resolveDefaultBlenderBin()})`);
  });
}
