import http from 'node:http';
import fs from 'node:fs/promises';
import { existsSync } from 'node:fs';
import { randomBytes } from 'node:crypto';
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
const MAX_LATENCY_SAMPLES = 1000; // Bounded in-memory sliding window for /metrics percentiles

function computeLatencyStats(samples) {
  const n = samples.length;
  if (n === 0) {
    return { p50: 0, p95: 0, max: 0, samples: 0 };
  }
  const sorted = [...samples].sort((a, b) => a - b);
  const pct = (p) => {
    const idx = Math.min(n - 1, Math.max(0, Math.ceil((p / 100) * n) - 1));
    return Math.round(sorted[idx]);
  };
  return {
    p50: pct(50),
    p95: pct(95),
    max: Math.round(sorted[n - 1]),
    samples: n,
  };
}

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
    let settled = false;
    const timer = setTimeout(() => {
      if (settled) return;
      settled = true;
      try {
        if (process.platform === 'win32' && child.pid) {
          spawn('taskkill', ['/PID', String(child.pid), '/T', '/F'], { stdio: 'ignore', windowsHide: true });
        } else {
          child.kill('SIGKILL');
        }
      } catch {}
      const err = new Error(`Blender forge timed out after ${timeoutMs}ms`);
      err.isTimeout = true;
      reject(err);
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
      if (settled) return;
      settled = true;
      reject(new Error(`Failed to spawn Blender (${blenderBin}): ${err.message}`));
    });

    child.on('close', (code) => {
      clearTimeout(timer);
      if (settled) return;
      settled = true;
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
  const startedAtMs = Date.now();
  let lastDevice = null;

  const metrics = {
    totalRequests: 0,
    cacheHits: 0,
    cacheMisses: 0,
    forgedOk: 0,
    forgedErrors: 0,
    latencySamples: [],
  };

  function recordLatency(ms) {
    metrics.latencySamples.push(ms);
    if (metrics.latencySamples.length > MAX_LATENCY_SAMPLES) {
      metrics.latencySamples.shift();
    }
  }

  async function ensureCacheDir() {
    await fs.mkdir(cacheDir, { recursive: true });
  }

  async function cleanupStaleTemps() {
    await ensureCacheDir();
    const entries = await fs.readdir(cacheDir, { withFileTypes: true }).catch(() => []);
    const removed = [];
    for (const ent of entries) {
      if (ent.name.startsWith('.tmp-')) {
        const full = path.join(cacheDir, ent.name);
        await fs.rm(full, { recursive: true, force: true }).catch(() => {});
        removed.push(ent.name);
      }
    }
    return removed;
  }

  const ready = cleanupStaleTemps();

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

  async function publishStageDir(stageDir, targetDir, { force = false } = {}) {
    // Fast path: atomic directory rename when targetDir does not exist yet
    if (!force) {
      try {
        await fs.rename(stageDir, targetDir);
        return;
      } catch (err) {
        const code = err && err.code;
        if (code !== 'EEXIST' && code !== 'ENOTEMPTY' && code !== 'EPERM' && code !== 'EACCES') {
          throw err;
        }
        // Another writer may have committed the same immutable hash first; verify before discarding
        if (existsSync(path.join(targetDir, 'model.glb')) && existsSync(path.join(targetDir, 'meta.json'))) {
          await fs.rm(stageDir, { recursive: true, force: true }).catch(() => {});
          return;
        }
      }
    }

    // Replacement / recovery path: move old target aside, rename staged dir in, then delete old
    const trashDir = path.join(cacheDir, `.tmp-old-${Date.now()}-${randomBytes(4).toString('hex')}`);
    let movedOld = false;
    if (existsSync(targetDir)) {
      try {
        await fs.rename(targetDir, trashDir);
        movedOld = true;
      } catch {
        movedOld = false;
      }
    }

    try {
      await fs.rename(stageDir, targetDir);
    } catch {
      // Windows fallback if an active reader briefly locked targetDir: atomic per-file temp->rename inside targetDir
      await fs.mkdir(targetDir, { recursive: true });
      const files = await fs.readdir(stageDir);
      const suffix = randomBytes(4).toString('hex');
      for (const name of files) {
        const src = path.join(stageDir, name);
        const dst = path.join(targetDir, name);
        const tmpDst = path.join(targetDir, `.${name}.tmp-${suffix}`);
        await fs.copyFile(src, tmpDst);
        await fs.rename(tmpDst, dst);
      }
      await fs.rm(stageDir, { recursive: true, force: true }).catch(() => {});
    } finally {
      if (movedOld) {
        await fs.rm(trashDir, { recursive: true, force: true }).catch(() => {});
      }
    }
  }

  async function isCachedEntryCompliant(cached, norm, triBudget, hash) {
    if (!cached || typeof cached.triangles !== 'number' || cached.triangles > triBudget) {
      return false;
    }
    let boundsM = cached.boundsM;
    const hasBounds =
      boundsM &&
      Array.isArray(boundsM.size) && boundsM.size.length === 3 &&
      Array.isArray(boundsM.baseCenter) && boundsM.baseCenter.length === 3 &&
      Array.isArray(boundsM.min) && boundsM.min.length === 3 &&
      Array.isArray(boundsM.max) && boundsM.max.length === 3;

    if (!hasBounds) {
      const glbPath = path.join(cacheDir, hash, 'model.glb');
      try {
        const glbBuf = await fs.readFile(glbPath);
        const insp = inspectGlb(glbBuf, { maxTriangles: triBudget });
        if (!insp.valid || !insp.boundsM) return false;
        boundsM = insp.boundsM;
      } catch {
        return false;
      }
    }

    for (let i = 0; i < 3; i++) {
      if (Math.abs(boundsM.size[i] - norm.dimsM[i]) > 0.002) return false;
      if (Math.abs(boundsM.baseCenter[i]) > 0.002) return false;
    }
    if (!isGripInBounds(cached.gripM, boundsM)) return false;
    return true;
  }

  async function archiveLegacyCacheEntry(hash, cached) {
    const srcDir = path.join(cacheDir, hash);
    if (!existsSync(srcDir)) return null;
    let shortSha = typeof cached?.glbSha256 === 'string' && /^[a-f0-9]{12,64}$/.test(cached.glbSha256)
      ? cached.glbSha256.slice(0, 12)
      : null;
    if (!shortSha) {
      try {
        const buf = await fs.readFile(path.join(srcDir, 'model.glb'));
        shortSha = sha256Hex(buf).slice(0, 12);
      } catch {
        shortSha = String(Date.now());
      }
    }
    const legacyRoot = path.join(cacheDir, '.legacy');
    const dstDir = path.join(legacyRoot, `${hash}-${shortSha}`);
    await fs.mkdir(dstDir, { recursive: true });
    const files = await fs.readdir(srcDir).catch(() => []);
    for (const fname of files) {
      const srcFile = path.join(srcDir, fname);
      const dstFile = path.join(dstDir, fname);
      const st = await fs.stat(srcFile).catch(() => null);
      if (st && st.isFile() && !existsSync(dstFile)) {
        await fs.copyFile(srcFile, dstFile);
      }
    }
    return dstDir;
  }

  async function forgeSpec(rawInput, { maxTriangles = DEFAULT_MAX_TRIANGLES, force = false } = {}) {
    metrics.totalRequests++;
    await ready;

    const norm = normalizeSpec(rawInput);
    if (norm && norm.valid === false) {
      const err = new Error(norm.reason || 'Invalid spec');
      err.statusCode = 400;
      throw err;
    }

    const triBudget = clampMaxTriangles(maxTriangles);
    const hash = specHash(norm);

    await ensureCacheDir();

    let replaceExisting = force;
    if (!force) {
      const cached = await readCachedEntry(hash);
      if (cached) {
        const ok = await isCachedEntryCompliant(cached, norm, triBudget, hash);
        if (ok) {
          metrics.cacheHits++;
          return cached;
        }
        // Preserve stale/legacy cache bytes under cache/.legacy/ before re-forging compliant GLB
        await archiveLegacyCacheEntry(hash, cached);
        replaceExisting = true;
      }
    }

    if (inFlight.has(hash)) {
      metrics.cacheMisses++;
      return inFlight.get(hash);
    }

    metrics.cacheMisses++;

    const jobPromise = queue.enqueue(async () => {
      const t0 = Date.now();
      const targetDir = path.join(cacheDir, hash);
      const stageDir = await fs.mkdtemp(path.join(cacheDir, `.tmp-${hash.slice(0, 8)}-`));
      const specPath = path.join(stageDir, 'spec.json');
      const glbPath = path.join(stageDir, 'model.glb');
      const previewPath = path.join(stageDir, 'preview.png');
      const metaPath = path.join(stageDir, 'meta.json');

      try {
        await fs.writeFile(specPath, JSON.stringify(norm, null, 2), 'utf8');

        if (customForger) {
          await customForger({ spec: norm, specPath, glbPath, previewPath, metaPath, maxTriangles: triBudget });
        } else {
          const maxBlenderAttempts = Math.max(1, Number(options.blenderRetries ?? 1) + 1);
          let lastErr = null;
          for (let attempt = 1; attempt <= maxBlenderAttempts; attempt++) {
            try {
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
              lastErr = null;
              break;
            } catch (err) {
              lastErr = err;
              if (err && err.isTimeout) break;
              if (attempt < maxBlenderAttempts) {
                await new Promise((r) => setTimeout(r, 300 * attempt));
              }
            }
          }
          if (lastErr) throw lastErr;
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

        await fs.writeFile(metaPath, JSON.stringify(finalMeta, null, 2), 'utf8');
        await fs.rm(specPath, { force: true }).catch(() => {});

        await publishStageDir(stageDir, targetDir, { force: replaceExisting });

        metrics.forgedOk++;
        recordLatency(elapsedMs);

        return {
          ...finalMeta,
          cached: false,
          hasPreview,
          glbUrl: `/assets/${hash}.glb`,
          previewUrl: hasPreview ? `/previews/${hash}.png` : null,
        };
      } catch (err) {
        metrics.forgedErrors++;
        throw err;
      } finally {
        if (existsSync(stageDir)) {
          await fs.rm(stageDir, { recursive: true, force: true }).catch(() => {});
        }
      }
    }).finally(() => {
      inFlight.delete(hash);
    });

    inFlight.set(hash, jobPromise);
    return jobPromise;
  }

  async function listCatalog() {
    await ready;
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

  async function getCacheStats() {
    await ready;
    const entries = await fs.readdir(cacheDir, { withFileTypes: true }).catch(() => []);
    let cachedAssets = 0;
    let cacheBytes = 0;
    for (const ent of entries) {
      if (!ent.isDirectory() || !/^[a-f0-9]{64}$/.test(ent.name)) continue;
      const dir = path.join(cacheDir, ent.name);
      if (!existsSync(path.join(dir, 'model.glb')) || !existsSync(path.join(dir, 'meta.json'))) continue;
      cachedAssets++;
      const files = await fs.readdir(dir).catch(() => []);
      for (const fname of files) {
        const st = await fs.stat(path.join(dir, fname)).catch(() => null);
        if (st && st.isFile()) cacheBytes += st.size;
      }
    }
    return { cachedAssets, cacheBytes };
  }

  async function getMetrics() {
    const { cachedAssets, cacheBytes } = await getCacheStats();
    return {
      ok: true,
      uptimeSec: Math.round((Date.now() - startedAtMs) / 1000),
      totalRequests: metrics.totalRequests,
      cacheHits: metrics.cacheHits,
      cacheMisses: metrics.cacheMisses,
      forgedOk: metrics.forgedOk,
      forgedErrors: metrics.forgedErrors,
      inFlight: inFlight.size,
      queued: queue.pending.length,
      latencyMs: computeLatencyStats(metrics.latencySamples),
      cachedAssets,
      cacheBytes,
    };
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
        const { cachedAssets } = await getCacheStats();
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
          cachedAssets,
          startedAt,
          uptimeSec: Math.round(process.uptime()),
        });
        return;
      }

      if (req.method === 'GET' && pathname === '/metrics') {
        const m = await getMetrics();
        sendJson(res, 200, m);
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
        let buf;
        try {
          buf = await fs.readFile(glbPath);
        } catch (err) {
          if (err && err.code === 'ENOENT') {
            sendJson(res, 404, { ok: false, error: 'GLB asset not found' });
            return;
          }
          throw err;
        }
        setCorsHeaders(res);
        res.writeHead(200, {
          'Content-Type': 'model/gltf-binary',
          'Content-Length': buf.byteLength,
          'Cache-Control': 'public, max-age=31536000, immutable',
          'ETag': `"${hash}"`,
        });
        res.end(buf);
        return;
      }

      const pngMatch = pathname.match(/^\/previews\/([a-f0-9]{64})\.png$/);
      if (req.method === 'GET' && pngMatch) {
        const hash = pngMatch[1];
        const pngPath = path.join(cacheDir, hash, 'preview.png');
        let buf;
        try {
          buf = await fs.readFile(pngPath);
        } catch (err) {
          if (err && err.code === 'ENOENT') {
            sendJson(res, 404, { ok: false, error: 'Preview PNG not found' });
            return;
          }
          throw err;
        }
        setCorsHeaders(res);
        res.writeHead(200, {
          'Content-Type': 'image/png',
          'Content-Length': buf.byteLength,
          'Cache-Control': 'public, max-age=31536000, immutable',
          'ETag': `"${hash}-png"`,
        });
        res.end(buf);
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

  // Prevent premature keep-alive socket drops (fixes UND_ERR_SOCKET on pooled clients like Node undici/fetch)
  server.keepAliveTimeout = 65_000;
  server.headersTimeout = 66_000;
  server.requestTimeout = 180_000;
  server.on('connection', (socket) => {
    socket.setNoDelay(true);
    socket.setKeepAlive(true, 15_000);
  });

  return { server, forgeSpec, listCatalog, getMetrics, cleanupStaleTemps, ready, queue };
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
