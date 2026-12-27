#!/usr/bin/env node
/**
 * World Forge RTX 5090 Visual & Load Stress Test
 *
 * Phase A: Forges 21 objects (17 differentiated sub-archetypes + 1 wood-only wheel + 3 Tier-2 recipes),
 *          validates every GLB with inspectGlb(), dimsM <= 2mm, baseCenter=(0,0,0), gripM in bounds,
 *          and downloads 512x512 Cycles previews to docs/previews-v2/.
 * Phase B: Concurrency & dedup storm (12 simultaneous POST /forge: 4 duplicate pairs + 4 distinct objects)
 *          + 40 rapid keep-alive GET /assets/:hash.glb fetches verifying 0 UND_ERR_SOCKET / 0 corrupt GLBs.
 */
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { inspectGlb, sha256Hex, isGripInBounds } from '../shared/spec-hash.js';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT = path.resolve(__dirname, '..');
const PREVIEW_DIR = path.join(ROOT, 'docs', 'previews-v2');

const BASE_URL = (process.env.FORGE_URL || 'http://100.67.0.16:4195').replace(/\/+$/, '');
const FORCE = process.argv.includes('--force');

// Helper to build Tier-2 Abacus recipe parts (<= 64 parts)
function buildAbacusParts() {
  const parts = [
    // Stabilizer feet
    { type: 'bevel_box', size: [0.036, 0.022, 0.08], bevel: 0.004, pos: [-0.165, 0.011, 0], material: 'hardwood' },
    { type: 'bevel_box', size: [0.036, 0.022, 0.08], bevel: 0.004, pos: [0.165, 0.011, 0], material: 'hardwood' },
    // Outer frame rails & stiles
    { type: 'bevel_box', size: [0.42, 0.026, 0.036], bevel: 0.005, pos: [0, 0.031, 0], material: 'hardwood' },
    { type: 'bevel_box', size: [0.42, 0.026, 0.036], bevel: 0.005, pos: [0, 0.287, 0], material: 'hardwood' },
    { type: 'bevel_box', size: [0.028, 0.278, 0.036], bevel: 0.005, pos: [-0.196, 0.159, 0], material: 'hardwood' },
    { type: 'bevel_box', size: [0.028, 0.278, 0.036], bevel: 0.005, pos: [0.196, 0.159, 0], material: 'hardwood' },
    // Reckoning divider bar (suanpan beam)
    { type: 'bevel_box', size: [0.39, 0.018, 0.032], bevel: 0.004, pos: [0, 0.205, 0], material: 'wood' },
  ];

  // 6 vertical bamboo/bronze rods + 5 sliding beads per rod (1 heaven + 4 earth = 30 beads)
  const xs = [-0.145, -0.087, -0.029, 0.029, 0.087, 0.145];
  const heavenYs = [0.258, 0.232, 0.258, 0.232, 0.258, 0.232];
  const earthConfigs = [
    [0.062, 0.090, 0.118, 0.172],
    [0.062, 0.090, 0.144, 0.172],
    [0.062, 0.116, 0.144, 0.172],
    [0.062, 0.090, 0.118, 0.146],
    [0.062, 0.090, 0.144, 0.172],
    [0.062, 0.090, 0.118, 0.172],
  ];

  for (let i = 0; i < xs.length; i++) {
    const x = xs[i];
    parts.push({
      type: 'cylinder',
      radius: 0.004,
      height: 0.255,
      segments: 10,
      pos: [x, 0.159, 0],
      material: 'reed',
    });
    // Upper heaven bead
    parts.push({
      type: 'sphere',
      radius: 0.017,
      segments: 12,
      rings: 8,
      pos: [x, heavenYs[i], 0],
      scale: [1.0, 0.68, 1.0],
      material: 'clay',
    });
    // 4 lower earth beads
    for (const by of earthConfigs[i]) {
      parts.push({
        type: 'sphere',
        radius: 0.017,
        segments: 12,
        rings: 8,
        pos: [x, by, 0],
        scale: [1.0, 0.68, 1.0],
        material: 'wood',
      });
    }
  }
  return parts;
}

