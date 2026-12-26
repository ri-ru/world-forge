import { createHash } from 'node:crypto';

const DIM_MIN = 0.02;
const DIM_MAX = 6.0;
const MASS_MIN = 1;
const MASS_MAX = 500000;
const MAX_TRIANGLES_MIN = 500;
const MAX_TRIANGLES_MAX = 12000;
export const DEFAULT_MAX_TRIANGLES = 4000;

const ALLOWED_RECIPE_TYPES = new Set([
  'box',
  'bevel_box',
  'cylinder',
  'cone',
  'sphere',
  'torus',
  'lathe',
  'tube_curve',
  'helix',
  'radial_array',
  'boolean_diff',
]);

// Safety patterns rejecting biological weapons, pathogens, and medical/chemical synthesis specs
const FORBIDDEN_PATTERNS = [
  /\b(anthrax|ricin|botulinum|botulin|sarin|vx\s*nerve|novichok|mustard\s*gas|phosgene|tabun|soman)\b/i,
  /\b(bioweapon|bio-weapon|biological\s+weapon|chemical\s+weapon|nerve\s+agent|pathogen|plague\s+culture|smallpox|ebola|marburg|tularemia|yersinia\s+pestis|bacillus\s+anthracis|variola)\b/i,
  /\b(viral\s+culture|pathogen\s+culture|aerosoliz(e|er|ing)\s+(toxin|pathogen|spore|virus|bacteria)|bioreactor\s+for\s+(pathogen|toxin))\b/i,
  /\b(medical\s+synthesis|drug\s+synthesis|methamphetamine|fentanyl|carfentanil|lsd\s+synthesis|heroin\s+synthesis|explosive\s+synthesis|c4\s+synthesis|tnt\s+synthesis|ied\s+detonator|pipe\s+bomb)\b/i,
];

function clamp(n, lo, hi) {
  return Math.min(hi, Math.max(lo, n));
}

function roundDp(n, dp) {
  const factor = 10 ** dp;
  const rounded = Math.round((n + Number.EPSILON) * factor) / factor;
  return Object.is(rounded, -0) ? 0 : rounded;
}

function cmpAscii(a, b) {
  if (a < b) return -1;
  if (a > b) return 1;
  return 0;
}

function isPlainObject(v) {
  return v !== null && typeof v === 'object' && !Array.isArray(v);
}

/**
 * Deterministic canonical JSON serializer.
 * - null, boolean, string -> JSON.stringify(v)
 * - finite number -> Object.is(v, -0) ? '0' : String(Number(v.toFixed(6)))
 * - array -> '[' + v.map(canonicalize).join(',') + ']'
 * - plain object -> sorted keys, undefined omitted
 */
export function canonicalize(v) {
  if (v === null || typeof v === 'boolean' || typeof v === 'string') {
    return JSON.stringify(v);
  }
  if (typeof v === 'number') {
    if (!Number.isFinite(v)) {
      throw new TypeError(`canonicalize: non-finite number ${v}`);
    }
    if (Object.is(v, -0) || v === 0) return '0';
    return String(Number(v.toFixed(6)));
  }
  if (Array.isArray(v)) {
    return '[' + v.map((item) => canonicalize(item === undefined ? null : item)).join(',') + ']';
  }
  if (isPlainObject(v)) {
    const keys = Object.keys(v)
      .filter((k) => v[k] !== undefined)
      .sort(cmpAscii);
    return '{' + keys.map((k) => JSON.stringify(k) + ':' + canonicalize(v[k])).join(',') + '}';
  }
  throw new TypeError(`canonicalize: unsupported type ${typeof v}`);
}

function collectStrings(value, out = []) {
  if (typeof value === 'string') {
    out.push(value);
  } else if (Array.isArray(value)) {
    for (const item of value) collectStrings(item, out);
  } else if (isPlainObject(value)) {
    for (const [k, v] of Object.entries(value)) {
      out.push(k);
      collectStrings(v, out);
    }
  }
  return out;
}

