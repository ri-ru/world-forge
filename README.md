# World Forge (`ri-ru/world-forge`)

Shared RTX 5090 Pause-and-Compile 3D Asset Forge for **First Light** and **City Light**.

Turns normalized JSON object specs (or open-ended declarative 3D JSON recipes) into deterministic, static, self-contained **glTF 2.0 (`.glb`)** meshes plus `512×512` Cycles OptiX studio previews using headless **Blender 5.2.5** on `winpc:4195`.

## Contract

- **Units & orientation:** SI meters, **Y-up**, `X` width, `Y` height, `Z` depth, base center strictly at `(0, 0, 0)` (`min Y = 0`, centered on `X` and `Z`).
- **Static self-contained `.glb`:** 0 external URIs, 0 scripts, 0 animations, 0 Draco/Meshopt compression. Every exported `.glb` passes the pure-Node `inspectGlb()` hard gate before being cached or served.
- **Immutable identity:** `specHash = sha256(canonicalize(normalizeSpec(spec)))` and `glbSha256 = sha256(rawGlbBytes)`.
- **Triangle budget:** automatically decimated to `<= maxTriangles` (default `4000`, accepts `500..12000`).
- **Safety filter:** rejects biological-weapon, pathogen, and illicit medical/chemical synthesis specs cleanly with HTTP `400` and `{ valid: false, reason }`.

## Architecture

- `shared/spec-hash.js` — Zero-dependency pure ESM canonical serializer, spec validator/normalizer, safety filter, `specHash()`, and binary glTF 2.0 `inspectGlb()` verifier.
- `blender/forge_mesh.py` — Headless Blender 5.2.5 mesh forge & RTX 5090 OptiX studio preview renderer:
  - **Tier 1 (14 handcrafted parametric archetypes):** `cordage`, `bow`, `arrow`, `pot`, `basket`, `trap`, `raft`, `clothing`, `wheel`, `spindle`, `mat`/`braided_mat`, `tool`, `furniture`, `mortar` (plus keyword & physical-property fallback inference).
  - **Tier 2 (declarative 3D JSON recipe interpreter):** safe, eval-free `spec.recipe.parts` supporting `box`, `bevel_box`, `cylinder`, `cone`, `sphere`, `torus`, `lathe`, `tube_curve`, `helix`, `radial_array`, and `boolean_diff`.
  - **PBR Vertex-Color Baking:** procedural wood grain, bark, woven reed/fiber, kiln-mottled clay, knapped flint, forged iron, leather, and pleated cloth baked into `COLOR_0` + Principled BSDF metallic/roughness for rich zero-texture Three.js rendering.
- `server.mjs` — Node HTTP server (`HOST=0.0.0.0`, `PORT=4195`), disk cache (`cache/<specHash>/`), serialized Blender job queue (max 2 concurrent), CORS enabled.
- `public/index.html` — Interactive Three.js **World Forge 3D Showcase & Live Forger**.

## HTTP API

| Method & Path | Description |
|---|---|
| `GET /health` | Server health, Blender path, active RTX 5090 device, queue stats, cached asset count |
| `GET /metrics` | Live uptime, request/hit/miss/forge/error counters, in-flight & queued counts, latency percentiles (`p50`/`p95`/`max`), and cache byte size |
| `POST /forge` | Body `{ spec, maxTriangles?, force? }` (or flat spec fields) → `{ specHash, glbSha256, triangles, boundsM, gripM, bytes, ms, generator, glbUrl, previewUrl, cached }` |
| `GET /assets/:hash.glb` | Immutable binary glTF 2.0 mesh (`model/gltf-binary`) |
| `GET /previews/:hash.png` | `512×512` Cycles OptiX studio preview PNG |
| `GET /catalog` | Lists all cached forged assets |
| `GET /` | Interactive Three.js 3D showcase & live forger UI |

## Usage

```bash
# Run unit tests
npm test

# Start forge server locally (or on winpc with RTX 5090)
node server.mjs

# Forge & verify the 12 showcase assets against winpc:4195
FORGE_URL=http://100.67.0.16:4195 node scripts/showcase-forge.mjs
```

## What was done

- **2026-12-26:** Built `world-forge` (`shared/spec-hash.js`, `blender/forge_mesh.py` with 14 Tier-1 archetypes including `spindle` and `braided_mat` + Tier-2 declarative JSON recipe interpreter, `server.mjs`, interactive Three.js showcase `public/index.html`, unit tests), deployed `WorldForge5090` on `winpc:4195` with RTX 5090 OptiX rendering, and visually verified all 12 showcase previews and GLBs.
- **2026-12-27:** Differentiated 20+ handcrafted sub-archetypes (ladder, torch, oil lamp, drying rack, beehive kiln, bellows, saddle quern, fermentation crock, dugout canoe, sled, satchel, straw hat, moccasins, knife, mallet, bone needle, fishhook, bow saw, bucket, jug, sling, atlatl) with material-aware metal gating (incl. 100% wood-only wheel), hardened `server.mjs` with atomic temp→rename cache commits, startup `.tmp-*` cleanup, full cache-hit geometry gate + `cache/.legacy/` archiving, buffered keep-alive binary serving, and `GET /metrics`, added `tests/forge.test.js` + `tools/stress-test.mjs` + preset gallery in `public/index.html`, and visually verified all 21 new RTX 5090 previews + 72/72 `first-light` catalog audit.
- **2026-12-27 (Tier-2 Open-Ended Hardening):** Fixed `bmesh.ops.bevel(profile=0.5)` (convex fillets instead of concave cove corners), `radial_array` axis-X `radiusOffset`, Blender 5.2.5 `boolean_diff` solver fallback (`EXACT -> MANIFOLD -> FLOAT`) with automatic rollback & multi-object target joining, primitive input sanitization (zero/negative dims, `segments < 3`, degenerate lathes/tubes, helix step caps), Catmull-Rom smoothing for coarse Tier-2 `tube_curve` polylines, crisp normals (`WeightedNormal` / `EdgeSplit`), expanded 44-material PBR palette (copper, brass, gold, silver, cast iron, porcelain, cobalt/celadon ceramic, translucent glass, water, marble, cork, ebony, parchment, charcoal, glowing ember, dyed silks/cloths), and hardened `server.mjs` (fast `/health` count, Windows `taskkill /T` timeout cleanup, transient Blender retry). Added `tools/tier2-open-ended-test.mjs` and visually verified all 12 arbitrary Tier-2 inventions (`docs/previews-tier2/`).