export const PHASE_A_SPECS = [
  {
    slug: '01-ladder',
    spec: {
      version: 1,
      kind: 'furniture',
      label: 'Mortised oak wooden ladder',
      materials: [
        { name: 'oak wood', role: 'body', massGrams: 5400 },
        { name: 'ash hardwood', role: 'rung', massGrams: 1800 },
        { name: 'hemp cord', role: 'binding', massGrams: 140 },
      ],
      dimsM: [0.48, 2.05, 0.085],
      massGrams: 7340,
      shapeNotes: 'Twin parallel hardwood side rails with 7 evenly spaced mortised rungs and end lashings',
    },
  },
  {
    slug: '02-torch',
    spec: {
      version: 1,
      kind: 'furniture',
      label: 'Wrapped resin-soaked pitch torch',
      materials: [
        { name: 'ash wood', role: 'handle', massGrams: 340 },
        { name: 'pine resin pitch', role: 'head', massGrams: 220 },
        { name: 'leather', role: 'grip', massGrams: 60 },
        { name: 'forged iron', role: 'band', massGrams: 140 },
      ],
      dimsM: [0.115, 0.62, 0.115],
      massGrams: 760,
      shapeNotes: 'Timber torch handle with leather grip, iron ferrule cup, and resin-soaked pitch rag head',
    },
  },
  {
    slug: '03-oil-lamp',
    spec: {
      version: 1,
      kind: 'furniture',
      label: 'Pinched terracotta oil lamp',
      materials: [
        { name: 'terracotta clay', role: 'body', massGrams: 260 },
        { name: 'charred cord', role: 'wick', massGrams: 12 },
      ],
      dimsM: [0.19, 0.088, 0.125],
      massGrams: 272,
      shapeNotes: 'Footed terracotta oil lamp with concave filling bowl, pinched wick spout, charred wick, and loop handle',
    },
  },
  {
    slug: '04-drying-rack',
    spec: {
      version: 1,
      kind: 'furniture',
      label: 'A-frame wooden drying rack',
      materials: [
        { name: 'pine wood', role: 'frame', massGrams: 4800 },
        { name: 'oak hardwood', role: 'pole', massGrams: 2600 },
        { name: 'hemp cord', role: 'binding', massGrams: 220 },
      ],
      dimsM: [1.36, 1.24, 0.68],
      massGrams: 7620,
      shapeNotes: 'Splayed A-frame wooden drying trestles lashed at apex with three horizontal drying crossbars',
    },
  },
  {
    slug: '05-beehive-kiln',
    spec: {
      version: 1,
      kind: 'mortar',
      label: 'Domed clay beehive kiln',
      materials: [
        { name: 'mudbrick clay', role: 'body', massGrams: 68000 },
        { name: 'granite stone', role: 'base', massGrams: 24000 },
        { name: 'charcoal', role: 'firebox', massGrams: 1200 },
      ],
      dimsM: [1.14, 1.38, 1.22],
      massGrams: 93200,
      shapeNotes: 'Domed clay beehive kiln on stone plinth with arched front firebox opening and top chimney flue',
    },
  },
  {
    slug: '06-leather-bellows',
    spec: {
      version: 1,
      kind: 'mortar',
      label: 'Pleated leather hearth bellows',
      materials: [
        { name: 'oak hardwood', role: 'paddle', massGrams: 1150 },
        { name: 'oiled leather', role: 'gusset', massGrams: 460 },
        { name: 'bronze', role: 'nozzle', massGrams: 380 },
      ],
      dimsM: [0.64, 0.26, 0.34],
      massGrams: 1990,
      shapeNotes: 'Twin hinged teardrop hardwood paddles with 3-fold pleated leather accordion gusset and tapered bronze nozzle',
    },
  },
  {
    slug: '07-saddle-quern',
    spec: {
      version: 1,
      kind: 'mortar',
      label: 'Granite saddle quern and hand muller',
      materials: [
        { name: 'granite stone', role: 'body', massGrams: 14500 },
        { name: 'basalt stone', role: 'muller', massGrams: 3200 },
      ],
      dimsM: [0.56, 0.24, 0.36],
      massGrams: 17700,
      shapeNotes: 'Concave lower saddle grinding stone slab with rounded loaf-shaped hand muller rubbing stone',
    },
  },
  {
    slug: '08-fermentation-crock',
    spec: {
      version: 1,
      kind: 'mortar',
      label: 'Glazed stoneware fermentation crock',
      materials: [
        { name: 'glazed stoneware', role: 'body', massGrams: 4200 },
        { name: 'glazed stoneware', role: 'lid', massGrams: 950 },
      ],
      dimsM: [0.35, 0.44, 0.34],
      massGrams: 5150,
      properties: { containerMl: 12000 },
      shapeNotes: 'Broad glazed fermentation crock with water-seal rim gutter, twin ear handles, and fitted domed lid',
    },
  },
  {
    slug: '09-dugout-canoe',
    spec: {
      version: 1,
      kind: 'raft',
      label: 'Hollowed cedar dugout canoe',
      materials: [
        { name: 'cedar hardwood', role: 'hull', massGrams: 42000 },
        { name: 'ash wood', role: 'trim', massGrams: 6400 },
      ],
      dimsM: [2.85, 0.48, 0.78],
      massGrams: 48400,
      properties: { buoyancy: 0.92 },
      shapeNotes: 'Hollowed tapered wooden dugout canoe with rolled gunwales, three thwarts, and carved paddle',
    },
  },
  {
    slug: '10-wooden-sled',
    spec: {
      version: 1,
      kind: 'raft',
      label: 'Curved-runner wooden cargo sled',
      materials: [
        { name: 'ash hardwood', role: 'runner', massGrams: 8200 },
        { name: 'pine wood', role: 'deck', massGrams: 4600 },
        { name: 'hemp rope', role: 'rope', massGrams: 650 },
      ],
      dimsM: [1.46, 0.42, 0.72],
      massGrams: 13450,
      shapeNotes: 'Curved twin wooden ski runners with vertical stanchions, lashed deck cross-slats, and pull rope',
    },
  },
  {
    slug: '11-leather-satchel',
    spec: {
      version: 1,
      kind: 'clothing',
      label: 'Stitched leather shoulder satchel',
      materials: [
        { name: 'leather', role: 'body', massGrams: 540 },
        { name: 'bone', role: 'clasp', massGrams: 28 },
        { name: 'bronze', role: 'ring', massGrams: 45 },
        { name: 'hemp cord', role: 'cord', massGrams: 35 },
      ],
      dimsM: [0.28, 0.36, 0.12],
      massGrams: 648,
      shapeNotes: 'Stitched leather shoulder satchel with fold-over front flap, carved bone toggle clasp, bronze rings, and strap',
    },
  },
  {
    slug: '12-woven-hat',
    spec: {
      version: 1,
      kind: 'clothing',
      label: 'Woven wide-brim straw hat',
      materials: [
        { name: 'woven reed straw', role: 'body', massGrams: 195 },
        { name: 'leather', role: 'band', massGrams: 42 },
      ],
      dimsM: [0.43, 0.19, 0.43],
      massGrams: 237,
      shapeNotes: 'Hand-woven wide-brim conical-domed reed sun hat with braided coil ridges and knotted leather band',
    },
  },
  {
    slug: '13-flint-knife',
    spec: {
      version: 1,
      kind: 'tool',
      label: 'Knapped flint hunting knife',
      materials: [
        { name: 'knapped flint', role: 'blade', massGrams: 135 },
        { name: 'oak hardwood', role: 'handle', massGrams: 110 },
        { name: 'leather', role: 'binding', massGrams: 35 },
      ],
      dimsM: [0.068, 0.28, 0.034],
      massGrams: 280,
      properties: { sharpness: 0.88 },
      shapeNotes: 'Wrapped hardwood hilt with leather guard bolster and double-beveled tapered knapped flint blade',
    },
  },
  {
    slug: '14-wooden-mallet',
    spec: {
      version: 1,
      kind: 'tool',
      label: 'Turned hardwood carpenter mallet',
      materials: [
        { name: 'oak hardwood', role: 'head', massGrams: 820 },
        { name: 'ash wood', role: 'handle', massGrams: 340 },
        { name: 'leather', role: 'grip', massGrams: 45 },
      ],
      dimsM: [0.165, 0.38, 0.095],
      massGrams: 1205,
      shapeNotes: 'Heavy barrel-turned hardwood mallet head wedged perpendicular on tapered oval haft with leather bands (no metal)',
    },
  },
  {
    slug: '15-bone-needle',
    spec: {
      version: 1,
      kind: 'tool',
      label: 'Carved eyed bone sewing needle',
      materials: [
        { name: 'carved bone', role: 'body', massGrams: 14 },
        { name: 'sinew', role: 'thread', massGrams: 4 },
      ],
      dimsM: [0.048, 0.165, 0.036],
      massGrams: 18,
      shapeNotes: 'Polished carved bone sewing needle with pierced eye and trailing sinew thread loop',
    },
  },
  {
    slug: '16-wooden-bucket',
    spec: {
      version: 1,
      kind: 'pot',
      label: 'Coopered oak bucket with iron hoops',
      materials: [
        { name: 'oak wood', role: 'body', massGrams: 1850 },
        { name: 'forged iron', role: 'hoop', massGrams: 640 },
        { name: 'ash hardwood', role: 'grip', massGrams: 90 },
      ],
      dimsM: [0.32, 0.44, 0.32],
      massGrams: 2580,
      properties: { containerMl: 10500 },
      shapeNotes: 'Staved wooden coopered bucket with two iron hoops, ear lugs, arched bail handle, and wooden grip roller',
    },
  },
  {
    slug: '17-woven-sling',
    spec: {
      version: 1,
      kind: 'bow',
      label: 'Woven leather shepherd sling',
      materials: [
        { name: 'leather', role: 'pouch', massGrams: 65 },
        { name: 'hemp cord', role: 'cord', massGrams: 85 },
        { name: 'sinew', role: 'binding', massGrams: 15 },
      ],
      dimsM: [0.46, 0.075, 0.32],
      massGrams: 165,
      shapeNotes: 'Cupped stitched leather cradle pocket with twin braided retention cords, finger loop, and release tassel',
    },
  },
  {
    slug: '18-wood-only-wheel',
    spec: {
      version: 1,
      kind: 'wheel',
      label: 'All-wood 8-spoke cart wheel',
      materials: [
        { name: 'oak hardwood', role: 'body', massGrams: 8400 },
        { name: 'ash wood', role: 'trim', massGrams: 1200 },
      ],
      dimsM: [0.84, 0.84, 0.15],
      massGrams: 9600,
      shapeNotes: '100% wood-only spoked wheel with wooden felloe rim, wooden dowel pegs, and bored wooden hub (no iron or metal)',
    },
  },
  {
    slug: '19-recipe-lantern',
    spec: {
      version: 1,
      kind: 'custom',
      label: 'Wooden lantern with glass panels and handle',
      materials: [
        { name: 'oak hardwood', role: 'body', massGrams: 720 },
        { name: 'glass', role: 'panels', massGrams: 340 },
        { name: 'bronze', role: 'handle', massGrams: 190 },
      ],
      dimsM: [0.22, 0.36, 0.22],
      massGrams: 1250,
      shapeNotes: 'Tier-2 declarative JSON recipe: framed hardwood storm lantern with 4 glass panels, sloped roof hood, ventilator chimney, and arched bail handle',
      recipe: {
        parts: [
          // Stepped wooden base plinth
          { type: 'bevel_box', size: [0.20, 0.026, 0.20], bevel: 0.005, pos: [0, 0.013, 0], material: 'hardwood' },
          { type: 'bevel_box', size: [0.165, 0.018, 0.165], bevel: 0.004, pos: [0, 0.034, 0], material: 'wood' },
          // 4 corner hardwood posts
          { type: 'bevel_box', size: [0.022, 0.19, 0.022], bevel: 0.004, pos: [-0.072, 0.138, -0.072], material: 'hardwood' },
          { type: 'bevel_box', size: [0.022, 0.19, 0.022], bevel: 0.004, pos: [0.072, 0.138, -0.072], material: 'hardwood' },
          { type: 'bevel_box', size: [0.022, 0.19, 0.022], bevel: 0.004, pos: [-0.072, 0.138, 0.072], material: 'hardwood' },
          { type: 'bevel_box', size: [0.022, 0.19, 0.022], bevel: 0.004, pos: [0.072, 0.138, 0.072], material: 'hardwood' },
          // 4 recessed glossy glass window panels
          { type: 'bevel_box', size: [0.126, 0.172, 0.008], bevel: 0.002, pos: [0, 0.138, 0.068], material: 'glass' },
          { type: 'bevel_box', size: [0.126, 0.172, 0.008], bevel: 0.002, pos: [0, 0.138, -0.068], material: 'glass' },
          { type: 'bevel_box', size: [0.008, 0.172, 0.126], bevel: 0.002, pos: [0.068, 0.138, 0], material: 'glass' },
          { type: 'bevel_box', size: [0.008, 0.172, 0.126], bevel: 0.002, pos: [-0.068, 0.138, 0], material: 'glass' },
          // Exterior wooden window cross-mullion bars (horizontal mid-bars)
          { type: 'bevel_box', size: [0.148, 0.011, 0.014], bevel: 0.002, pos: [0, 0.138, 0.074], material: 'wood' },
          { type: 'bevel_box', size: [0.148, 0.011, 0.014], bevel: 0.002, pos: [0, 0.138, -0.074], material: 'wood' },
          { type: 'bevel_box', size: [0.014, 0.011, 0.148], bevel: 0.002, pos: [0.074, 0.138, 0], material: 'wood' },
          { type: 'bevel_box', size: [0.014, 0.011, 0.148], bevel: 0.002, pos: [-0.074, 0.138, 0], material: 'wood' },
          // Upper cornice collar + crisp faceted pyramidal roof hood + bronze chimney cap
          { type: 'bevel_box', size: [0.19, 0.022, 0.19], bevel: 0.004, pos: [0, 0.242, 0], material: 'hardwood' },
          { type: 'cone', radiusBottom: 0.148, radiusTop: 0.044, height: 0.056, segments: 4, pos: [0, 0.281, 0], rotDeg: [0, 45, 0], smooth: false, material: 'bronze' },
          { type: 'cylinder', radius: 0.036, height: 0.028, segments: 18, pos: [0, 0.314, 0], material: 'bronze' },
          { type: 'cone', radiusBottom: 0.052, radiusTop: 0.008, height: 0.022, segments: 18, pos: [0, 0.336, 0], material: 'bronze' },
          // Smoothly arched bronze carrying bail handle (15 points)
          {
            type: 'tube_curve',
            material: 'bronze',
            radius: 0.0065,
            segments: 10,
            points: Array.from({ length: 15 }, (_, k) => {
              const a = (Math.PI * k) / 14;
              return [
                Number((-0.088 * Math.cos(a)).toFixed(4)),
                Number((0.244 + 0.118 * Math.sin(a)).toFixed(4)),
                0,
              ];
            }),
          },
        ],
      },
    },
  },
  {
    slug: '20-recipe-sundial',
    spec: {
      version: 1,
      kind: 'custom',
      label: 'Carved stone sundial with bronze gnomon',
      materials: [
        { name: 'sandstone stone', role: 'body', massGrams: 11200 },
        { name: 'bronze', role: 'gnomon', massGrams: 680 },
      ],
      dimsM: [0.36, 0.26, 0.36],
      massGrams: 11880,
      shapeNotes: 'Tier-2 declarative JSON recipe: stepped carved stone sundial plinth with bronze chapter ring, 12 radial hour studs, and angled triangular gnomon',
      recipe: {
        parts: [
          // Revolved stepped carved stone plinth and dial plate
          {
            type: 'lathe',
            material: 'stone',
            segments: 36,
            profile: [
              [0.0, 0.0],
              [0.18, 0.0],
              [0.18, 0.022],
              [0.155, 0.032],
              [0.135, 0.048],
              [0.132, 0.072],
              [0.172, 0.088],
              [0.18, 0.102],
              [0.176, 0.116],
              [0.0, 0.116],
            ],
          },
          // Bronze outer chapter bezel ring (horizontal flat on dial face)
          { type: 'torus', majorRadius: 0.152, minorRadius: 0.0075, majorSegments: 36, minorSegments: 10, pos: [0, 0.118, 0], material: 'bronze' },
          // Inner compass rose ring (horizontal flat on dial face)
          { type: 'torus', majorRadius: 0.095, minorRadius: 0.0045, majorSegments: 32, minorSegments: 8, pos: [0, 0.118, 0], material: 'bronze' },
          // 12 radial bronze hour-marker bars around the dial face
          {
            type: 'radial_array',
            count: 12,
            axis: 'y',
            radiusOffset: 0.124,
            pos: [0, 0.120, 0],
            material: 'bronze',
            part: {
              type: 'bevel_box',
              size: [0.024, 0.006, 0.007],
              bevel: 0.0015,
              material: 'bronze',
            },
          },
          // Bronze gnomon base footplate
          { type: 'bevel_box', size: [0.026, 0.008, 0.18], bevel: 0.002, pos: [0, 0.120, 0], material: 'bronze' },
          // Sloped bronze gnomon shadow-casting style bar (42 deg angle)
          { type: 'bevel_box', size: [0.011, 0.016, 0.195], bevel: 0.0025, pos: [0, 0.190, 0.01], rotDeg: [42, 0, 0], material: 'bronze' },
          // Vertical rear gnomon brace pillar
          { type: 'bevel_box', size: [0.011, 0.132, 0.016], bevel: 0.0025, pos: [0, 0.186, -0.068], material: 'bronze' },
          // Curved decorative scroll strut inside gnomon triangle
          {
            type: 'tube_curve',
            material: 'bronze',
            radius: 0.0048,
            segments: 8,
            points: [
              [0, 0.124, 0.015],
              [0, 0.155, -0.008],
              [0, 0.172, -0.042],
              [0, 0.162, -0.064],
            ],
          },
        ],
      },
    },
  },
  {
    slug: '21-recipe-abacus',
    spec: {
      version: 1,
      kind: 'custom',
      label: 'Wooden suanpan abacus with sliding beads',
      materials: [
        { name: 'walnut hardwood', role: 'frame', massGrams: 540 },
        { name: 'bamboo reed', role: 'rods', massGrams: 95 },
        { name: 'terracotta clay', role: 'beads', massGrams: 310 },
      ],
      dimsM: [0.42, 0.30, 0.08],
      massGrams: 945,
      shapeNotes: 'Tier-2 declarative JSON recipe: standing wooden abacus frame with reckoning divider bar, 6 vertical rods, and 30 sliding beads',
      recipe: {
        parts: buildAbacusParts(),
      },
    },
  },
];