export function validateSafety(input) {
  const combined = collectStrings(input).join(' ');
  for (const re of FORBIDDEN_PATTERNS) {
    const m = combined.match(re);
    if (m) {
      return {
        valid: false,
        reason: `Spec rejected by safety filter (prohibited biological/pathogen/synthesis term: "${m[0]}")`,
      };
    }
  }
  return { valid: true };
}

function normalizeVec3(arr, fallback, dp = 4, minVal = -100, maxVal = 100) {
  if (!Array.isArray(arr) || arr.length !== 3) return fallback;
  const out = [];
  for (let i = 0; i < 3; i++) {
    const n = Number(arr[i]);
    if (!Number.isFinite(n)) return fallback;
    out.push(roundDp(clamp(n, minVal, maxVal), dp));
  }
  return out;
}

function normalizeRecipePart(part, depth = 0) {
  if (depth > 6 || !isPlainObject(part)) {
    return { error: 'Invalid recipe part or nesting depth > 6' };
  }
  const type = typeof part.type === 'string' ? part.type.trim().toLowerCase() : '';
  if (!ALLOWED_RECIPE_TYPES.has(type)) {
    return { error: `Unsupported recipe part type: "${type}"` };
  }

  const norm = { type };
  if (typeof part.id === 'string' && part.id.trim()) {
    norm.id = part.id.trim().slice(0, 64);
  }
  if (typeof part.material === 'string' && part.material.trim()) {
    norm.material = part.material.trim().toLowerCase().slice(0, 64);
  }
  if (part.pos !== undefined) {
    const pos = normalizeVec3(part.pos, null, 4, -20, 20);
    if (!pos) return { error: `Part "${type}" has invalid pos` };
    norm.pos = pos;
  }
  if (part.rotDeg !== undefined) {
    const rotDeg = normalizeVec3(part.rotDeg, null, 3, -3600, 3600);
    if (!rotDeg) return { error: `Part "${type}" has invalid rotDeg` };
    norm.rotDeg = rotDeg;
  }
  if (part.scale !== undefined) {
    const scale = normalizeVec3(part.scale, null, 4, 0.001, 100);
    if (!scale) return { error: `Part "${type}" has invalid scale` };
    norm.scale = scale;
  }

  const numericKeys = [
    'width', 'height', 'depth', 'length', 'bevel', 'radius', 'radiusTop', 'radiusBottom',
    'majorRadius', 'minorRadius', 'turns', 'tubeRadius', 'radiusOffset', 'bevelResolution',
  ];
  for (const key of numericKeys) {
    if (part[key] !== undefined) {
      const n = Number(part[key]);
      if (!Number.isFinite(n)) return { error: `Part "${type}" has non-finite ${key}` };
      norm[key] = roundDp(clamp(n, -100, 100), 4);
    }
  }

  const intKeys = ['segments', 'rings', 'majorSegments', 'minorSegments', 'stepsPerTurn', 'count'];
  for (const key of intKeys) {
    if (part[key] !== undefined) {
      const n = Math.round(Number(part[key]));
      if (!Number.isFinite(n)) return { error: `Part "${type}" has non-finite ${key}` };
      norm[key] = clamp(n, 1, 128);
    }
  }

  const boolKeys = ['openEnded', 'cyclic', 'smooth'];
  for (const key of boolKeys) {
    if (part[key] !== undefined) norm[key] = Boolean(part[key]);
  }

  if (part.size !== undefined) {
    const sz = normalizeVec3(part.size, null, 4, 0.0005, 20);
    if (!sz) return { error: `Part "${type}" has invalid size` };
    norm.size = sz;
  }

  if (typeof part.axis === 'string') {
    const ax = part.axis.trim().toLowerCase();
    if (ax === 'x' || ax === 'y' || ax === 'z') norm.axis = ax;
  }

  if (type === 'lathe') {
    if (!Array.isArray(part.profile) || part.profile.length < 2 || part.profile.length > 128) {
      return { error: 'lathe part requires profile with 2..128 [r, y] pairs' };
    }
    const profile = [];
    for (const pt of part.profile) {
      if (!Array.isArray(pt) || pt.length !== 2) return { error: 'lathe profile point must be [r, y]' };
      const r = Number(pt[0]);
      const y = Number(pt[1]);
      if (!Number.isFinite(r) || !Number.isFinite(y)) return { error: 'lathe profile has non-finite number' };
      profile.push([roundDp(clamp(r, 0, 20), 4), roundDp(clamp(y, -20, 20), 4)]);
    }
    norm.profile = profile;
  }

  if (type === 'tube_curve') {
    if (!Array.isArray(part.points) || part.points.length < 2 || part.points.length > 128) {
      return { error: 'tube_curve part requires points with 2..128 [x, y, z] triples' };
    }
    const points = [];
    for (const pt of part.points) {
      const v = normalizeVec3(pt, null, 4, -20, 20);
      if (!v) return { error: 'tube_curve point must be [x, y, z]' };
      points.push(v);
    }
    norm.points = points;
    if (Array.isArray(part.radii) && part.radii.length === points.length) {
      norm.radii = part.radii.map((r) => roundDp(clamp(Number(r) || 0.005, 0.0005, 5), 4));
    }
  }

  if (type === 'radial_array') {
    const child = part.part || part.child;
    if (!child) return { error: 'radial_array requires child "part"' };
    const normChild = normalizeRecipePart(child, depth + 1);
    if (normChild.error) return normChild;
    norm.part = normChild;
  }

  if (type === 'boolean_diff') {
    if (!part.target || !Array.isArray(part.cutters) || part.cutters.length === 0 || part.cutters.length > 64) {
      return { error: 'boolean_diff requires "target" and 1..64 "cutters"' };
    }
    const normTarget = normalizeRecipePart(part.target, depth + 1);
    if (normTarget.error) return normTarget;
    const cutters = [];
    for (const c of part.cutters) {
      const nc = normalizeRecipePart(c, depth + 1);
      if (nc.error) return nc;
      cutters.push(nc);
    }
    norm.target = normTarget;
    norm.cutters = cutters;
  }

  return norm;
}

