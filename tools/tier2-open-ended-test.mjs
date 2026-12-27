#!/usr/bin/env node
/**
 * World Forge Tier-2 Open-Ended Invention Stress Test
 *
 * Forges 12 diverse arbitrary inventions via pure Tier-2 declarative `recipe.parts`
 * (none of which have Tier-1 presets) against live RTX 5090 World Forge (:4195),
 * validates strict inspectGlb + dimsM (<=2mm) + baseCenter (0,0,0) + gripM compliance,
 * runs a concurrent burst test, and saves 512x512 studio preview PNGs to docs/previews-tier2/.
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
const PREVIEW_DIR = path.join(ROOT, 'docs', 'previews-tier2');

const BASE_URL = (process.env.FORGE_URL || 'http://100.67.0.16:4195').replace(/\/+$/, '');
const FORCE = process.argv.includes('--force');

function r4(n) {
  return Number(n.toFixed(4));
}

function arcPoints(count, fn) {
  return Array.from({ length: count }, (_, i) => {
    const t = i / (count - 1);
    return fn(t).map(r4);
  });
}

export const TIER2_OPEN_SPECS = [
  // 1. Wooden Wheelbarrow (tests radial_array on axis:'x', angled handles, flared trough, legs)
  {
    slug: '01-wooden-wheelbarrow',
    spec: {
      version: 1,
      kind: 'custom',
      label: 'Wooden garden wheelbarrow with spoked front wheel',
      materials: [
        { name: 'oak hardwood', role: 'frame', massGrams: 9500 },
        { name: 'pine wood', role: 'trough', massGrams: 6200 },
        { name: 'forged iron', role: 'tire', massGrams: 2800 },
      ],
      dimsM: [0.58, 0.62, 1.32],
      massGrams: 18500,
      shapeNotes: 'Tier-2 recipe: wooden wheelbarrow with 8-spoke front iron-rimmed wheel, twin long handles, flared plank tray, and rear support legs',
      recipe: {
        parts: [
          // Front spoked wheel centered at [0, 0.21, 0.45], standing in YZ plane (axle along X)
          { type: 'torus', majorRadius: 0.195, minorRadius: 0.018, majorSegments: 28, minorSegments: 10, pos: [0, 0.21, 0.45], rotDeg: [0, 0, 90], material: 'hardwood' },
          { type: 'torus', majorRadius: 0.212, minorRadius: 0.007, majorSegments: 28, minorSegments: 8, pos: [0, 0.21, 0.45], rotDeg: [0, 0, 90], material: 'iron' },
          { type: 'cylinder', radius: 0.042, height: 0.10, segments: 18, pos: [0, 0.21, 0.45], rotDeg: [0, 0, 90], material: 'hardwood' },
          { type: 'cylinder', radius: 0.015, height: 0.22, segments: 12, pos: [0, 0.21, 0.45], rotDeg: [0, 0, 90], material: 'iron' },
          {
            type: 'radial_array',
            count: 8,
            axis: 'x',
            radiusOffset: 0.11,
            pos: [0, 0.21, 0.45],
            material: 'hardwood',
            part: { type: 'cylinder', radius: 0.011, height: 0.17, segments: 8, material: 'hardwood' },
          },
          // Twin long chassis shafts / handles from front wheel fork (+Z) to rear grips (-Z)
          {
            type: 'tube_curve',
            material: 'hardwood',
            radius: 0.022,
            segments: 10,
            points: [
              [-0.10, 0.21, 0.48],
              [-0.15, 0.28, 0.18],
              [-0.21, 0.36, -0.22],
              [-0.26, 0.45, -0.66],
            ],
          },
          {
            type: 'tube_curve',
            material: 'hardwood',
            radius: 0.022,
            segments: 10,
            points: [
              [0.10, 0.21, 0.48],
              [0.15, 0.28, 0.18],
              [0.21, 0.36, -0.22],
              [0.26, 0.45, -0.66],
            ],
          },
          // Cross-beam risers under trough
          { type: 'bevel_box', size: [0.34, 0.032, 0.042], bevel: 0.005, pos: [0, 0.30, 0.14], material: 'hardwood' },
          { type: 'bevel_box', size: [0.42, 0.032, 0.042], bevel: 0.005, pos: [0, 0.36, -0.20], material: 'hardwood' },
          // Trough floor & flared side/end boards
          { type: 'bevel_box', size: [0.44, 0.026, 0.60], bevel: 0.004, pos: [0, 0.35, -0.02], rotDeg: [-7, 0, 0], material: 'wood' },
          { type: 'bevel_box', size: [0.024, 0.25, 0.64], bevel: 0.004, pos: [-0.245, 0.47, -0.02], rotDeg: [-7, 0, 16], material: 'wood' },
          { type: 'bevel_box', size: [0.024, 0.25, 0.64], bevel: 0.004, pos: [0.245, 0.47, -0.02], rotDeg: [-7, 0, -16], material: 'wood' },
          { type: 'bevel_box', size: [0.50, 0.27, 0.024], bevel: 0.004, pos: [0, 0.44, 0.28], rotDeg: [24, 0, 0], material: 'wood' },
          { type: 'bevel_box', size: [0.50, 0.25, 0.024], bevel: 0.004, pos: [0, 0.46, -0.31], rotDeg: [-18, 0, 0], material: 'wood' },
          // Rear twin support legs & horizontal stretcher resting on y=0
          { type: 'bevel_box', size: [0.034, 0.37, 0.038], bevel: 0.005, pos: [-0.20, 0.185, -0.24], rotDeg: [8, 0, 4], material: 'hardwood' },
          { type: 'bevel_box', size: [0.034, 0.37, 0.038], bevel: 0.005, pos: [0.20, 0.185, -0.24], rotDeg: [8, 0, -4], material: 'hardwood' },
          { type: 'bevel_box', size: [0.40, 0.028, 0.032], bevel: 0.004, pos: [0, 0.11, -0.26], material: 'hardwood' },
        ],
      },
    },
  },

  // 2. Ceramic Teapot with Spout, Handle, and Lid (porcelain + cobalt blue glaze)
  {
    slug: '02-ceramic-teapot',
    spec: {
      version: 1,
      kind: 'custom',
      label: 'Glazed porcelain teapot with curved spout and handle',
      materials: [
        { name: 'white porcelain', role: 'body', massGrams: 680 },
        { name: 'blue ceramic', role: 'trim', massGrams: 140 },
      ],
      dimsM: [0.24, 0.16, 0.15],
      massGrams: 820,
      shapeNotes: 'Tier-2 recipe: globular cream porcelain teapot with cobalt trim, S-curved pouring spout, C-handle, and domed knobbed lid',
      recipe: {
        parts: [
          // Globular teapot body with foot ring and neck collar
          {
            type: 'lathe',
            material: 'porcelain',
            segments: 32,
            profile: [
              [0.0, 0.0],
              [0.044, 0.0],
              [0.048, 0.008],
              [0.045, 0.015],
              [0.068, 0.040],
              [0.075, 0.068],
              [0.072, 0.096],
              [0.054, 0.118],
              [0.044, 0.126],
              [0.047, 0.132],
              [0.038, 0.132],
              [0.036, 0.118],
              [0.0, 0.114],
            ],
          },
          // Cobalt blue shoulder & lid trim bands
          { type: 'torus', majorRadius: 0.0725, minorRadius: 0.0038, majorSegments: 32, minorSegments: 8, pos: [0, 0.082, 0], material: 'ceramic_blue' },
          { type: 'torus', majorRadius: 0.0455, minorRadius: 0.0035, majorSegments: 28, minorSegments: 8, pos: [0, 0.130, 0], material: 'ceramic_blue' },
          // Domed fitted lid with round knob finial
          {
            type: 'lathe',
            material: 'porcelain',
            segments: 28,
            profile: [
              [0.0, 0.128],
              [0.043, 0.128],
              [0.042, 0.136],
              [0.030, 0.144],
              [0.011, 0.147],
              [0.008, 0.152],
              [0.014, 0.157],
              [0.011, 0.163],
              [0.0, 0.165],
            ],
          },
          // Graceful S-curved pouring spout on +X
          {
            type: 'tube_curve',
            material: 'porcelain',
            segments: 12,
            points: [
              [0.064, 0.056, 0],
              [0.088, 0.066, 0],
              [0.106, 0.092, 0],
              [0.118, 0.122, 0],
              [0.130, 0.130, 0],
            ],
            radii: [0.017, 0.013, 0.010, 0.0085, 0.007],
          },
          // Cobalt blue spout tip ring
          { type: 'torus', majorRadius: 0.0075, minorRadius: 0.0022, majorSegments: 16, minorSegments: 6, pos: [0.129, 0.130, 0], rotDeg: [0, 0, -55], material: 'ceramic_blue' },
          // Graceful C-curved ear handle on -X
          {
            type: 'tube_curve',
            material: 'porcelain',
            segments: 10,
            radius: 0.0085,
            points: [
              [-0.058, 0.108, 0],
              [-0.092, 0.118, 0],
              [-0.112, 0.098, 0],
              [-0.110, 0.066, 0],
              [-0.090, 0.042, 0],
              [-0.064, 0.040, 0],
            ],
          },
        ],
      },
    },
  },

  // 3. Brass Eyeglasses (translucent glass lenses, brass wire rims, bridge, hinged temples)
  {
    slug: '03-brass-eyeglasses',
    spec: {
      version: 1,
      kind: 'custom',
      label: 'Round brass spectacles with clear glass lenses',
      materials: [
        { name: 'polished brass', role: 'frame', massGrams: 22 },
        { name: 'clear glass', role: 'lens', massGrams: 16 },
        { name: 'dark ebony', role: 'tips', massGrams: 6 },
      ],
      dimsM: [0.14, 0.048, 0.145],
      massGrams: 44,
      shapeNotes: 'Tier-2 recipe: round brass wire-rimmed spectacles with translucent glass lenses, arched bridge, and folded-open temple ear arms',
      recipe: {
        parts: [
          // Left & right circular brass rims standing upright facing +Z
          { type: 'torus', majorRadius: 0.023, minorRadius: 0.0022, majorSegments: 28, minorSegments: 8, pos: [-0.036, 0.025, 0.062], rotDeg: [90, 0, 0], material: 'brass' },
          { type: 'torus', majorRadius: 0.023, minorRadius: 0.0022, majorSegments: 28, minorSegments: 8, pos: [0.036, 0.025, 0.062], rotDeg: [90, 0, 0], material: 'brass' },
          // Translucent glass lenses seated inside rims
          { type: 'cylinder', radius: 0.0222, height: 0.0026, segments: 24, pos: [-0.036, 0.025, 0.062], rotDeg: [90, 0, 0], material: 'glass' },
          { type: 'cylinder', radius: 0.0222, height: 0.0026, segments: 24, pos: [0.036, 0.025, 0.062], rotDeg: [90, 0, 0], material: 'glass' },
          // Arched nose bridge
          {
            type: 'tube_curve',
            material: 'brass',
            radius: 0.0020,
            segments: 8,
            points: [
              [-0.014, 0.028, 0.062],
              [-0.007, 0.034, 0.064],
              [0.0, 0.036, 0.065],
              [0.007, 0.034, 0.064],
              [0.014, 0.028, 0.062],
            ],
          },
          // Left & right endpiece hinge lugs
          { type: 'bevel_box', size: [0.010, 0.0045, 0.006], bevel: 0.001, pos: [-0.063, 0.028, 0.060], material: 'brass' },
          { type: 'bevel_box', size: [0.010, 0.0045, 0.006], bevel: 0.001, pos: [0.063, 0.028, 0.060], material: 'brass' },
          // Left & right slender brass temple arms sweeping to -Z
          {
            type: 'tube_curve',
            material: 'brass',
            radius: 0.0018,
            segments: 8,
            points: [
              [-0.067, 0.028, 0.058],
              [-0.068, 0.028, 0.010],
              [-0.066, 0.028, -0.042],
            ],
          },
          {
            type: 'tube_curve',
            material: 'brass',
            radius: 0.0018,
            segments: 8,
            points: [
              [0.067, 0.028, 0.058],
              [0.068, 0.028, 0.010],
              [0.066, 0.028, -0.042],
            ],
          },
          // Curved ebony ear-hook temple tips touching resting plane y=0.004
          {
            type: 'tube_curve',
            material: 'ebony',
            radius: 0.0028,
            segments: 8,
            points: [
              [-0.066, 0.028, -0.040],
              [-0.065, 0.026, -0.062],
              [-0.063, 0.014, -0.078],
              [-0.062, 0.004, -0.082],
            ],
          },
          {
            type: 'tube_curve',
            material: 'ebony',
            radius: 0.0028,
            segments: 8,
            points: [
              [0.066, 0.028, -0.040],
              [0.065, 0.026, -0.062],
              [0.063, 0.014, -0.078],
              [0.062, 0.004, -0.082],
            ],
          },
        ],
      },
    },
  },

  // 4. Copper Distillation Alembic (copper boiler, swan-neck, helix condenser in wood tub, glass flask)
  {
    slug: '04-distillation-alembic',
    spec: {
      version: 1,
      kind: 'custom',
      label: 'Copper distillation alembic with coil condenser and glass flask',
      materials: [
        { name: 'hammered copper', role: 'boiler', massGrams: 3200 },
        { name: 'cast iron', role: 'stand', massGrams: 2100 },
        { name: 'oak wood', role: 'tub', massGrams: 1800 },
        { name: 'clear glass', role: 'flask', massGrams: 420 },
      ],
      dimsM: [0.52, 0.46, 0.24],
      massGrams: 7520,
      shapeNotes: 'Tier-2 recipe: copper alembic still on iron tripod stand with swan-neck vapor pipe, helical condenser coil in coopered water tub, and glass receiving flask',
      recipe: {
        parts: [
          // Cast iron tripod ring & 3 splayed legs under copper boiler (x = -0.14)
          { type: 'torus', majorRadius: 0.078, minorRadius: 0.008, majorSegments: 24, minorSegments: 8, pos: [-0.14, 0.095, 0], material: 'cast_iron' },
          {
            type: 'radial_array',
            count: 3,
            axis: 'y',
            radiusOffset: 0.082,
            pos: [-0.14, 0.048, 0],
            material: 'cast_iron',
            part: { type: 'cylinder', radius: 0.0075, height: 0.098, segments: 10, rotDeg: [0, 0, -10], material: 'cast_iron' },
          },
          // Cast-iron firebox ash dish & glowing ember coals under boiler
          { type: 'cylinder', radius: 0.062, height: 0.014, segments: 18, pos: [-0.14, 0.007, 0], material: 'cast_iron' },
          { type: 'sphere', radius: 0.024, segments: 10, rings: 8, pos: [-0.14, 0.022, 0.0], scale: [1.3, 0.65, 1.2], material: 'ember' },
          { type: 'sphere', radius: 0.019, segments: 10, rings: 8, pos: [-0.165, 0.018, 0.022], scale: [1.1, 0.6, 1.0], material: 'charcoal' },
          { type: 'sphere', radius: 0.018, segments: 10, rings: 8, pos: [-0.118, 0.019, -0.02], scale: [1.1, 0.6, 1.0], material: 'ember' },
          // Hammered copper boiler + domed alembic helmet
          {
            type: 'lathe',
            material: 'copper',
            segments: 28,
            pos: [-0.14, 0.088, 0],
            profile: [
              [0.0, 0.0],
              [0.068, 0.0],
              [0.094, 0.042],
              [0.098, 0.095],
              [0.082, 0.142],
              [0.056, 0.165],
              [0.062, 0.175],
              [0.052, 0.185],
              [0.072, 0.220],
              [0.068, 0.258],
              [0.036, 0.295],
              [0.018, 0.315],
              [0.0, 0.318],
            ],
          },
          // Brass locking flange ring between pot and helmet
          { type: 'torus', majorRadius: 0.062, minorRadius: 0.0055, majorSegments: 24, minorSegments: 8, pos: [-0.14, 0.262, 0], material: 'brass' },
          // Sweeping copper swan-neck vapor pipe arcing over to condenser tub (+X)
          {
            type: 'tube_curve',
            material: 'copper',
            segments: 10,
            points: [
              [-0.14, 0.40, 0],
              [-0.13, 0.445, 0],
              [-0.08, 0.455, 0],
              [-0.01, 0.415, 0],
              [0.05, 0.330, 0],
              [0.085, 0.235, 0],
            ],
            radii: [0.018, 0.016, 0.014, 0.012, 0.010, 0.009],
          },
          // Coopered wooden cooling condenser tub (hollow open-top lathe) at x = +0.085
          {
            type: 'lathe',
            material: 'wood',
            segments: 26,
            pos: [0.085, 0.0, 0],
            profile: [
              [0.0, 0.0],
              [0.072, 0.0],
              [0.084, 0.24],
              [0.074, 0.24],
              [0.064, 0.02],
              [0.0, 0.02],
            ],
          },
          // Brass tub hoops
          { type: 'torus', majorRadius: 0.076, minorRadius: 0.004, majorSegments: 26, minorSegments: 6, pos: [0.085, 0.06, 0], material: 'brass' },
          { type: 'torus', majorRadius: 0.082, minorRadius: 0.004, majorSegments: 26, minorSegments: 6, pos: [0.085, 0.19, 0], material: 'brass' },
          // Water surface disc inside cooling tub
          { type: 'cylinder', radius: 0.072, height: 0.008, segments: 24, pos: [0.085, 0.21, 0], material: 'water' },
          // Helical copper condenser coil inside tub
          { type: 'helix', radius: 0.044, height: 0.18, turns: 4.5, tubeRadius: 0.0065, stepsPerTurn: 14, segments: 8, pos: [0.085, 0.045, 0], material: 'copper' },
          // Drip outlet pipe exiting tub into receiving flask
          {
            type: 'tube_curve',
            material: 'copper',
            radius: 0.006,
            segments: 8,
            points: [
              [0.145, 0.095, 0],
              [0.185, 0.092, 0],
              [0.215, 0.082, 0],
              [0.222, 0.072, 0],
            ],
          },
          // Translucent glass receiving flask at x = +0.222
          {
            type: 'lathe',
            material: 'glass',
            segments: 24,
            pos: [0.222, 0.0, 0],
            profile: [
              [0.0, 0.0],
              [0.032, 0.0],
              [0.046, 0.024],
              [0.045, 0.048],
              [0.020, 0.072],
              [0.016, 0.105],
              [0.020, 0.112],
              [0.013, 0.112],
              [0.013, 0.072],
              [0.0, 0.065],
            ],
          },
        ],
      },
    },
  },

  // 5. Spinning Wheel (tests radial_array on axis:'z', sloped bench, treadle, flyer & bobbin, drive band)
  {
    slug: '05-spinning-wheel',
    spec: {
      version: 1,
      kind: 'custom',
      label: 'Wooden Saxony treadle spinning wheel with flyer and bobbin',
      materials: [
        { name: 'walnut hardwood', role: 'frame', massGrams: 6400 },
        { name: 'oak wood', role: 'wheel', massGrams: 2800 },
        { name: 'unbleached linen', role: 'yarn', massGrams: 180 },
        { name: 'forged iron', role: 'spindle', massGrams: 340 },
      ],
      dimsM: [0.78, 0.86, 0.36],
      massGrams: 9720,
      shapeNotes: 'Tier-2 recipe: traditional Saxony wooden spinning wheel with 12-spoke drive wheel, angled bench, foot treadle, pitman rod, flyer bobbin, and cord drive belt',
      recipe: {
        parts: [
          // Sloped hardwood bench table
          { type: 'bevel_box', size: [0.64, 0.042, 0.16], bevel: 0.008, pos: [-0.04, 0.34, 0], rotDeg: [0, 0, -10], material: 'hardwood' },
          // 3 splayed turned legs reaching y=0
          { type: 'cylinder', radiusTop: 0.020, radiusBottom: 0.015, height: 0.34, segments: 12, pos: [0.22, 0.165, -0.09], rotDeg: [12, 0, -8], material: 'hardwood' },
          { type: 'cylinder', radiusTop: 0.020, radiusBottom: 0.015, height: 0.34, segments: 12, pos: [0.22, 0.165, 0.09], rotDeg: [-12, 0, -8], material: 'hardwood' },
          { type: 'cylinder', radiusTop: 0.022, radiusBottom: 0.016, height: 0.42, segments: 12, pos: [-0.28, 0.205, 0], rotDeg: [0, 0, 12], material: 'hardwood' },
          // Foot treadle board & lower pivot bar
          { type: 'cylinder', radius: 0.012, height: 0.24, segments: 10, pos: [0.22, 0.05, 0], rotDeg: [90, 0, 0], material: 'hardwood' },
          { type: 'bevel_box', size: [0.34, 0.018, 0.11], bevel: 0.004, pos: [0.06, 0.07, 0], rotDeg: [0, 0, -10], material: 'wood' },
          // Upright wheel support posts (twin maidens for wheel hub)
          { type: 'cylinder', radius: 0.016, height: 0.32, segments: 12, pos: [0.16, 0.45, -0.055], material: 'hardwood' },
          { type: 'cylinder', radius: 0.016, height: 0.32, segments: 12, pos: [0.16, 0.45, 0.055], material: 'hardwood' },
          // Large 12-spoke drive wheel centered at [0.16, 0.59, 0] in XY plane (axle along Z)
          { type: 'torus', majorRadius: 0.255, minorRadius: 0.020, majorSegments: 36, minorSegments: 10, pos: [0.16, 0.59, 0], rotDeg: [90, 0, 0], material: 'wood' },
          { type: 'cylinder', radius: 0.044, height: 0.12, segments: 18, pos: [0.16, 0.59, 0], rotDeg: [90, 0, 0], material: 'hardwood' },
          {
            type: 'radial_array',
            count: 12,
            axis: 'z',
            radiusOffset: 0.145,
            pos: [0.16, 0.59, 0],
            material: 'wood',
            part: { type: 'cylinder', radius: 0.0085, height: 0.22, segments: 8, rotDeg: [0, 0, 90], material: 'wood' },
          },
          // Crank & pitman connecting rod from treadle to wheel axle
          { type: 'cylinder', radius: 0.008, height: 0.52, segments: 8, pos: [0.13, 0.34, 0.068], rotDeg: [0, 0, -6], material: 'wood' },
          // Mother-of-all flyer assembly on left (-X)
          { type: 'bevel_box', size: [0.14, 0.032, 0.08], bevel: 0.005, pos: [-0.26, 0.42, 0], material: 'hardwood' },
          { type: 'cylinder', radius: 0.013, height: 0.22, segments: 10, pos: [-0.30, 0.52, 0], material: 'hardwood' },
          { type: 'cylinder', radius: 0.013, height: 0.22, segments: 10, pos: [-0.22, 0.52, 0], material: 'hardwood' },
          // Horizontal iron spindle & wound linen yarn bobbin
          { type: 'cylinder', radius: 0.006, height: 0.19, segments: 10, pos: [-0.26, 0.59, 0], rotDeg: [0, 0, 90], material: 'iron' },
          { type: 'cylinder', radius: 0.032, height: 0.09, segments: 16, pos: [-0.26, 0.59, 0], rotDeg: [0, 0, 90], material: 'linen' },
          { type: 'cylinder', radius: 0.044, height: 0.014, segments: 18, pos: [-0.215, 0.59, 0], rotDeg: [0, 0, 90], material: 'hardwood' },
          // U-shaped flyer arms around bobbin
          {
            type: 'tube_curve',
            material: 'hardwood',
            radius: 0.007,
            segments: 8,
            points: [
              [-0.22, 0.64, 0],
              [-0.31, 0.64, 0],
              [-0.325, 0.59, 0],
              [-0.31, 0.54, 0],
              [-0.22, 0.54, 0],
            ],
          },
          // Taut cord drive band hugging drive wheel rim and wrapping around whorl pulley
          {
            type: 'tube_curve',
            material: 'cord',
            radius: 0.0038,
            segments: 6,
            cyclic: true,
            points: [
              [0.16, 0.855, 0],
              [0.34, 0.77, 0],
              [0.425, 0.59, 0],
              [0.34, 0.41, 0],
              [0.16, 0.325, 0],
              [-0.215, 0.548, 0],
              [-0.215, 0.632, 0],
            ],
          },
        ],
      },
    },
  },

  // 6. Fishing Rod with Spinning Reel, Line Guides, Line & Bobber
  {
    slug: '06-fishing-rod',
    spec: {
      version: 1,
      kind: 'custom',
      label: 'Split-bamboo fishing rod with metal spinning reel and bobber',
      materials: [
        { name: 'bamboo reed', role: 'rod', massGrams: 140 },
        { name: 'cork', role: 'grip', massGrams: 45 },
        { name: 'silver metal', role: 'reel', massGrams: 210 },
        { name: 'hemp cord', role: 'line', massGrams: 15 },
      ],
      dimsM: [0.12, 0.42, 1.45],
      massGrams: 410,
      shapeNotes: 'Tier-2 recipe: curved tapered bamboo fishing rod with cork handle, underslung metal spinning reel and crank, 5 line guide rings, hanging line, and red-white float bobber',
      recipe: {
        parts: [
          // Tapered curved bamboo rod blank (butt at -Z, curved flexible tip at +Z)
          {
            type: 'tube_curve',
            material: 'reed',
            segments: 10,
            points: [
              [0, 0.14, -0.68],
              [0, 0.18, -0.42],
              [0, 0.24, -0.10],
              [0, 0.31, 0.24],
              [0, 0.37, 0.52],
              [0, 0.39, 0.72],
            ],
            radii: [0.011, 0.010, 0.008, 0.0062, 0.0042, 0.0028],
          },
          // Turned cork handle grip & brass reel seat collars
          {
            type: 'tube_curve',
            material: 'cork',
            segments: 12,
            points: [
              [0, 0.14, -0.68],
              [0, 0.175, -0.45],
            ],
            radii: [0.018, 0.017],
          },
          { type: 'torus', majorRadius: 0.018, minorRadius: 0.004, majorSegments: 16, minorSegments: 6, pos: [0, 0.142, -0.67], rotDeg: [80, 0, 0], material: 'brass' },
          { type: 'torus', majorRadius: 0.017, minorRadius: 0.004, majorSegments: 16, minorSegments: 6, pos: [0, 0.168, -0.49], rotDeg: [80, 0, 0], material: 'brass' },
          // Underslung spinning reel stem, gearbox body, spool, crank arm & knob
          { type: 'bevel_box', size: [0.014, 0.055, 0.022], bevel: 0.003, pos: [0, 0.125, -0.52], material: 'silver' },
          { type: 'sphere', radius: 0.028, segments: 14, rings: 10, pos: [0, 0.088, -0.53], material: 'cast_iron' },
          { type: 'cylinder', radius: 0.024, height: 0.044, segments: 18, pos: [0, 0.088, -0.485], rotDeg: [90, 0, 0], material: 'silver' },
          { type: 'cylinder', radius: 0.020, height: 0.028, segments: 16, pos: [0, 0.088, -0.485], rotDeg: [90, 0, 0], material: 'cord' },
          { type: 'cylinder', radius: 0.0045, height: 0.052, segments: 8, pos: [0.036, 0.088, -0.53], rotDeg: [0, 0, 90], material: 'silver' },
          { type: 'cylinder', radius: 0.0045, height: 0.045, segments: 8, pos: [0.058, 0.105, -0.53], material: 'silver' },
          { type: 'cylinder', radius: 0.009, height: 0.026, segments: 10, pos: [0.072, 0.122, -0.53], rotDeg: [0, 0, 90], material: 'ebony' },
          // 5 metal line-guide rings hanging underneath the rod
          { type: 'torus', majorRadius: 0.015, minorRadius: 0.0022, majorSegments: 16, minorSegments: 6, pos: [0, 0.198, -0.24], rotDeg: [90, 0, 0], material: 'silver' },
          { type: 'torus', majorRadius: 0.012, minorRadius: 0.0020, majorSegments: 14, minorSegments: 6, pos: [0, 0.252, 0.04], rotDeg: [90, 0, 0], material: 'silver' },
          { type: 'torus', majorRadius: 0.010, minorRadius: 0.0018, majorSegments: 14, minorSegments: 6, pos: [0, 0.308, 0.28], rotDeg: [90, 0, 0], material: 'silver' },
          { type: 'torus', majorRadius: 0.0085, minorRadius: 0.0018, majorSegments: 14, minorSegments: 6, pos: [0, 0.354, 0.50], rotDeg: [90, 0, 0], material: 'silver' },
          { type: 'torus', majorRadius: 0.007, minorRadius: 0.0018, majorSegments: 14, minorSegments: 6, pos: [0, 0.382, 0.72], rotDeg: [90, 0, 0], material: 'silver' },
          // Fishing line from reel through guides & hanging down from tip
          {
            type: 'tube_curve',
            material: 'cord',
            radius: 0.0016,
            segments: 6,
            points: [
              [0, 0.088, -0.46],
              [0, 0.184, -0.24],
              [0, 0.242, 0.04],
              [0, 0.300, 0.28],
              [0, 0.347, 0.50],
              [0, 0.376, 0.72],
              [0, 0.240, 0.725],
              [0, 0.040, 0.725],
            ],
          },
          // Classic red & white bobber float + silver hook near bottom of line
          { type: 'sphere', radius: 0.018, segments: 14, rings: 10, pos: [0, 0.145, 0.725], material: 'cloth_red' },
          { type: 'sphere', radius: 0.0175, segments: 14, rings: 10, pos: [0, 0.132, 0.725], material: 'porcelain' },
          {
            type: 'tube_curve',
            material: 'silver',
            radius: 0.0020,
            segments: 6,
            points: [
              [0, 0.042, 0.725],
              [0, 0.016, 0.725],
              [0, 0.006, 0.735],
              [0, 0.016, 0.745],
              [0, 0.025, 0.740],
            ],
          },
        ],
      },
    },
  },

  // 7. Wooden Pocket Compass (boolean_diff hollowed housing, glass crystal over brass dial & red/silver needle, hinged lid)
  {
    slug: '07-wooden-compass',
    spec: {
      version: 1,
      kind: 'custom',
      label: 'Hinged wooden pocket compass with brass bezel and glass cover',
      materials: [
        { name: 'walnut hardwood', role: 'case', massGrams: 140 },
        { name: 'polished brass', role: 'bezel', massGrams: 65 },
        { name: 'clear glass', role: 'crystal', massGrams: 24 },
        { name: 'parchment paper', role: 'dial', massGrams: 8 },
      ],
      dimsM: [0.11, 0.105, 0.148],
      massGrams: 237,
      shapeNotes: 'Tier-2 recipe: hollowed wooden pocket compass box with open hinged lid, parchment compass rose dial, red-silver magnetic needle, brass ticks, and clear glass crystal',
      recipe: {
        parts: [
          // Hollowed circular wooden base case via boolean_diff
          {
            type: 'boolean_diff',
            target: { type: 'cylinder', radius: 0.052, height: 0.024, segments: 32, pos: [0, 0.012, 0], material: 'hardwood' },
            cutters: [
              { type: 'cylinder', radius: 0.042, height: 0.018, segments: 28, pos: [0, 0.018, 0] },
            ],
          },
          // Parchment compass rose dial face inside cavity
          { type: 'cylinder', radius: 0.0415, height: 0.003, segments: 28, pos: [0, 0.011, 0], material: 'paper' },
          // Brass bezel ring around cavity rim
          { type: 'torus', majorRadius: 0.044, minorRadius: 0.0032, majorSegments: 32, minorSegments: 8, pos: [0, 0.023, 0], material: 'brass' },
          // 8 radial brass cardinal tick bars
          {
            type: 'radial_array',
            count: 8,
            axis: 'y',
            radiusOffset: 0.032,
            pos: [0, 0.0135, 0],
            material: 'brass',
            part: { type: 'bevel_box', size: [0.010, 0.0022, 0.0028], bevel: 0.0005, material: 'brass' },
          },
          // Center brass pivot pin + red north & silver south magnetic needle
          { type: 'cylinder', radius: 0.0032, height: 0.008, segments: 12, pos: [0, 0.0155, 0], material: 'brass' },
          { type: 'cone', radiusBottom: 0.0045, radiusTop: 0.0005, height: 0.032, segments: 4, pos: [0, 0.0175, 0.016], rotDeg: [90, 0, 0], smooth: false, material: 'cloth_red' },
          { type: 'cone', radiusBottom: 0.0045, radiusTop: 0.0005, height: 0.032, segments: 4, pos: [0, 0.0175, -0.016], rotDeg: [-90, 0, 0], smooth: false, material: 'silver' },
          // Translucent glass crystal cover seated over bezel
          { type: 'cylinder', radius: 0.0425, height: 0.0025, segments: 28, pos: [0, 0.0225, 0], material: 'glass' },
          // Brass rear hinge barrel & front clasp button
          { type: 'cylinder', radius: 0.0045, height: 0.024, segments: 12, pos: [0, 0.023, -0.052], rotDeg: [0, 0, 90], material: 'brass' },
          { type: 'sphere', radius: 0.0045, segments: 10, rings: 8, pos: [0, 0.014, 0.053], material: 'brass' },
          // Open hinged hardwood lid tilted back 68 degrees
          {
            type: 'cylinder',
            radius: 0.051,
            height: 0.010,
            segments: 32,
            pos: [0, 0.068, -0.072],
            rotDeg: [68, 0, 0],
            material: 'hardwood',
          },
          // Brass medallion inlay on inner lid face
          {
            type: 'torus',
            majorRadius: 0.036,
            minorRadius: 0.0025,
            majorSegments: 24,
            minorSegments: 6,
            pos: [0, 0.066, -0.067],
            rotDeg: [68, 0, 0],
            material: 'brass',
          },
        ],
      },
    },
  },

  // 8. Crimson Silk & Bamboo Parasol / Umbrella (lathe canopy, radial_array ribs, curved J-handle)
  {
    slug: '08-parasol-umbrella',
    spec: {
      version: 1,
      kind: 'custom',
      label: 'Crimson silk and bamboo parasol umbrella',
      materials: [
        { name: 'crimson silk', role: 'canopy', massGrams: 220 },
        { name: 'bamboo reed', role: 'shaft', massGrams: 190 },
        { name: 'oak hardwood', role: 'handle', massGrams: 110 },
        { name: 'polished brass', role: 'tip', massGrams: 40 },
      ],
      dimsM: [0.84, 0.82, 0.84],
      massGrams: 560,
      shapeNotes: 'Tier-2 recipe: open crimson silk parasol with curved 12-ribbed dome canopy, bamboo shaft, underside rib struts, brass ferrule tip, and J-curved wooden handle',
      recipe: {
        parts: [
          // Curved 12-panel dome silk canopy (double-sided thin profile lathe so underside looks great too)
          {
            type: 'lathe',
            material: 'crimson silk',
            segments: 12,
            profile: [
              [0.0, 0.775],
              [0.10, 0.762],
              [0.22, 0.726],
              [0.33, 0.668],
              [0.42, 0.592],
              [0.415, 0.585],
              [0.325, 0.660],
              [0.215, 0.718],
              [0.095, 0.754],
              [0.0, 0.766],
            ],
          },
          // 12 bamboo underside canopy ribs via radial_array
          {
            type: 'radial_array',
            count: 12,
            axis: 'y',
            radiusOffset: 0.21,
            pos: [0, 0.672, 0],
            material: 'reed',
            part: { type: 'cylinder', radius: 0.0045, height: 0.44, segments: 6, rotDeg: [0, 0, 64], material: 'reed' },
          },
          // 12 short underside stretcher struts connecting runner collar to ribs
          {
            type: 'radial_array',
            count: 12,
            axis: 'y',
            radiusOffset: 0.11,
            pos: [0, 0.60, 0],
            material: 'reed',
            part: { type: 'cylinder', radius: 0.0038, height: 0.22, segments: 6, rotDeg: [0, 0, -56], material: 'reed' },
          },
          // Sliding bamboo runner collar + top brass ferrule spire
          { type: 'cylinder', radius: 0.018, height: 0.036, segments: 14, pos: [0, 0.535, 0], material: 'brass' },
          { type: 'cone', radiusBottom: 0.014, radiusTop: 0.003, height: 0.068, segments: 14, pos: [0, 0.805, 0], material: 'brass' },
          // Central slender bamboo shaft
          { type: 'cylinder', radius: 0.0095, height: 0.68, segments: 14, pos: [0, 0.43, 0], material: 'reed' },
          // Brass handle collar ring
          { type: 'torus', majorRadius: 0.013, minorRadius: 0.0035, majorSegments: 16, minorSegments: 6, pos: [0, 0.105, 0], material: 'brass' },
          // Classic curved hardwood J-hook umbrella handle
          {
            type: 'tube_curve',
            material: 'hardwood',
            radius: 0.0115,
            segments: 10,
            points: [
              [0, 0.105, 0],
              [0, 0.045, 0],
              [0.014, 0.018, 0],
              [0.044, 0.012, 0],
              [0.070, 0.028, 0],
              [0.075, 0.062, 0],
            ],
          },
        ],
      },
    },
  },

  // 9. Carved Wooden Lyre Harp (boolean_diff soundbox hole, curved swan-neck arms, crossbar, 7 bronze strings & bone pegs)
  {
    slug: '09-wooden-lyre-harp',
    spec: {
      version: 1,
      kind: 'custom',
      label: 'Carved wooden 7-string lyre harp with bone tuning pegs',
      materials: [
        { name: 'walnut hardwood', role: 'body', massGrams: 720 },
        { name: 'gold bronze', role: 'strings', massGrams: 55 },
        { name: 'carved bone', role: 'pegs', massGrams: 35 },
      ],
      dimsM: [0.34, 0.52, 0.09],
      massGrams: 810,
      shapeNotes: 'Tier-2 recipe: classical wooden 7-string lyre harp with pierced soundbox, brass sound-hole rosette, curved twin arms, crossbar yoke, and bone tuning pegs',
      recipe: {
        parts: [
          // Carved hardwood soundbox with circular sound hole via boolean_diff
          {
            type: 'boolean_diff',
            target: { type: 'bevel_box', size: [0.22, 0.17, 0.068], bevel: 0.016, pos: [0, 0.092, 0], material: 'hardwood' },
            cutters: [
              { type: 'cylinder', radius: 0.036, height: 0.09, segments: 24, pos: [0, 0.105, 0.025], rotDeg: [90, 0, 0] },
            ],
          },
          // Soundbox base plinth + brass sound-hole rosette ring + wooden bridge saddle
          { type: 'bevel_box', size: [0.24, 0.022, 0.082], bevel: 0.006, pos: [0, 0.011, 0], material: 'wood' },
          { type: 'torus', majorRadius: 0.038, minorRadius: 0.0045, majorSegments: 24, minorSegments: 8, pos: [0, 0.105, 0.034], rotDeg: [90, 0, 0], material: 'brass' },
          { type: 'bevel_box', size: [0.15, 0.014, 0.018], bevel: 0.003, pos: [0, 0.048, 0.036], material: 'bone' },
          // Twin curved S-scroll wooden lyre arms
          {
            type: 'tube_curve',
            material: 'hardwood',
            segments: 10,
            points: [
              [-0.085, 0.165, 0],
              [-0.145, 0.245, 0],
              [-0.155, 0.355, 0],
              [-0.130, 0.455, 0],
              [-0.142, 0.500, 0],
            ],
            radii: [0.020, 0.017, 0.015, 0.014, 0.016],
          },
          {
            type: 'tube_curve',
            material: 'hardwood',
            segments: 10,
            points: [
              [0.085, 0.165, 0],
              [0.145, 0.245, 0],
              [0.155, 0.355, 0],
              [0.130, 0.455, 0],
              [0.142, 0.500, 0],
            ],
            radii: [0.020, 0.017, 0.015, 0.014, 0.016],
          },
          // Upper horizontal crossbar yoke with brass end caps
          { type: 'cylinder', radius: 0.015, height: 0.32, segments: 14, pos: [0, 0.462, 0], rotDeg: [0, 0, 90], material: 'wood' },
          { type: 'sphere', radius: 0.020, segments: 12, rings: 8, pos: [-0.162, 0.462, 0], material: 'brass' },
          { type: 'sphere', radius: 0.020, segments: 12, rings: 8, pos: [0.162, 0.462, 0], material: 'brass' },
          // 7 taut gold strings + 7 protruding bone tuning pegs
          ...[-0.06, -0.04, -0.02, 0.0, 0.02, 0.04, 0.06].flatMap((sx) => [
            { type: 'cylinder', radius: 0.0018, height: 0.415, segments: 6, pos: [sx, 0.255, 0.016], material: 'gold' },
            { type: 'cylinder', radius: 0.0042, height: 0.042, segments: 8, pos: [sx, 0.468, -0.012], rotDeg: [70, 0, 0], material: 'bone' },
          ]),
        ],
      },
    },
  },

  // 10. Canvas Field Backpack with Bedroll & Leather Straps
  {
    slug: '10-canvas-backpack',
    spec: {
      version: 1,
      kind: 'custom',
      label: 'Forest canvas field backpack with rolled blanket and leather straps',
      materials: [
        { name: 'forest green canvas', role: 'body', massGrams: 780 },
        { name: 'ochre cloth', role: 'bedroll', massGrams: 460 },
        { name: 'leather', role: 'straps', massGrams: 280 },
        { name: 'polished brass', role: 'buckles', massGrams: 90 },
      ],
      dimsM: [0.34, 0.46, 0.22],
      massGrams: 1610,
      shapeNotes: 'Tier-2 recipe: forest canvas rucksack with storm flap, twin front pockets, top ochre rolled bedroll, leather buckle straps, and curved shoulder harness',
      recipe: {
        parts: [
          // Main canvas rucksack body + leather reinforced bottom boot
          { type: 'bevel_box', size: [0.29, 0.34, 0.145], bevel: 0.032, pos: [0, 0.195, 0], material: 'cloth_green' },
          { type: 'bevel_box', size: [0.296, 0.065, 0.152], bevel: 0.018, pos: [0, 0.034, 0], material: 'leather' },
          // Top overlapping storm flap
          { type: 'bevel_box', size: [0.30, 0.095, 0.155], bevel: 0.025, pos: [0, 0.345, 0.010], rotDeg: [8, 0, 0], material: 'cloth_green' },
          // Twin front bellows utility pockets
          { type: 'bevel_box', size: [0.115, 0.135, 0.046], bevel: 0.012, pos: [-0.072, 0.135, 0.086], material: 'cloth_green' },
          { type: 'bevel_box', size: [0.115, 0.135, 0.046], bevel: 0.012, pos: [0.072, 0.135, 0.086], material: 'cloth_green' },
          // Pocket flaps
          { type: 'bevel_box', size: [0.118, 0.034, 0.048], bevel: 0.008, pos: [-0.072, 0.205, 0.090], rotDeg: [14, 0, 0], material: 'leather' },
          { type: 'bevel_box', size: [0.118, 0.034, 0.048], bevel: 0.008, pos: [0.072, 0.205, 0.090], rotDeg: [14, 0, 0], material: 'leather' },
          // Rolled ochre wool bedroll strapped across top of pack
          { type: 'cylinder', radius: 0.056, height: 0.33, segments: 20, pos: [0, 0.415, -0.005], rotDeg: [0, 0, 90], material: 'cloth_ochre' },
          { type: 'torus', majorRadius: 0.058, minorRadius: 0.006, majorSegments: 20, minorSegments: 6, pos: [-0.085, 0.415, -0.005], rotDeg: [0, 0, 90], material: 'leather' },
          { type: 'torus', majorRadius: 0.058, minorRadius: 0.006, majorSegments: 20, minorSegments: 6, pos: [0.085, 0.415, -0.005], rotDeg: [0, 0, 90], material: 'leather' },
          // Front vertical leather cinch straps + brass buckles
          { type: 'bevel_box', size: [0.022, 0.24, 0.012], bevel: 0.003, pos: [-0.078, 0.27, 0.094], material: 'leather' },
          { type: 'bevel_box', size: [0.022, 0.24, 0.012], bevel: 0.003, pos: [0.078, 0.27, 0.094], material: 'leather' },
          { type: 'bevel_box', size: [0.030, 0.028, 0.016], bevel: 0.004, pos: [-0.078, 0.275, 0.098], material: 'brass' },
          { type: 'bevel_box', size: [0.030, 0.028, 0.016], bevel: 0.004, pos: [0.078, 0.275, 0.098], material: 'brass' },
          // Rear curved padded leather shoulder straps (-Z back face)
          {
            type: 'tube_curve',
            material: 'leather',
            radius: 0.014,
            segments: 8,
            points: [
              [-0.075, 0.335, -0.072],
              [-0.092, 0.310, -0.112],
              [-0.095, 0.195, -0.122],
              [-0.090, 0.095, -0.105],
              [-0.085, 0.065, -0.072],
            ],
          },
          {
            type: 'tube_curve',
            material: 'leather',
            radius: 0.014,
            segments: 8,
            points: [
              [0.075, 0.335, -0.072],
              [0.092, 0.310, -0.112],
              [0.095, 0.195, -0.122],
              [0.090, 0.095, -0.105],
              [0.085, 0.065, -0.072],
            ],
          },
          // Top leather grab handle loop
          {
            type: 'tube_curve',
            material: 'leather',
            radius: 0.009,
            segments: 8,
            points: [
              [-0.045, 0.385, -0.062],
              [-0.030, 0.430, -0.078],
              [0.0, 0.440, -0.082],
              [0.030, 0.430, -0.078],
              [0.045, 0.385, -0.062],
            ],
          },
        ],
      },
    },
  },

  // 11. Ladder-Back Wooden Dining Chair
  {
    slug: '11-wooden-chair',
    spec: {
      version: 1,
      kind: 'custom',
      label: 'Crafted oak ladder-back wooden chair',
      materials: [
        { name: 'oak hardwood', role: 'frame', massGrams: 5400 },
        { name: 'ash wood', role: 'seat', massGrams: 2200 },
      ],
      dimsM: [0.46, 0.88, 0.48],
      massGrams: 7600,
      shapeNotes: 'Tier-2 recipe: solid oak ladder-back dining chair with thick contoured seat, four splayed legs, four stretcher rungs, raked rear stiles, and three arched back slats',
      recipe: {
        parts: [
          // Contoured thick wooden seat slab
          { type: 'bevel_box', size: [0.44, 0.038, 0.43], bevel: 0.010, pos: [0, 0.445, 0.01], material: 'wood' },
          // Seat apron rails underneath
          { type: 'bevel_box', size: [0.36, 0.045, 0.024], bevel: 0.004, pos: [0, 0.405, 0.18], material: 'hardwood' },
          { type: 'bevel_box', size: [0.36, 0.045, 0.024], bevel: 0.004, pos: [0, 0.405, -0.17], material: 'hardwood' },
          { type: 'bevel_box', size: [0.024, 0.045, 0.34], bevel: 0.004, pos: [-0.18, 0.405, 0.005], material: 'hardwood' },
          { type: 'bevel_box', size: [0.024, 0.045, 0.34], bevel: 0.004, pos: [0.18, 0.405, 0.005], material: 'hardwood' },
          // Front legs (tapered, slightly splayed)
          { type: 'cylinder', radiusTop: 0.022, radiusBottom: 0.016, height: 0.44, segments: 14, pos: [-0.185, 0.22, 0.185], rotDeg: [-4, 0, -4], material: 'hardwood' },
          { type: 'cylinder', radiusTop: 0.022, radiusBottom: 0.016, height: 0.44, segments: 14, pos: [0.185, 0.22, 0.185], rotDeg: [-4, 0, 4], material: 'hardwood' },
          // Rear legs + continuous tall backrest stiles (gentle backward rake)
          { type: 'cylinder', radiusTop: 0.021, radiusBottom: 0.016, height: 0.44, segments: 14, pos: [-0.18, 0.22, -0.18], rotDeg: [5, 0, -3], material: 'hardwood' },
          { type: 'cylinder', radiusTop: 0.021, radiusBottom: 0.016, height: 0.44, segments: 14, pos: [0.18, 0.22, -0.18], rotDeg: [5, 0, 3], material: 'hardwood' },
          { type: 'cylinder', radiusTop: 0.018, radiusBottom: 0.021, height: 0.44, segments: 14, pos: [-0.18, 0.655, -0.205], rotDeg: [-8, 0, 0], material: 'hardwood' },
          { type: 'cylinder', radiusTop: 0.018, radiusBottom: 0.021, height: 0.44, segments: 14, pos: [0.18, 0.655, -0.205], rotDeg: [-8, 0, 0], material: 'hardwood' },
          // Turned finial balls atop backrest stiles
          { type: 'sphere', radius: 0.022, segments: 12, rings: 10, pos: [-0.18, 0.875, -0.236], material: 'hardwood' },
          { type: 'sphere', radius: 0.022, segments: 12, rings: 10, pos: [0.18, 0.875, -0.236], material: 'hardwood' },
          // 4 lower horizontal stretcher rungs tying the legs together
          { type: 'cylinder', radius: 0.011, height: 0.37, segments: 10, pos: [0, 0.16, 0.19], rotDeg: [0, 0, 90], material: 'wood' },
          { type: 'cylinder', radius: 0.011, height: 0.36, segments: 10, pos: [0, 0.16, -0.185], rotDeg: [0, 0, 90], material: 'wood' },
          { type: 'cylinder', radius: 0.011, height: 0.37, segments: 10, pos: [-0.185, 0.19, 0.0], rotDeg: [90, 0, 0], material: 'wood' },
          { type: 'cylinder', radius: 0.011, height: 0.37, segments: 10, pos: [0.185, 0.19, 0.0], rotDeg: [90, 0, 0], material: 'wood' },
          // 3 slightly arched horizontal backrest slats
          { type: 'bevel_box', size: [0.35, 0.056, 0.018], bevel: 0.005, pos: [0, 0.57, -0.195], rotDeg: [-8, 0, 0], material: 'wood' },
          { type: 'bevel_box', size: [0.35, 0.062, 0.018], bevel: 0.005, pos: [0, 0.685, -0.212], rotDeg: [-8, 0, 0], material: 'wood' },
          { type: 'bevel_box', size: [0.36, 0.072, 0.020], bevel: 0.006, pos: [0, 0.805, -0.228], rotDeg: [-8, 0, 0], material: 'wood' },
        ],
      },
    },
  },

  // 12. Cast-Iron Tripod Brazier Stove (boolean_diff vented bowl, tripod legs, grate bars, glowing embers & drop rings)
  {
    slug: '12-iron-brazier-stove',
    spec: {
      version: 1,
      kind: 'custom',
      label: 'Cast-iron tripod brazier stove with glowing charcoal embers',
      materials: [
        { name: 'cast iron', role: 'bowl', massGrams: 11200 },
        { name: 'forged iron', role: 'grate', massGrams: 1800 },
        { name: 'glowing coal ember', role: 'coals', massGrams: 950 },
        { name: 'charcoal', role: 'ash', massGrams: 850 },
      ],
      dimsM: [0.42, 0.52, 0.42],
      massGrams: 14800,
      shapeNotes: 'Tier-2 recipe: deep cast-iron brazier fire bowl with pierced air-draft vents, flared rim, side drop-ring handles, curved tripod legs with stabilizer ring, iron grate, and glowing ember coal mound',
      recipe: {
        parts: [
          // Deep cast-iron fire bowl with 6 radial draft vents cut by boolean_diff
          {
            type: 'boolean_diff',
            target: {
              type: 'lathe',
              material: 'cast_iron',
              segments: 28,
              pos: [0, 0.20, 0],
              profile: [
                [0.0, 0.0],
                [0.105, 0.0],
                [0.155, 0.06],
                [0.185, 0.16],
                [0.198, 0.25],
                [0.215, 0.28],
                [0.192, 0.285],
                [0.172, 0.24],
                [0.152, 0.14],
                [0.115, 0.05],
                [0.0, 0.035],
              ],
            },
            cutters: Array.from({ length: 6 }, (_, i) => {
              const a = (2 * Math.PI * i) / 6;
              return {
                type: 'cylinder',
                radius: 0.016,
                height: 0.12,
                segments: 12,
                pos: [r4(Math.cos(a) * 0.17), 0.34, r4(Math.sin(a) * 0.17)],
                rotDeg: [0, r4((-a * 180) / Math.PI), 90],
              };
            }),
          },
          // Heavy rolled rim bead & lower tripod stabilizer ring
          { type: 'torus', majorRadius: 0.204, minorRadius: 0.011, majorSegments: 28, minorSegments: 8, pos: [0, 0.482, 0], material: 'cast_iron' },
          { type: 'torus', majorRadius: 0.145, minorRadius: 0.0085, majorSegments: 24, minorSegments: 8, pos: [0, 0.115, 0], material: 'cast_iron' },
          // 3 forged S-curved tripod legs reaching y=0
          ...Array.from({ length: 3 }, (_, i) => {
            const a = (2 * Math.PI * i) / 3 + Math.PI / 6;
            const c = Math.cos(a);
            const s = Math.sin(a);
            return {
              type: 'tube_curve',
              material: 'cast_iron',
              radius: 0.014,
              segments: 8,
              points: [
                [r4(c * 0.155), 0.31, r4(s * 0.155)],
                [r4(c * 0.172), 0.22, r4(s * 0.172)],
                [r4(c * 0.150), 0.115, r4(s * 0.150)],
                [r4(c * 0.175), 0.035, r4(s * 0.175)],
                [r4(c * 0.190), 0.014, r4(s * 0.190)],
              ],
            };
          }),
          // Side drop-ring handles on ±X
          { type: 'torus', majorRadius: 0.034, minorRadius: 0.007, majorSegments: 18, minorSegments: 6, pos: [-0.212, 0.41, 0], rotDeg: [0, 0, 72], material: 'iron' },
          { type: 'torus', majorRadius: 0.034, minorRadius: 0.007, majorSegments: 18, minorSegments: 6, pos: [0.212, 0.41, 0], rotDeg: [0, 0, -72], material: 'iron' },
          // Iron cooking grate bars spanning top opening
          ...[-0.10, -0.05, 0.0, 0.05, 0.10].map((gz) => ({
            type: 'bevel_box',
            size: [r4(2 * Math.sqrt(Math.max(0.01, 0.185 * 0.185 - gz * gz))), 0.009, 0.009],
            bevel: 0.002,
            pos: [0, 0.478, gz],
            material: 'iron',
          })),
          // Glowing ember bed + dark charcoal chunks visible right beneath the grate
          { type: 'cylinder', radius: 0.155, height: 0.055, segments: 18, pos: [0, 0.395, 0], material: 'charcoal' },
          { type: 'sphere', radius: 0.046, segments: 10, rings: 8, pos: [0.0, 0.442, 0.0], scale: [1.3, 0.75, 1.2], material: 'ember' },
          { type: 'sphere', radius: 0.040, segments: 10, rings: 8, pos: [-0.065, 0.436, 0.04], scale: [1.1, 0.7, 1.0], material: 'ember' },
          { type: 'sphere', radius: 0.038, segments: 10, rings: 8, pos: [0.068, 0.434, -0.035], scale: [1.2, 0.65, 1.0], material: 'ember' },
          { type: 'sphere', radius: 0.036, segments: 10, rings: 8, pos: [0.03, 0.438, 0.072], scale: [1.0, 0.65, 1.1], material: 'charcoal' },
          { type: 'sphere', radius: 0.038, segments: 10, rings: 8, pos: [-0.055, 0.432, -0.065], scale: [1.1, 0.7, 0.9], material: 'charcoal' },
        ],
      },
    },
  },
];

function httpRequestOnce(urlStr, { method = 'GET', headers = {}, body = null, timeoutMs = 90000 } = {}) {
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
            text: async () => buf.toString('utf8'),
            json: async () => JSON.parse(buf.toString('utf8')),
            arrayBuffer: async () => buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength),
          });
        });
      }
    );
    req.on('timeout', () => req.destroy(new Error(`HTTP timeout after ${timeoutMs}ms: ${urlStr}`)));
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
      if (attempt < retries) await new Promise((r) => setTimeout(r, 500 * attempt));
    }
  }
  throw lastErr;
}

async function forgeAndVerify(item, { savePreview = true, force = false } = {}) {
  const t0 = Date.now();
  const res = await fetchWithRetry(`${BASE_URL}/forge`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ spec: item.spec, maxTriangles: 4000, force }),
  });
  const wallMs = Date.now() - t0;
  if (!res.ok) {
    throw new Error(`HTTP ${res.status} forging ${item.slug}: ${await res.text()}`);
  }
  const data = await res.json();
  if (!data.ok) {
    throw new Error(`Forge error on ${item.slug}: ${JSON.stringify(data)}`);
  }

  const glbRes = await fetchWithRetry(`${BASE_URL}${data.glbUrl}`);
  if (!glbRes.ok) throw new Error(`HTTP ${glbRes.status} fetching GLB for ${item.slug}`);
  const glbBuf = Buffer.from(await glbRes.arrayBuffer());
  const localSha = sha256Hex(glbBuf);
  if (localSha !== data.glbSha256) {
    throw new Error(`SHA-256 mismatch on ${item.slug}: ${localSha} != ${data.glbSha256}`);
  }
  const check = inspectGlb(glbBuf, { maxTriangles: 4000 });
  if (!check.valid) {
    throw new Error(`inspectGlb failed on ${item.slug}: ${check.errors.join('; ')}`);
  }
  for (let i = 0; i < 3; i++) {
    const dErr = Math.abs(check.boundsM.size[i] - item.spec.dimsM[i]);
    if (dErr > 0.002) {
      throw new Error(`dimsM drift on ${item.slug} axis ${i}: got=${check.boundsM.size[i]}, want=${item.spec.dimsM[i]}`);
    }
    const cErr = Math.abs(check.boundsM.baseCenter[i]);
    if (cErr > 0.002) {
      throw new Error(`baseCenter drift on ${item.slug} axis ${i}: ${check.boundsM.baseCenter[i]}`);
    }
  }
  if (!isGripInBounds(data.gripM, check.boundsM)) {
    throw new Error(`gripM out of bounds on ${item.slug}: ${JSON.stringify(data.gripM)} vs ${JSON.stringify(check.boundsM)}`);
  }

  if (savePreview && data.previewUrl) {
    const pRes = await fetchWithRetry(`${BASE_URL}${data.previewUrl}`);
    if (!pRes.ok) throw new Error(`HTTP ${pRes.status} fetching preview for ${item.slug}`);
    await fs.writeFile(path.join(PREVIEW_DIR, `${item.slug}.png`), Buffer.from(await pRes.arrayBuffer()));
  }

  return { item, data, check, wallMs };
}

async function main() {
  await fs.mkdir(PREVIEW_DIR, { recursive: true });
  console.log(`=== World Forge Tier-2 Open-Ended Stress Test (${BASE_URL}, force=${FORCE}) ===\n`);

  const results = [];
  for (const item of TIER2_OPEN_SPECS) {
    process.stdout.write(`[Tier-2] ${item.slug.padEnd(24)} ... `);
    const r = await forgeAndVerify(item, { savePreview: true, force: FORCE });
    console.log(
      `OK (${r.data.triangles} tris, ${r.check.materialCount} mats, ${(r.data.bytes / 1024).toFixed(1)} KB, ${r.data.ms}ms, cached=${r.data.cached})`
    );
    results.push({
      slug: item.slug,
      label: item.spec.label,
      specHash: r.data.specHash,
      glbSha256: r.data.glbSha256,
      dimsM: item.spec.dimsM,
      boundsM: r.check.boundsM,
      gripM: r.data.gripM,
      triangles: r.data.triangles,
      materialCount: r.check.materialCount,
      bytes: r.data.bytes,
      ms: r.data.ms,
      cached: r.data.cached,
      previewPath: `docs/previews-tier2/${item.slug}.png`,
    });
  }

  // Concurrent burst test: 8 simultaneous requests (4 pairs of duplicates + verify identical sha256)
  console.log('\n[Concurrency] Firing 8 simultaneous POST /forge requests (4 duplicate pairs)...');
  const burstItems = [
    TIER2_OPEN_SPECS[0], TIER2_OPEN_SPECS[3], TIER2_OPEN_SPECS[6], TIER2_OPEN_SPECS[11],
    TIER2_OPEN_SPECS[0], TIER2_OPEN_SPECS[3], TIER2_OPEN_SPECS[6], TIER2_OPEN_SPECS[11],
  ];
  const tB = Date.now();
  const burstRes = await Promise.all(
    burstItems.map((it) => forgeAndVerify(it, { savePreview: false, force: false }))
  );
  for (let i = 0; i < 4; i++) {
    if (burstRes[i].data.glbSha256 !== burstRes[i + 4].data.glbSha256) {
      throw new Error(`Dedup hash mismatch on pair ${i}`);
    }
  }
  console.log(`[Concurrency] 8/8 OK in ${Date.now() - tB}ms with 100% SHA-256 parity.`);

  await fs.writeFile(
    path.join(PREVIEW_DIR, 'manifest-tier2.json'),
    JSON.stringify(results, null, 2),
    'utf8'
  );
  console.log(`\nWrote ${results.length} verified Tier-2 open-ended assets -> ${path.join(PREVIEW_DIR, 'manifest-tier2.json')}`);
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === __filename;
if (isMain) {
  main().catch((err) => {
    console.error(err);
    process.exit(1);
  });
}