// Additional 4 distinct sub-archetypes + 4 duplicate pairs for Phase B concurrency storm
const PHASE_B_EXTRA_SPECS = [
  {
    slug: 'b1-moccasin',
    spec: {
      version: 1,
      kind: 'clothing',
      label: 'Stitched buckskin hide moccasins',
      materials: [
        { name: 'buckskin leather', role: 'body', massGrams: 410 },
        { name: 'sinew', role: 'lace', massGrams: 25 },
      ],
      dimsM: [0.26, 0.15, 0.28],
      massGrams: 435,
      shapeNotes: 'Pair of stitched hide moccasins with raised toe apron piping, folded ankle cuff, and rawhide laces',
    },
  },
  {
    slug: 'b2-frame-saw',
    spec: {
      version: 1,
      kind: 'tool',
      label: 'Wooden frame bow saw',
      materials: [
        { name: 'oak hardwood', role: 'frame', massGrams: 620 },
        { name: 'forged iron', role: 'blade', massGrams: 240 },
        { name: 'hemp cord', role: 'cord', massGrams: 45 },
      ],
      dimsM: [0.64, 0.35, 0.055],
      massGrams: 905,
      shapeNotes: 'Wooden frame bow saw with upright cheeks, tensioned cord windlass toggle, and serrated iron blade',
    },
  },
  {
    slug: 'b3-clay-jug',
    spec: {
      version: 1,
      kind: 'pot',
      label: 'Spouted terracotta water jug',
      materials: [
        { name: 'terracotta clay', role: 'body', massGrams: 1650 },
      ],
      dimsM: [0.26, 0.38, 0.24],
      massGrams: 1650,
      properties: { containerMl: 2800 },
      shapeNotes: 'Narrow-necked terracotta pitcher jug with pinched pouring spout and single curved loop handle',
    },
  },
  {
    slug: 'b4-atlatl',
    spec: {
      version: 1,
      kind: 'bow',
      label: 'Hooked wooden atlatl spear-thrower',
      materials: [
        { name: 'ash hardwood', role: 'body', massGrams: 320 },
        { name: 'carved bone', role: 'spur', massGrams: 22 },
        { name: 'leather', role: 'grip', massGrams: 48 },
        { name: 'slate stone', role: 'weight', massGrams: 95 },
      ],
      dimsM: [0.58, 0.11, 0.075],
      massGrams: 485,
      shapeNotes: 'Hooked wooden spear-thrower shaft with carved bone spur, leather finger loops, and stone counterweight',
    },
  },
];