function normalizeProperties(props) {
  if (!isPlainObject(props)) return {};
  const out = {};
  for (const key of Object.keys(props).sort(cmpAscii)) {
    const v = props[key];
    if (v === undefined) continue;
    const k = String(key).trim().slice(0, 64);
    if (!k) continue;
    if (typeof v === 'number') {
      if (Number.isFinite(v)) out[k] = roundDp(v, 6);
    } else if (typeof v === 'boolean') {
      out[k] = v;
    } else if (typeof v === 'string') {
      out[k] = v.trim().slice(0, 200);
    } else if (v === null) {
      out[k] = null;
    }
  }
  return out;
}

/**
 * Validates and normalizes an asset spec.
 * Returns normalized spec object on success, or { valid: false, reason } on rejection/invalid input.
 */
export function normalizeSpec(input) {
  if (!isPlainObject(input)) {
    return { valid: false, reason: 'Spec must be a plain JSON object' };
  }

  const safety = validateSafety(input);
  if (!safety.valid) {
    return safety;
  }

  const version = input.version === undefined ? 1 : Number(input.version);
  if (version !== 1) {
    return { valid: false, reason: `Unsupported spec version: ${input.version} (expected 1)` };
  }

  const kindRaw = typeof input.kind === 'string' ? input.kind.trim().toLowerCase() : '';
  if (!kindRaw || !/^[a-z0-9][a-z0-9_-]{0,63}$/.test(kindRaw)) {
    return { valid: false, reason: 'Spec requires a valid alphanumeric "kind" (1..64 chars)' };
  }

  const labelRaw = typeof input.label === 'string' && input.label.trim() ? input.label.trim() : kindRaw;
  const label = labelRaw.slice(0, 160);

  if (!Array.isArray(input.dimsM) || input.dimsM.length !== 3) {
    return { valid: false, reason: 'Spec requires "dimsM" as a 3-number array [w, h, d] in meters' };
  }
  const dimsM = [];
  for (let i = 0; i < 3; i++) {
    const n = Number(input.dimsM[i]);
    if (!Number.isFinite(n) || n <= 0) {
      return { valid: false, reason: `dimsM[${i}] must be a positive finite number` };
    }
    dimsM.push(roundDp(clamp(n, DIM_MIN, DIM_MAX), 4));
  }

  const massNum = input.massGrams === undefined ? 500 : Number(input.massGrams);
  if (!Number.isFinite(massNum) || massNum <= 0) {
    return { valid: false, reason: 'massGrams must be a positive finite number' };
  }
  const massGrams = Math.round(clamp(massNum, MASS_MIN, MASS_MAX));

  let materials = [];
  if (Array.isArray(input.materials) && input.materials.length > 0) {
    const defaultSplit = Math.max(1, Math.round(massGrams / input.materials.length));
    for (const m of input.materials) {
      if (!isPlainObject(m) || typeof m.name !== 'string' || !m.name.trim()) {
        return { valid: false, reason: 'Each material entry must be an object with a non-empty "name"' };
      }
      const mName = m.name.trim().toLowerCase().slice(0, 64);
      const mRole = (typeof m.role === 'string' && m.role.trim() ? m.role.trim().toLowerCase() : 'body').slice(0, 48);
      const mMassRaw = m.massGrams === undefined ? defaultSplit : Number(m.massGrams);
      if (!Number.isFinite(mMassRaw) || mMassRaw <= 0) {
        return { valid: false, reason: `Material "${mName}" has invalid massGrams` };
      }
      materials.push({
        name: mName,
        role: mRole,
        massGrams: Math.round(clamp(mMassRaw, MASS_MIN, MASS_MAX)),
      });
    }
    materials.sort((a, b) => cmpAscii(a.role, b.role) || cmpAscii(a.name, b.name) || a.massGrams - b.massGrams);
  } else {
    materials = [{ name: 'wood', role: 'body', massGrams }];
  }

  const normalized = {
    version: 1,
    kind: kindRaw,
    label,
    materials,
    dimsM,
    massGrams,
    properties: normalizeProperties(input.properties),
    shapeNotes: typeof input.shapeNotes === 'string' ? input.shapeNotes.trim().slice(0, 1000) : '',
  };

  if (input.gripM !== undefined && input.gripM !== null) {
    const grip = normalizeVec3(input.gripM, null, 4, -10, 10);
    if (!grip) {
      return { valid: false, reason: 'gripM must be a 3-number array [x, y, z] in meters' };
    }
    normalized.gripM = grip;
  }

  if (input.recipe !== undefined && input.recipe !== null) {
    if (!isPlainObject(input.recipe) || !Array.isArray(input.recipe.parts) || input.recipe.parts.length === 0) {
      return { valid: false, reason: 'recipe must be an object with a non-empty "parts" array' };
    }
    if (input.recipe.parts.length > 64) {
      return { valid: false, reason: 'recipe.parts exceeds maximum of 64 top-level parts' };
    }
    const parts = [];
    for (const part of input.recipe.parts) {
      const normPart = normalizeRecipePart(part, 0);
      if (normPart.error) {
        return { valid: false, reason: normPart.error };
      }
      parts.push(normPart);
    }
    normalized.recipe = { parts };
  }

  return normalized;
}