const PHASE_B_DUP_SPECS = [
  {
    slug: 'b5-fishhook',
    spec: {
      version: 1,
      kind: 'tool',
      label: 'Carved bone barbed fishhook',
      materials: [
        { name: 'carved bone', role: 'body', massGrams: 12 },
        { name: 'sinew', role: 'line', massGrams: 3 },
      ],
      dimsM: [0.045, 0.085, 0.02],
      massGrams: 15,
      shapeNotes: 'Curved carved bone fishhook with top tying eye, sinew snell wrap, and sharp inner barb',
    },
  },
  {
    slug: 'b6-wood-stool',
    spec: {
      version: 1,
      kind: 'furniture',
      label: 'Turned four-legged wooden stool',
      materials: [
        { name: 'oak wood', role: 'body', massGrams: 3600 },
      ],
      dimsM: [0.38, 0.48, 0.38],
      massGrams: 3600,
      shapeNotes: 'Round thick wooden stool with four splayed turned legs and circular stretcher ring',
    },
  },
  {
    slug: 'b7-rope-bucket',
    spec: {
      version: 1,
      kind: 'pot',
      label: 'Wood-and-rope staved water pail',
      materials: [
        { name: 'cedar wood', role: 'body', massGrams: 1500 },
        { name: 'hemp rope', role: 'hoop', massGrams: 260 },
      ],
      dimsM: [0.30, 0.42, 0.30],
      massGrams: 1760,
      shapeNotes: 'Staved wooden pail bound with hemp rope hoops and rope bail handle (no metal)',
    },
  },
  {
    slug: 'b8-clay-bowl',
    spec: {
      version: 1,
      kind: 'pot',
      label: 'Wide fired clay mixing bowl',
      materials: [
        { name: 'terracotta clay', role: 'body', massGrams: 1120 },
      ],
      dimsM: [0.32, 0.14, 0.32],
      massGrams: 1120,
      properties: { containerMl: 3400 },
      shapeNotes: 'Wide hollow fired terracotta bowl with rolled lip and zero handles',
    },
  },
];

function pct(values, p) {
  if (!values.length) return 0;
  const s = [...values].sort((a, b) => a - b);
  const idx = Math.min(s.length - 1, Math.max(0, Math.ceil((p / 100) * s.length) - 1));
  return Math.round(s[idx]);
}

let transportRetries = 0;

async function fetchWithRetry(url, init = {}, retries = 4) {
  let lastErr;
  for (let attempt = 1; attempt <= retries; attempt++) {
    try {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 90_000);
      try {
        return await fetch(url, { ...init, signal: controller.signal });
      } finally {
        clearTimeout(timer);
      }
    } catch (err) {
      lastErr = err;
      if (attempt < retries) {
        transportRetries++;
        await new Promise((r) => setTimeout(r, 500 * attempt));
      }
    }
  }
  throw lastErr;
}

async function forgeAndVerify(item, { savePreview = false, force = false } = {}) {
  const t0 = Date.now();
  const res = await fetchWithRetry(`${BASE_URL}/forge`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ spec: item.spec, maxTriangles: 4000, force }),
  });
  const wallMs = Date.now() - t0;
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(`HTTP ${res.status} forging ${item.slug}: ${txt}`);
  }
  const data = await res.json();
  if (!data.ok) {
    throw new Error(`Forge error on ${item.slug}: ${JSON.stringify(data)}`);
  }

  // Fetch GLB and run strict pure-Node verification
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
    const pBuf = Buffer.from(await pRes.arrayBuffer());
    await fs.writeFile(path.join(PREVIEW_DIR, `${item.slug}.png`), pBuf);
  }

  return { item, data, check, wallMs };
}