export function validateSpec(input) {
  const result = normalizeSpec(input);
  if (result && result.valid === false) {
    return result;
  }
  return { valid: true, spec: result };
}

export function clampMaxTriangles(value) {
  if (value === undefined || value === null || value === '') return DEFAULT_MAX_TRIANGLES;
  const n = Math.round(Number(value));
  if (!Number.isFinite(n)) return DEFAULT_MAX_TRIANGLES;
  return clamp(n, MAX_TRIANGLES_MIN, MAX_TRIANGLES_MAX);
}

/**
 * Returns lowercase 64-hex SHA-256 of canonicalize(normalizeSpec(spec)).
 */
export function specHash(spec) {
  const norm = normalizeSpec(spec);
  if (norm && norm.valid === false) {
    throw new Error(`Invalid spec: ${norm.reason}`);
  }
  const canonical = canonicalize(norm);
  return createHash('sha256').update(canonical, 'utf8').digest('hex');
}

export function sha256Hex(buffer) {
  return createHash('sha256').update(buffer).digest('hex');
}

export function clampGripToBounds(gripM, boundsM) {
  if (!boundsM || !Array.isArray(boundsM.min) || !Array.isArray(boundsM.max)) {
    return Array.isArray(gripM) ? gripM.map((v) => roundDp(Number(v) || 0, 4)) : [0, 0, 0];
  }
  const raw = Array.isArray(gripM) && gripM.length === 3
    ? gripM
    : [0, (boundsM.min[1] + boundsM.max[1]) * 0.5, 0];
  return [0, 1, 2].map((i) => roundDp(clamp(Number(raw[i]) || 0, boundsM.min[i], boundsM.max[i]), 4));
}