async function main() {
  await fs.mkdir(PREVIEW_DIR, { recursive: true });
  console.log(`=== World Forge Stress Test against ${BASE_URL} (force=${FORCE}) ===\n`);

  // Phase A: 21 distinct sub-archetypes + wood-only wheel + 3 Tier-2 recipes
  const phaseAResults = [];
  const freshMs = [];
  for (const item of PHASE_A_SPECS) {
    process.stdout.write(`[Phase A] ${item.slug} (${item.spec.label}) ... `);
    const r = await forgeAndVerify(item, { savePreview: true, force: FORCE });
    if (!r.data.cached) freshMs.push(r.data.ms);
    console.log(
      `OK (${r.data.triangles} tris, ${(r.data.bytes / 1024).toFixed(1)} KB, ${r.data.ms}ms, wall=${r.wallMs}ms, cached=${r.data.cached}, arch=${r.data.archetype})`
    );
    phaseAResults.push({
      slug: item.slug,
      kind: item.spec.kind,
      label: item.spec.label,
      archetype: r.data.archetype,
      generator: r.data.generator,
      specHash: r.data.specHash,
      glbSha256: r.data.glbSha256,
      dimsM: item.spec.dimsM,
      boundsM: r.check.boundsM,
      gripM: r.data.gripM,
      triangles: r.data.triangles,
      bytes: r.data.bytes,
      ms: r.data.ms,
      cached: r.data.cached,
      previewPath: `docs/previews-v2/${item.slug}.png`,
    });
  }

  await fs.writeFile(
    path.join(PREVIEW_DIR, 'manifest-v2.json'),
    JSON.stringify(phaseAResults, null, 2),
    'utf8'
  );

  // Phase B.1: Concurrency & Dedup Storm (12 simultaneous requests: 4 duplicate pairs + 4 distinct objects)
  console.log('\n[Phase B.1] Firing 12 simultaneous POST /forge requests (4 duplicate pairs + 4 distinct objects)...');
  const stormItems = [
    ...PHASE_B_DUP_SPECS,
    ...PHASE_B_DUP_SPECS, // 4 duplicate pairs = 8 requests
    ...PHASE_B_EXTRA_SPECS, // 4 distinct objects = 4 requests
  ];
  const tStorm = Date.now();
  const stormResults = await Promise.all(
    stormItems.map((item) => forgeAndVerify(item, { savePreview: false, force: false }))
  );
  const stormTotalMs = Date.now() - tStorm;
  for (const r of stormResults) {
    if (!r.data.cached) freshMs.push(r.data.ms);
  }
  // Verify each duplicate pair got identical specHash & glbSha256
  for (let i = 0; i < PHASE_B_DUP_SPECS.length; i++) {
    const a = stormResults[i].data;
    const b = stormResults[i + PHASE_B_DUP_SPECS.length].data;
    if (a.specHash !== b.specHash || a.glbSha256 !== b.glbSha256) {
      throw new Error(`Dedup mismatch for ${PHASE_B_DUP_SPECS[i].slug}`);
    }
  }
  console.log(`[Phase B.1] PASS: 12/12 concurrent requests HTTP 200, 100% SHA-256 & inspectGlb valid in ${stormTotalMs}ms`);

  // Phase B.2: 40 rapid cached GLB fetches over pooled keep-alive HTTP (4 concurrent batches of 10)
  console.log('\n[Phase B.2] Firing 40 rapid cached GET /assets/:hash.glb fetches...');
  const fetchTargets = [...phaseAResults, ...stormResults.map((r) => r.data)];
  const cacheFetchMs = [];
  const tFetchAll = Date.now();
  for (let batch = 0; batch < 4; batch++) {
    await Promise.all(
      Array.from({ length: 10 }, async (_, j) => {
        const idx = batch * 10 + j;
        const target = fetchTargets[idx % fetchTargets.length];
        const t0 = Date.now();
        const res = await fetchWithRetry(`${BASE_URL}/assets/${target.specHash}.glb`);
        if (res.status !== 200) throw new Error(`Cached fetch #${idx} returned HTTP ${res.status}`);
        const buf = Buffer.from(await res.arrayBuffer());
        const dt = Date.now() - t0;
        cacheFetchMs.push(dt);
        const cl = Number(res.headers.get('content-length'));
        if (cl !== buf.byteLength) throw new Error(`Content-Length mismatch on fetch #${idx}: ${cl} != ${buf.byteLength}`);
        if (sha256Hex(buf) !== target.glbSha256) throw new Error(`SHA-256 mismatch on cached fetch #${idx}`);
        if (!inspectGlb(buf, { maxTriangles: 4000 }).valid) throw new Error(`inspectGlb failed on cached fetch #${idx}`);
      })
    );
  }
  console.log(
    `[Phase B.2] PASS: 40/40 rapid cached fetches HTTP 200 (retries=${transportRetries}, p50=${pct(cacheFetchMs, 50)}ms, p95=${pct(cacheFetchMs, 95)}ms, total=${Date.now() - tFetchAll}ms)`
  );

  // Also test 10 rapid cached POST /forge cache hits
  const cacheHitMs = [];
  for (let i = 0; i < 10; i++) {
    const item = PHASE_A_SPECS[i];
    const t0 = Date.now();
    const res = await fetchWithRetry(`${BASE_URL}/forge`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ spec: item.spec, maxTriangles: 4000 }),
    });
    const data = await res.json();
    cacheHitMs.push(Date.now() - t0);
    if (!res.ok || !data.cached) throw new Error(`Expected cache hit for ${item.slug}`);
  }
  console.log(
    `[Phase B.3] PASS: 10/10 POST /forge cache hits (p50=${pct(cacheHitMs, 50)}ms, p95=${pct(cacheHitMs, 95)}ms)`
  );

  // Health & Metrics check
  const [hRes, mRes] = await Promise.all([fetchWithRetry(`${BASE_URL}/health`), fetchWithRetry(`${BASE_URL}/metrics`)]);
  const health = await hRes.json();
  const metrics = await mRes.json();

  console.log('\n=== SUMMARY ===');
  console.log(`Fresh forge samples: ${freshMs.length} (p50=${pct(freshMs, 50)}ms, p95=${pct(freshMs, 95)}ms, max=${pct(freshMs, 100)}ms)`);
  console.log(`Cache hit /forge latency: p50=${pct(cacheHitMs, 50)}ms, p95=${pct(cacheHitMs, 95)}ms`);
  console.log(`Cached GET .glb latency: p50=${pct(cacheFetchMs, 50)}ms, p95=${pct(cacheFetchMs, 95)}ms`);
  console.log(`Transport retries across entire run: ${transportRetries}`);
  console.log('Health:', JSON.stringify(health));
  console.log('Metrics:', JSON.stringify(metrics, null, 2));
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === __filename;
if (isMain) {
  main().catch((err) => {
    console.error('\nSTRESS TEST FAILED:', err);
    process.exit(1);
  });
}