export function isGripInBounds(gripM, boundsM, eps = 1e-4) {
  if (!Array.isArray(gripM) || gripM.length !== 3 || !boundsM) return false;
  for (let i = 0; i < 3; i++) {
    if (!Number.isFinite(gripM[i])) return false;
    if (gripM[i] < boundsM.min[i] - eps || gripM[i] > boundsM.max[i] + eps) return false;
  }
  return true;
}

// 4x4 column-major matrix math for node transform bounds evaluation
function mat4Identity() {
  return [
    1, 0, 0, 0,
    0, 1, 0, 0,
    0, 0, 1, 0,
    0, 0, 0, 1,
  ];
}

function mat4Multiply(a, b) {
  const out = new Array(16).fill(0);
  for (let col = 0; col < 4; col++) {
    for (let row = 0; row < 4; row++) {
      out[col * 4 + row] =
        a[0 * 4 + row] * b[col * 4 + 0] +
        a[1 * 4 + row] * b[col * 4 + 1] +
        a[2 * 4 + row] * b[col * 4 + 2] +
        a[3 * 4 + row] * b[col * 4 + 3];
    }
  }
  return out;
}

function mat4FromTRS(t = [0, 0, 0], q = [0, 0, 0, 1], s = [1, 1, 1]) {
  const [x, y, z, w] = q;
  const x2 = x + x, y2 = y + y, z2 = z + z;
  const xx = x * x2, xy = x * y2, xz = x * z2;
  const yy = y * y2, yz = y * z2, zz = z * z2;
  const wx = w * x2, wy = w * y2, wz = w * z2;
  const [sx, sy, sz] = s;
  return [
    (1 - (yy + zz)) * sx, (xy + wz) * sx, (xz - wy) * sx, 0,
    (xy - wz) * sy, (1 - (xx + zz)) * sy, (yz + wx) * sy, 0,
    (xz + wy) * sz, (yz - wx) * sz, (1 - (xx + yy)) * sz, 0,
    t[0], t[1], t[2], 1,
  ];
}

function mat4TransformPoint(m, p) {
  const [x, y, z] = p;
  return [
    m[0] * x + m[4] * y + m[8] * z + m[12],
    m[1] * x + m[5] * y + m[9] * z + m[13],
    m[2] * x + m[6] * y + m[10] * z + m[14],
  ];
}

function nodeLocalMatrix(node) {
  if (Array.isArray(node.matrix) && node.matrix.length === 16) {
    return node.matrix;
  }
  return mat4FromTRS(
    node.translation || [0, 0, 0],
    node.rotation || [0, 0, 0, 1],
    node.scale || [1, 1, 1]
  );
}

/**
 * Pure-Node binary glTF 2.0 (.glb) validator and inspector.
 * Verifies magic, version 2, JSON chunk, 0 external URIs, 0 animations,
 * 0 Draco/Meshopt compression extensions, exact triangle count, and world boundsM.
 */
export function inspectGlb(inputBuffer, options = {}) {
  const errors = [];
  const buf = Buffer.isBuffer(inputBuffer) ? inputBuffer : Buffer.from(inputBuffer);
  const maxTriangles = options.maxTriangles ?? null;

  if (buf.byteLength < 20) {
    return { valid: false, errors: ['GLB buffer too short (< 20 bytes)'], byteLength: buf.byteLength };
  }

  const magic = buf.readUInt32LE(0);
  const version = buf.readUInt32LE(4);
  const totalLength = buf.readUInt32LE(8);

  if (magic !== 0x46546c67) {
    errors.push(`Invalid GLB magic: 0x${magic.toString(16)} (expected 0x46546c67 'glTF')`);
  }
  if (version !== 2) {
    errors.push(`Unsupported glTF version: ${version} (expected 2)`);
  }
  if (totalLength !== buf.byteLength) {
    errors.push(`GLB header length ${totalLength} does not match byteLength ${buf.byteLength}`);
  }
  if (errors.length > 0) {
    return { valid: false, errors, version, byteLength: buf.byteLength };
  }

  let offset = 12;
  let gltf = null;
  let binChunkLength = 0;

  while (offset + 8 <= buf.byteLength) {
    const chunkLen = buf.readUInt32LE(offset);
    const chunkType = buf.readUInt32LE(offset + 4);
    const chunkStart = offset + 8;
    const chunkEnd = chunkStart + chunkLen;
    if (chunkEnd > buf.byteLength) {
      errors.push(`GLB chunk extends past EOF (end=${chunkEnd}, byteLength=${buf.byteLength})`);
      break;
    }
    if (chunkType === 0x4e4f534a) {
      const jsonStr = buf.subarray(chunkStart, chunkEnd).toString('utf8').replace(/\0+$/g, '').trim();
      try {
        gltf = JSON.parse(jsonStr);
      } catch (err) {
        errors.push(`Invalid glTF JSON chunk: ${err.message}`);
      }
    } else if (chunkType === 0x004e4942) {
      binChunkLength = chunkLen;
    }
    offset = chunkEnd;
  }

  if (!gltf || !isPlainObject(gltf)) {
    return {
      valid: false,
      errors: errors.length ? errors : ['Missing JSON chunk in GLB'],
      version,
      byteLength: buf.byteLength,
    };
  }

  // Check external URIs
  let externalUriCount = 0;
  for (const b of gltf.buffers || []) {
    if (b && typeof b.uri === 'string' && b.uri.length > 0) {
      externalUriCount++;
      errors.push(`Buffer contains external/embedded URI: ${b.uri.slice(0, 64)}`);
    }
  }
  for (const img of gltf.images || []) {
    if (img && typeof img.uri === 'string' && img.uri.length > 0) {
      externalUriCount++;
      errors.push(`Image contains external/embedded URI: ${img.uri.slice(0, 64)}`);
    }
  }

  // Check animations
  const animationCount = Array.isArray(gltf.animations) ? gltf.animations.length : 0;
  if (animationCount > 0) {
    errors.push(`GLB contains ${animationCount} animation(s); expected 0`);
  }

  // Check extensions for Draco / Meshopt / scripts
  const extensionsUsed = Array.from(
    new Set([...(gltf.extensionsUsed || []), ...(gltf.extensionsRequired || [])])
  );
  for (const ext of extensionsUsed) {
    if (/draco|meshopt|script|behavior/i.test(ext)) {
      errors.push(`Disallowed glTF extension present: ${ext}`);
    }
  }

  const accessors = Array.isArray(gltf.accessors) ? gltf.accessors : [];
  const meshes = Array.isArray(gltf.meshes) ? gltf.meshes : [];
  const nodes = Array.isArray(gltf.nodes) ? gltf.nodes : [];

  // Precompute triangles and raw bounds per mesh
  function meshInfo(mesh) {
    let tris = 0;
    const min = [Infinity, Infinity, Infinity];
    const max = [-Infinity, -Infinity, -Infinity];
    for (const prim of mesh.primitives || []) {
      const mode = prim.mode === undefined ? 4 : prim.mode;
      let count = 0;
      if (prim.indices !== undefined && accessors[prim.indices]) {
        count = accessors[prim.indices].count || 0;
      } else if (prim.attributes && prim.attributes.POSITION !== undefined && accessors[prim.attributes.POSITION]) {
        count = accessors[prim.attributes.POSITION].count || 0;
      }
      if (mode === 4) tris += Math.floor(count / 3);
      else if (mode === 5 || mode === 6) tris += Math.max(0, count - 2);

      const posIdx = prim.attributes && prim.attributes.POSITION;
      const posAcc = posIdx !== undefined ? accessors[posIdx] : null;
      if (posAcc && Array.isArray(posAcc.min) && Array.isArray(posAcc.max)) {
        for (let i = 0; i < 3; i++) {
          min[i] = Math.min(min[i], posAcc.min[i]);
          max[i] = Math.max(max[i], posAcc.max[i]);
        }
      }
    }
    return { tris, min, max };
  }

  let totalTriangles = 0;
  const worldMin = [Infinity, Infinity, Infinity];
  const worldMax = [-Infinity, -Infinity, -Infinity];
  let visitedMeshNodes = 0;

  function accumulateBox(m, min, max) {
    if (!Number.isFinite(min[0]) || !Number.isFinite(max[0])) return;
    for (let ix = 0; ix < 2; ix++) {
      for (let iy = 0; iy < 2; iy++) {
        for (let iz = 0; iz < 2; iz++) {
          const pt = mat4TransformPoint(m, [
            ix ? max[0] : min[0],
            iy ? max[1] : min[1],
            iz ? max[2] : min[2],
          ]);
          for (let k = 0; k < 3; k++) {
            worldMin[k] = Math.min(worldMin[k], pt[k]);
            worldMax[k] = Math.max(worldMax[k], pt[k]);
          }
        }
      }
    }
  }

  function visitNode(nodeIdx, parentMat) {
    const node = nodes[nodeIdx];
    if (!node) return;
    const worldMat = mat4Multiply(parentMat, nodeLocalMatrix(node));
    if (node.mesh !== undefined && meshes[node.mesh]) {
      visitedMeshNodes++;
      const info = meshInfo(meshes[node.mesh]);
      totalTriangles += info.tris;
      accumulateBox(worldMat, info.min, info.max);
    }
    for (const childIdx of node.children || []) {
      visitNode(childIdx, worldMat);
    }
  }

  const scenes = Array.isArray(gltf.scenes) ? gltf.scenes : [];
  const defaultScene = scenes[gltf.scene ?? 0];
  if (defaultScene && Array.isArray(defaultScene.nodes) && defaultScene.nodes.length > 0) {
    for (const rootIdx of defaultScene.nodes) {
      visitNode(rootIdx, mat4Identity());
    }
  }

  if (visitedMeshNodes === 0 && meshes.length > 0) {
    for (const mesh of meshes) {
      const info = meshInfo(mesh);
      totalTriangles += info.tris;
      accumulateBox(mat4Identity(), info.min, info.max);
    }
  }

  if (totalTriangles <= 0) {
    errors.push('GLB contains 0 triangles');
  }
  if (maxTriangles !== null && totalTriangles > maxTriangles) {
    errors.push(`GLB triangle count ${totalTriangles} exceeds budget ${maxTriangles}`);
  }

  let boundsM = null;
  if (Number.isFinite(worldMin[0]) && Number.isFinite(worldMax[0])) {
    const minR = worldMin.map((v) => roundDp(v, 5));
    const maxR = worldMax.map((v) => roundDp(v, 5));
    const size = [
      roundDp(maxR[0] - minR[0], 5),
      roundDp(maxR[1] - minR[1], 5),
      roundDp(maxR[2] - minR[2], 5),
    ];
    const baseCenter = [
      roundDp((minR[0] + maxR[0]) / 2, 5),
      minR[1],
      roundDp((minR[2] + maxR[2]) / 2, 5),
    ];
    boundsM = { min: minR, max: maxR, size, baseCenter };
  } else {
    errors.push('Could not compute POSITION boundsM from glTF accessors');
  }

  return {
    valid: errors.length === 0,
    errors,
    version,
    byteLength: buf.byteLength,
    binChunkLength,
    triangles: totalTriangles,
    meshCount: meshes.length,
    materialCount: Array.isArray(gltf.materials) ? gltf.materials.length : 0,
    externalUriCount,
    animationCount,
    extensionsUsed,
    boundsM,
    glbSha256: sha256Hex(buf),
  };
}
