#!/usr/bin/env python3
"""
World Forge — Headless Blender 5.2.5 3D Asset Forge
Produces static, self-contained glTF 2.0 (.glb) assets + 512x512 RTX 5090 Cycles studio previews.

Usage:
  blender --background --factory-startup --python-exit-code 1 \
    --python blender/forge_mesh.py -- <spec.json> <out.glb> <out_preview.png> <out_meta.json> [max_triangles]
"""

import json
import math
import os
import random
import re
import sys
import time

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

# ---------------------------------------------------------------------------
# Material Palette & Procedural Vertex Color Styling
# ---------------------------------------------------------------------------

MATERIAL_PRESETS = {
    'wood':          {'rgb': (0.48, 0.30, 0.16), 'rgb2': (0.31, 0.18, 0.09), 'rough': 0.72, 'metal': 0.00, 'pattern': 'wood'},
    'hardwood':      {'rgb': (0.40, 0.23, 0.12), 'rgb2': (0.24, 0.13, 0.06), 'rough': 0.66, 'metal': 0.00, 'pattern': 'wood'},
    'ebony':         {'rgb': (0.17, 0.12, 0.09), 'rgb2': (0.09, 0.06, 0.05), 'rough': 0.54, 'metal': 0.00, 'pattern': 'wood'},
    'cork':          {'rgb': (0.64, 0.47, 0.29), 'rgb2': (0.47, 0.32, 0.18), 'rough': 0.86, 'metal': 0.00, 'pattern': 'bark'},
    'endgrain':      {'rgb': (0.68, 0.51, 0.32), 'rgb2': (0.50, 0.35, 0.19), 'rough': 0.78, 'metal': 0.00, 'pattern': 'rings'},
    'bark':          {'rgb': (0.27, 0.19, 0.12), 'rgb2': (0.16, 0.11, 0.07), 'rough': 0.88, 'metal': 0.00, 'pattern': 'bark'},
    'reed':          {'rgb': (0.71, 0.57, 0.31), 'rgb2': (0.53, 0.40, 0.19), 'rough': 0.68, 'metal': 0.00, 'pattern': 'fiber'},
    'grass':         {'rgb': (0.68, 0.56, 0.32), 'rgb2': (0.49, 0.39, 0.20), 'rough': 0.84, 'metal': 0.00, 'pattern': 'fiber'},
    'cord':          {'rgb': (0.64, 0.51, 0.30), 'rgb2': (0.43, 0.33, 0.17), 'rough': 0.86, 'metal': 0.00, 'pattern': 'fiber'},
    'sinew':         {'rgb': (0.58, 0.44, 0.28), 'rgb2': (0.39, 0.27, 0.15), 'rough': 0.74, 'metal': 0.00, 'pattern': 'fiber'},
    'clay':          {'rgb': (0.67, 0.32, 0.19), 'rgb2': (0.47, 0.20, 0.11), 'rough': 0.68, 'metal': 0.00, 'pattern': 'clay'},
    'stone':         {'rgb': (0.44, 0.44, 0.43), 'rgb2': (0.28, 0.28, 0.27), 'rough': 0.82, 'metal': 0.00, 'pattern': 'stone'},
    'marble':        {'rgb': (0.86, 0.84, 0.80), 'rgb2': (0.68, 0.66, 0.63), 'rough': 0.34, 'metal': 0.00, 'pattern': 'stone', 'coat': 0.30},
    'flint':         {'rgb': (0.27, 0.30, 0.34), 'rgb2': (0.16, 0.18, 0.22), 'rough': 0.46, 'metal': 0.04, 'pattern': 'stone'},
    'iron':          {'rgb': (0.26, 0.28, 0.30), 'rgb2': (0.16, 0.17, 0.19), 'rough': 0.38, 'metal': 0.86, 'pattern': 'metal'},
    'cast_iron':     {'rgb': (0.16, 0.17, 0.18), 'rgb2': (0.09, 0.10, 0.11), 'rough': 0.56, 'metal': 0.78, 'pattern': 'metal'},
    'silver':        {'rgb': (0.78, 0.80, 0.82), 'rgb2': (0.58, 0.61, 0.64), 'rough': 0.24, 'metal': 0.92, 'pattern': 'metal'},
    'bronze':        {'rgb': (0.58, 0.42, 0.20), 'rgb2': (0.38, 0.26, 0.11), 'rough': 0.34, 'metal': 0.84, 'pattern': 'metal'},
    'brass':         {'rgb': (0.82, 0.66, 0.28), 'rgb2': (0.60, 0.45, 0.16), 'rough': 0.26, 'metal': 0.90, 'pattern': 'metal'},
    'copper':        {'rgb': (0.80, 0.43, 0.25), 'rgb2': (0.56, 0.26, 0.14), 'rough': 0.28, 'metal': 0.90, 'pattern': 'metal'},
    'gold':          {'rgb': (0.92, 0.75, 0.26), 'rgb2': (0.72, 0.54, 0.14), 'rough': 0.22, 'metal': 0.94, 'pattern': 'metal'},
    'leather':       {'rgb': (0.38, 0.21, 0.11), 'rgb2': (0.23, 0.12, 0.06), 'rough': 0.64, 'metal': 0.00, 'pattern': 'leather'},
    'rubber':        {'rgb': (0.14, 0.14, 0.15), 'rgb2': (0.08, 0.08, 0.09), 'rough': 0.78, 'metal': 0.00, 'pattern': 'leather'},
    'cloth':         {'rgb': (0.36, 0.40, 0.33), 'rgb2': (0.24, 0.27, 0.22), 'rough': 0.90, 'metal': 0.00, 'pattern': 'cloth'},
    'cloth_red':     {'rgb': (0.66, 0.16, 0.15), 'rgb2': (0.44, 0.09, 0.09), 'rough': 0.74, 'metal': 0.00, 'pattern': 'cloth'},
    'cloth_blue':    {'rgb': (0.20, 0.30, 0.50), 'rgb2': (0.12, 0.19, 0.34), 'rough': 0.78, 'metal': 0.00, 'pattern': 'cloth'},
    'cloth_green':   {'rgb': (0.22, 0.40, 0.26), 'rgb2': (0.14, 0.27, 0.17), 'rough': 0.82, 'metal': 0.00, 'pattern': 'cloth'},
    'cloth_ochre':   {'rgb': (0.76, 0.58, 0.20), 'rgb2': (0.56, 0.40, 0.12), 'rough': 0.80, 'metal': 0.00, 'pattern': 'cloth'},
    'cloth_dark':    {'rgb': (0.18, 0.18, 0.20), 'rgb2': (0.10, 0.10, 0.12), 'rough': 0.86, 'metal': 0.00, 'pattern': 'cloth'},
    'cloth_white':   {'rgb': (0.84, 0.81, 0.75), 'rgb2': (0.70, 0.67, 0.61), 'rough': 0.84, 'metal': 0.00, 'pattern': 'cloth'},
    'linen':         {'rgb': (0.68, 0.62, 0.52), 'rgb2': (0.52, 0.46, 0.37), 'rough': 0.88, 'metal': 0.00, 'pattern': 'cloth'},
    'paper':         {'rgb': (0.86, 0.79, 0.65), 'rgb2': (0.74, 0.66, 0.52), 'rough': 0.80, 'metal': 0.00, 'pattern': 'cloth'},
    'feather':       {'rgb': (0.78, 0.73, 0.63), 'rgb2': (0.52, 0.47, 0.38), 'rough': 0.76, 'metal': 0.00, 'pattern': 'fiber'},
    'resin':         {'rgb': (0.16, 0.12, 0.09), 'rgb2': (0.08, 0.06, 0.05), 'rough': 0.42, 'metal': 0.00, 'pattern': 'stone'},
    'wax':           {'rgb': (0.82, 0.65, 0.28), 'rgb2': (0.64, 0.46, 0.16), 'rough': 0.44, 'metal': 0.00, 'pattern': 'stone'},
    'charcoal':      {'rgb': (0.11, 0.10, 0.10), 'rgb2': (0.05, 0.05, 0.05), 'rough': 0.94, 'metal': 0.00, 'pattern': 'stone'},
    'ember':         {'rgb': (0.88, 0.26, 0.06), 'rgb2': (0.22, 0.07, 0.04), 'rough': 0.82, 'metal': 0.00, 'pattern': 'stone', 'emission': (0.95, 0.28, 0.04), 'emission_strength': 1.5},
    'bone':          {'rgb': (0.85, 0.80, 0.69), 'rgb2': (0.67, 0.60, 0.48), 'rough': 0.42, 'metal': 0.00, 'pattern': 'stone'},
    'glass':         {'rgb': (0.76, 0.88, 0.90), 'rgb2': (0.56, 0.72, 0.76), 'rough': 0.05, 'metal': 0.02, 'pattern': 'metal', 'alpha': 0.22, 'coat': 1.00, 'ior': 1.50},
    'water':         {'rgb': (0.26, 0.58, 0.68), 'rgb2': (0.14, 0.38, 0.48), 'rough': 0.06, 'metal': 0.02, 'pattern': 'metal', 'alpha': 0.72, 'coat': 0.85, 'ior': 1.33},
    'glaze':         {'rgb': (0.54, 0.39, 0.22), 'rgb2': (0.34, 0.22, 0.12), 'rough': 0.26, 'metal': 0.02, 'pattern': 'clay', 'coat': 0.55},
    'porcelain':     {'rgb': (0.91, 0.89, 0.85), 'rgb2': (0.81, 0.79, 0.74), 'rough': 0.16, 'metal': 0.00, 'pattern': 'clay', 'coat': 0.60},
    'ceramic_blue':  {'rgb': (0.28, 0.48, 0.64), 'rgb2': (0.18, 0.34, 0.49), 'rough': 0.20, 'metal': 0.00, 'pattern': 'clay', 'coat': 0.58},
    'ceramic_green': {'rgb': (0.44, 0.62, 0.52), 'rgb2': (0.30, 0.46, 0.37), 'rough': 0.20, 'metal': 0.00, 'pattern': 'clay', 'coat': 0.58},
}


def resolve_material_preset(name_hint: str) -> str:
    s = (name_hint or '').strip().lower()
    if s in MATERIAL_PRESETS:
        return s
    if any(k in s for k in ('ember', 'glowing coal', 'hot coal', 'burning coal')):
        return 'ember'
    if any(k in s for k in ('water', 'liquid', 'aqua')):
        return 'water'
    if any(k in s for k in ('glass', 'crystal', 'mica', 'pane', 'lens')):
        return 'glass'
    if any(k in s for k in ('bone', 'ivory', 'antler', 'horn', 'tusk')):
        return 'bone'
    if any(k in s for k in ('porcelain', 'china', 'white ceramic', 'ivory ceramic', 'cream ceramic')):
        return 'porcelain'
    if any(k in s for k in ('blue ceramic', 'cobalt', 'delft', 'ceramic_blue')):
        return 'ceramic_blue'
    if any(k in s for k in ('celadon', 'jade', 'green ceramic', 'ceramic_green')):
        return 'ceramic_green'
    if any(k in s for k in ('glaze', 'glazed', 'stoneware')):
        return 'glaze'
    if any(k in s for k in ('flint', 'obsidian', 'chert')):
        return 'flint'
    if any(k in s for k in ('cast iron', 'cast_iron', 'stove iron', 'wrought iron', 'black iron')):
        return 'cast_iron'
    if any(k in s for k in ('copper',)):
        return 'copper'
    if any(k in s for k in ('brass',)):
        return 'brass'
    if any(k in s for k in ('gold', 'gilt', 'gilded')):
        return 'gold'
    if any(k in s for k in ('bronze',)):
        return 'bronze'
    if any(k in s for k in ('iron', 'steel', 'metal', 'forged')):
        return 'iron'
    if any(k in s for k in ('silver', 'chrome', 'aluminum', 'aluminium', 'pewter', 'tin', 'nickel', 'stainless', 'wire')):
        return 'silver'
    if any(k in s for k in ('clay', 'terracotta', 'ceramic', 'pottery', 'earthenware', 'mudbrick', 'adobe', 'brick')):
        return 'clay'
    if any(k in s for k in ('marble', 'alabaster', 'plaster', 'limestone', 'chalk')):
        return 'marble'
    if any(k in s for k in ('stone', 'granite', 'basalt', 'slate', 'rock', 'pebble', 'sandstone')):
        return 'stone'
    if any(k in s for k in ('rubber', 'vulcanized')):
        return 'rubber'
    if any(k in s for k in ('leather', 'hide', 'rawhide', 'suede', 'buckskin')):
        return 'leather'
    if any(k in s for k in ('cork',)):
        return 'cork'
    if any(k in s for k in ('ebony', 'charred wood', 'dark wood', 'black wood')):
        return 'ebony'
    if any(k in s for k in ('bark',)):
        return 'bark'
    if any(k in s for k in ('reed', 'bamboo', 'cane', 'wicker', 'willow')):
        return 'reed'
    if any(k in s for k in ('grass', 'straw', 'hay')):
        return 'grass'
    if any(k in s for k in ('oilpaper', 'parchment', 'vellum', 'paper', 'scroll')):
        return 'paper'
    # Color-qualified fabrics/silks/cloth before generic cloth/linen
    if any(k in s for k in ('cloth', 'silk', 'satin', 'velvet', 'fabric', 'wool', 'canvas', 'linen', 'cotton', 'felt', 'sail', 'parasol', 'umbrella')):
        if any(c in s for c in ('red', 'crimson', 'scarlet', 'burgundy', 'maroon', 'ruby')):
            return 'cloth_red'
        if any(c in s for c in ('blue', 'indigo', 'navy', 'cobalt', 'azure')):
            return 'cloth_blue'
        if any(c in s for c in ('green', 'emerald', 'forest', 'sage', 'olive')):
            return 'cloth_green'
        if any(c in s for c in ('yellow', 'ochre', 'saffron', 'mustard', 'gold')):
            return 'cloth_ochre'
        if any(c in s for c in ('black', 'dark', 'charcoal')):
            return 'cloth_dark'
        if any(c in s for c in ('white', 'cream', 'ivory')):
            return 'cloth_white'
    if any(k in s for k in ('linen', 'canvas', 'cotton')):
        return 'linen'
    if any(k in s for k in ('cloth', 'wool', 'fabric', 'woven', 'felt', 'cloak', 'tunic', 'silk', 'satin', 'velvet', 'sail')):
        return 'cloth'
    if any(k in s for k in ('sinew', 'tendon', 'gut')):
        return 'sinew'
    if any(k in s for k in ('rope', 'cord', 'twine', 'hemp', 'fiber', 'string', 'jute', 'lashing', 'line')):
        return 'cord'
    if any(k in s for k in ('feather', 'leaf', 'quill')):
        return 'feather'
    if any(k in s for k in ('charcoal', 'coal', 'soot')):
        return 'charcoal'
    if any(k in s for k in ('wax', 'beeswax', 'amber', 'candle')):
        return 'wax'
    if any(k in s for k in ('resin', 'pitch', 'tar')):
        return 'resin'
    if any(k in s for k in ('oak', 'ash', 'hickory', 'walnut', 'hardwood', 'yew', 'cedar', 'elm', 'mahogany', 'teak')):
        return 'hardwood'
    if any(k in s for k in ('endgrain',)):
        return 'endgrain'
    # Standalone color hints when material noun is omitted (e.g. "red", "blue", "black", "white")
    if any(c in s for c in ('red', 'crimson', 'scarlet')):
        return 'cloth_red'
    if any(c in s for c in ('blue', 'indigo', 'navy')):
        return 'cloth_blue'
    if any(c in s for c in ('green', 'emerald')):
        return 'cloth_green'
    if any(c in s for c in ('yellow', 'ochre')):
        return 'cloth_ochre'
    if any(c in s for c in ('black',)):
        return 'charcoal'
    if any(c in s for c in ('white', 'cream')):
        return 'porcelain'
    return 'wood'


METAL_KEYWORDS = ('iron', 'steel', 'bronze', 'copper', 'brass', 'metal', 'forged', 'gold', 'silver', 'tin', 'pewter', 'chrome', 'aluminum', 'aluminium', 'nickel', 'wire')


def spec_has_metal(spec: dict) -> bool:
    """Return True only when spec.materials contains a metal (or label/shapeNotes asks for metal when materials are empty)."""
    mats = spec.get('materials') or []
    for m in mats:
        name = (m.get('name') or '').lower()
        role = (m.get('role') or '').lower()
        if any(k in name or k in role for k in METAL_KEYWORDS):
            return True
    text = f"{spec.get('label', '')} {spec.get('shapeNotes', '')}".lower()
    if any(neg in text for neg in ('wood-only', 'wood only', 'all-wood', 'all wood', 'no metal', 'no iron', 'without metal', 'without iron')):
        return False
    if mats:
        return False
    return any(k in text for k in METAL_KEYWORDS)


def _word_match(text: str, keywords: tuple) -> bool:
    for kw in keywords:
        if re.search(r'(?:^|[^a-z0-9])' + re.escape(kw) + r'(?:$|[^a-z0-9])', text):
            return True
    return False


def match_subkind(spec: dict, rules: list, default: str) -> str:
    """Match sub-archetype by prioritizing kind -> label -> shapeNotes using word boundaries."""
    fields = (
        (spec.get('kind') or '').lower(),
        (spec.get('label') or '').lower(),
        (spec.get('shapeNotes') or '').lower(),
    )
    for field in fields:
        if not field:
            continue
        for sub_name, keywords in rules:
            if _word_match(field, keywords):
                return sub_name
    return default


def pick_spec_material(spec: dict, roles: tuple, fallback: str) -> str:
    mats = spec.get('materials') or []
    for wanted in roles:
        for m in mats:
            if (m.get('role') or '').lower() == wanted:
                return resolve_material_preset(m.get('name', ''))
    for wanted in roles:
        for m in mats:
            if wanted in (m.get('role') or '').lower() or wanted in (m.get('name') or '').lower():
                return resolve_material_preset(m.get('name', ''))
    return fallback


_MAT_CACHE = {}


def get_material(preset_key: str) -> bpy.types.Material:
    key = preset_key if preset_key in MATERIAL_PRESETS else resolve_material_preset(preset_key)
    if key in _MAT_CACHE:
        return _MAT_CACHE[key]
    cfg = MATERIAL_PRESETS[key]
    mat = bpy.data.materials.new(name=f'Forge_{key}')
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new('ShaderNodeOutputMaterial')
    out.location = (400, 0)
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.location = (100, 0)
    bsdf.inputs['Metallic'].default_value = cfg['metal']
    bsdf.inputs['Roughness'].default_value = cfg['rough']

    if 'ior' in cfg and 'IOR' in bsdf.inputs:
        bsdf.inputs['IOR'].default_value = cfg['ior']
    if 'coat' in cfg and 'Coat Weight' in bsdf.inputs:
        bsdf.inputs['Coat Weight'].default_value = cfg['coat']
        if 'Coat Roughness' in bsdf.inputs:
            bsdf.inputs['Coat Roughness'].default_value = min(0.15, cfg['rough'] * 0.5)
    if 'alpha' in cfg and 'Alpha' in bsdf.inputs:
        bsdf.inputs['Alpha'].default_value = cfg['alpha']
        try:
            mat.blend_method = 'BLEND'
        except Exception:
            pass
    if 'emission' in cfg and 'Emission Color' in bsdf.inputs and 'Emission Strength' in bsdf.inputs:
        ec = cfg['emission']
        bsdf.inputs['Emission Color'].default_value = (ec[0], ec[1], ec[2], 1.0)
        bsdf.inputs['Emission Strength'].default_value = cfg.get('emission_strength', 1.0)

    vcol = nt.nodes.new('ShaderNodeVertexColor')
    vcol.layer_name = 'Color'
    vcol.location = (-180, 120)
    nt.links.new(vcol.outputs['Color'], bsdf.inputs['Base Color'])
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    _MAT_CACHE[key] = mat
    return mat


def _srgb_to_linear_approx(c: float) -> float:
    return max(0.0, min(1.0, c))


def _hash3(x: float, y: float, z: float) -> float:
    v = math.sin(x * 12.9898 + y * 78.233 + z * 37.719) * 43758.5453
    return v - math.floor(v)


def _value_noise(x: float, y: float, z: float) -> float:
    ix, iy, iz = math.floor(x), math.floor(y), math.floor(z)
    fx, fy, fz = x - ix, y - iy, z - iz
    fx = fx * fx * (3.0 - 2.0 * fx)
    fy = fy * fy * (3.0 - 2.0 * fy)
    fz = fz * fz * (3.0 - 2.0 * fz)
    c000 = _hash3(ix, iy, iz)
    c100 = _hash3(ix + 1, iy, iz)
    c010 = _hash3(ix, iy + 1, iz)
    c110 = _hash3(ix + 1, iy + 1, iz)
    c001 = _hash3(ix, iy, iz + 1)
    c101 = _hash3(ix + 1, iy, iz + 1)
    c011 = _hash3(ix, iy + 1, iz + 1)
    c111 = _hash3(ix + 1, iy + 1, iz + 1)
    c00 = c000 * (1 - fx) + c100 * fx
    c10 = c010 * (1 - fx) + c110 * fx
    c01 = c001 * (1 - fx) + c101 * fx
    c11 = c011 * (1 - fx) + c111 * fx
    c0 = c00 * (1 - fy) + c10 * fy
    c1 = c01 * (1 - fy) + c11 * fy
    return c0 * (1 - fz) + c1 * fz


def paint_vertex_colors(obj: bpy.types.Object, preset_key: str, global_min_z: float, global_h: float):
    """Bake rich organic PBR vertex color variation into Color attribute (exports natively to glTF COLOR_0)."""
    mesh = obj.data
    if not isinstance(mesh, bpy.types.Mesh) or len(mesh.loops) == 0:
        return
    key = preset_key if preset_key in MATERIAL_PRESETS else resolve_material_preset(preset_key)
    cfg = MATERIAL_PRESETS[key]
    c1 = cfg['rgb']
    c2 = cfg['rgb2']
    pat = cfg['pattern']

    if 'Color' in mesh.color_attributes:
        col_attr = mesh.color_attributes['Color']
    else:
        col_attr = mesh.color_attributes.new(name='Color', type='BYTE_COLOR', domain='CORNER')

    mw = obj.matrix_world
    verts = mesh.vertices
    scale_inv = 1.0 / max(global_h, 0.08)

    colors = [0.0] * (len(mesh.loops) * 4)
    for poly in mesh.polygons:
        nrm = (mw.to_3x3() @ poly.normal).normalized()
        for loop_idx in poly.loop_indices:
            v = verts[mesh.loops[loop_idx].vertex_index]
            p = mw @ v.co
            px, py, pz = p.x * scale_inv, p.y * scale_inv, p.z * scale_inv

            if pat == 'wood':
                grain = math.sin((px * 22.0 + py * 18.0) + _value_noise(px * 4.5, py * 4.5, pz * 1.4) * 5.5)
                t = 0.5 + 0.35 * grain + 0.15 * (_value_noise(px * 9, py * 9, pz * 3) - 0.5)
            elif pat == 'rings':
                r = math.hypot(px, py) * 30.0
                t = 0.5 + 0.42 * math.sin(r + _value_noise(px * 6, py * 6, pz * 6) * 2.0)
            elif pat == 'bark':
                n1 = _value_noise(px * 16.0, py * 16.0, pz * 5.0)
                n2 = _value_noise(px * 32.0, py * 32.0, pz * 9.0)
                t = 0.65 * n1 + 0.35 * n2
            elif pat == 'fiber':
                band = math.sin((px + py + pz) * 42.0 + _value_noise(px * 14, py * 14, pz * 14) * 4.0)
                t = 0.5 + 0.32 * band + 0.2 * (_value_noise(px * 18, py * 18, pz * 18) - 0.5)
            elif pat == 'clay':
                wheel = math.sin(pz * 34.0) * 0.18
                mottle = _value_noise(px * 6.0, py * 6.0, pz * 6.0)
                kiln = 0.18 * max(0.0, 1.0 - (p.z - global_min_z) / max(global_h * 0.55, 0.05))
                t = 0.35 + 0.55 * mottle + wheel - kiln
            elif pat == 'stone':
                n1 = _value_noise(px * 10.0, py * 10.0, pz * 10.0)
                n2 = _value_noise(px * 24.0, py * 24.0, pz * 24.0)
                facet = abs(nrm.x * 0.4 + nrm.y * 0.3 - nrm.z * 0.2) * 0.25
                t = 0.55 * n1 + 0.25 * n2 + facet
            elif pat == 'metal':
                n1 = _value_noise(px * 18.0, py * 18.0, pz * 18.0)
                t = 0.35 + 0.45 * n1 + 0.15 * max(0.0, nrm.z)
            elif pat == 'cloth':
                weave = math.sin(px * 55.0) * math.sin(pz * 55.0) * 0.14
                fold = 0.5 + 0.35 * _value_noise(px * 7.0, py * 7.0, pz * 4.0) + weave
                t = fold
            else:  # leather
                n1 = _value_noise(px * 12.0, py * 12.0, pz * 12.0)
                t = 0.3 + 0.6 * n1

            t = max(0.0, min(1.0, t))
            # Subtle vertical ambient occlusion gradient (grounds contact zone)
            h_frac = max(0.0, min(1.0, (p.z - global_min_z) / max(global_h, 0.02)))
            ao = 0.80 + 0.20 * min(1.0, h_frac * 2.4)
            # Gentle upward light tint
            top_lift = 0.94 + 0.10 * max(0.0, nrm.z)
            factor = ao * top_lift

            r = _srgb_to_linear_approx((c2[0] + (c1[0] - c2[0]) * t) * factor)
            g = _srgb_to_linear_approx((c2[1] + (c1[1] - c2[1]) * t) * factor)
            b = _srgb_to_linear_approx((c2[2] + (c1[2] - c2[2]) * t) * factor)
            base = loop_idx * 4
            colors[base] = r
            colors[base + 1] = g
            colors[base + 2] = b
            colors[base + 3] = 1.0

    col_attr.data.foreach_set('color', colors)


# ---------------------------------------------------------------------------
# Geometry Utilities
# ---------------------------------------------------------------------------

def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _MAT_CACHE.clear()


def set_smooth(obj: bpy.types.Object, smooth: bool = True):
    mesh = obj.data
    if isinstance(mesh, bpy.types.Mesh) and len(mesh.polygons) > 0:
        mesh.polygons.foreach_set('use_smooth', [smooth] * len(mesh.polygons))
        mesh.update()


def register_part(obj: bpy.types.Object, preset_key: str, parts_list: list, smooth: bool = True):
    obj['forge_mat'] = preset_key
    mat = get_material(preset_key)
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)
    set_smooth(obj, smooth)
    parts_list.append(obj)
    return obj


def make_mesh_from_bm(name: str, bm: bmesh.types.BMesh) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def create_box(name, size, loc=(0, 0, 0), rot=(0, 0, 0), bevel=0.0, segments=2):
    safe_size = (
        max(1e-4, abs(float(size[0]))),
        max(1e-4, abs(float(size[1]))),
        max(1e-4, abs(float(size[2]))),
    )
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(safe_size), verts=bm.verts)
    if bevel > 0.0:
        bmesh.ops.bevel(
            bm,
            geom=list(bm.edges),
            offset=min(float(bevel), min(safe_size) * 0.42),
            segments=max(1, min(6, int(segments))),
            profile=0.5,
            affect='EDGES',
            clamp_overlap=True,
        )
    obj = make_mesh_from_bm(name, bm)
    obj.location = Vector(loc)
    obj.rotation_euler = Euler(rot, 'XYZ')
    return obj


def create_cylinder(name, r_bot, r_top, height, segs=24, loc=(0, 0, 0), rot=(0, 0, 0), cap=True, bevel=0.0):
    rb = max(0.0, abs(float(r_bot)))
    rt = max(0.0, abs(float(r_top)))
    if rb < 1e-5 and rt < 1e-5:
        rb = rt = 1e-3
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=cap,
        cap_tris=False,
        segments=max(3, int(segs)),
        radius1=max(1e-5, rb),
        radius2=max(1e-5, rt),
        depth=max(1e-4, abs(float(height))),
    )
    if bevel > 0.0 and cap:
        rim_edges = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-5]
        if rim_edges:
            bmesh.ops.bevel(bm, geom=rim_edges, offset=float(bevel), segments=2, profile=0.5, affect='EDGES', clamp_overlap=True)
    obj = make_mesh_from_bm(name, bm)
    obj.location = Vector(loc)
    obj.rotation_euler = Euler(rot, 'XYZ')
    return obj


def create_sphere(name, radius, segs=24, rings=14, loc=(0, 0, 0), scale=(1, 1, 1)):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(
        bm,
        u_segments=max(4, int(segs)),
        v_segments=max(3, int(rings)),
        radius=max(1e-4, abs(float(radius))),
    )
    safe_scale = (
        max(1e-4, abs(float(scale[0]))),
        max(1e-4, abs(float(scale[1]))),
        max(1e-4, abs(float(scale[2]))),
    )
    bmesh.ops.scale(bm, vec=Vector(safe_scale), verts=bm.verts)
    obj = make_mesh_from_bm(name, bm)
    obj.location = Vector(loc)
    return obj


def create_torus(name, major_r, minor_r, maj_segs=32, min_segs=14, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1)):
    maj_s = max(4, int(maj_segs))
    min_s = max(3, int(min_segs))
    maj = max(1e-3, abs(float(major_r)))
    mn = max(2e-4, abs(float(minor_r)))
    if mn > maj * 0.94:
        mn = maj * 0.94
    bm = bmesh.new()
    rings = []
    for i in range(maj_s):
        theta = 2.0 * math.pi * i / maj_s
        ct, st = math.cos(theta), math.sin(theta)
        ring = []
        for j in range(min_s):
            phi = 2.0 * math.pi * j / min_s
            cp, sp = math.cos(phi), math.sin(phi)
            r = maj + mn * cp
            x = r * ct
            y = r * st
            z = mn * sp
            ring.append(bm.verts.new((x * scale[0], y * scale[1], z * scale[2])))
        rings.append(ring)
    for i in range(maj_s):
        r0 = rings[i]
        r1 = rings[(i + 1) % maj_s]
        for j in range(min_s):
            jn = (j + 1) % min_s
            try:
                bm.faces.new((r0[j], r1[j], r1[jn], r0[jn]))
            except ValueError:
                pass
    obj = make_mesh_from_bm(name, bm)
    obj.location = Vector(loc)
    obj.rotation_euler = Euler(rot, 'XYZ')
    return obj


def create_lathe_z(name, profile_rz, segs=32, closed_loop=False):
    """Revolve a list of (r, z) points around Blender Z axis."""
    segs = max(3, int(segs))
    # Deduplicate consecutive coincident points so zero-length segments never create degenerate faces
    cleaned = []
    for r_raw, z_raw in profile_rz:
        r = max(0.0, float(r_raw))
        z = float(z_raw)
        if cleaned and abs(r - cleaned[-1][0]) < 1e-5 and abs(z - cleaned[-1][1]) < 1e-5:
            continue
        cleaned.append((r, z))
    if len(cleaned) < 2:
        z0 = cleaned[0][1] if cleaned else 0.0
        r0 = max(0.005, cleaned[0][0]) if cleaned else 0.01
        cleaned = [(0.0, z0), (r0, z0), (r0, z0 + 0.01), (0.0, z0 + 0.01)]
    elif max(p[0] for p in cleaned) <= 1e-5:
        # Degenerate zero-radius lathe profile: inflate minimal slender rod so geometry is non-empty
        z_lo = min(p[1] for p in cleaned)
        z_hi = max(p[1] for p in cleaned)
        if z_hi - z_lo < 1e-4:
            z_hi = z_lo + 0.01
        cleaned = [(0.0, z_lo), (0.004, z_lo), (0.004, z_hi), (0.0, z_hi)]

    bm = bmesh.new()
    rings = []
    for r, z in cleaned:
        if r <= 1e-5:
            v = bm.verts.new((0.0, 0.0, z))
            rings.append([v])
        else:
            ring = []
            for i in range(segs):
                a = 2.0 * math.pi * i / segs
                ring.append(bm.verts.new((r * math.cos(a), r * math.sin(a), z)))
            rings.append(ring)

    n = len(rings)
    pairs = [(i, i + 1) for i in range(n - 1)]
    if closed_loop and n > 2:
        pairs.append((n - 1, 0))

    for i0, i1 in pairs:
        a = rings[i0]
        b = rings[i1]
        if len(a) == 1 and len(b) == 1:
            continue
        elif len(a) == 1:
            p = a[0]
            for j in range(segs):
                jn = (j + 1) % segs
                try:
                    bm.faces.new((p, b[j], b[jn]))
                except ValueError:
                    pass
        elif len(b) == 1:
            p = b[0]
            for j in range(segs):
                jn = (j + 1) % segs
                try:
                    bm.faces.new((a[j], p, a[jn]))
                except ValueError:
                    pass
        else:
            for j in range(segs):
                jn = (j + 1) % segs
                try:
                    bm.faces.new((a[j], b[j], b[jn], a[jn]))
                except ValueError:
                    pass

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    return make_mesh_from_bm(name, bm)


def create_tube(name, points, radii, sides=10, cyclic=False, cap_ends=True, oval_ratio=1.0):
    """Sweep a circular or elliptical cross-section along 3D polyline points with parallel transport frames."""
    sides = max(3, int(sides))
    raw_pts = [Vector(p) for p in points]
    if isinstance(radii, (int, float)):
        raw_rads = [max(2e-4, abs(float(radii)))] * len(raw_pts)
    else:
        raw_rads = [max(2e-4, abs(float(r))) for r in radii]
        while len(raw_rads) < len(raw_pts):
            raw_rads.append(raw_rads[-1] if raw_rads else 0.005)

    # Deduplicate consecutive identical points so tangents never collapse
    pts = []
    rad_list = []
    for p, r in zip(raw_pts, raw_rads):
        if pts and (p - pts[-1]).length < 1e-5:
            continue
        pts.append(p)
        rad_list.append(r)
    if cyclic and len(pts) >= 2 and (pts[0] - pts[-1]).length < 1e-5:
        pts.pop()
        rad_list.pop()

    if len(pts) < 2:
        p0 = pts[0] if pts else Vector((0.0, 0.0, 0.0))
        r0 = rad_list[0] if rad_list else 0.005
        pts = [p0, p0 + Vector((0.0, 0.0, max(0.004, r0 * 2.0)))]
        rad_list = [r0, r0]
        cyclic = False

    n = len(pts)
    tangents = []
    for i in range(n):
        if cyclic:
            t = pts[(i + 1) % n] - pts[(i - 1) % n]
            if t.length < 1e-7:
                t = pts[(i + 1) % n] - pts[i]
        elif i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
            if t.length < 1e-7:
                t = pts[i + 1] - pts[i]
        if t.length < 1e-8:
            t = Vector((0, 0, 1))
        tangents.append(t.normalized())

    # Initial frame
    t0 = tangents[0]
    ref = Vector((0, 0, 1)) if abs(t0.z) < 0.9 else Vector((1, 0, 0))
    u = t0.cross(ref).normalized()
    v = t0.cross(u).normalized()

    bm = bmesh.new()
    rings = []
    for i in range(n):
        if i > 0:
            rot_q = tangents[i - 1].rotation_difference(tangents[i])
            u = rot_q @ u
            # Re-orthogonalize against tangent to guard against sharp 180-deg hairpins
            u = u - tangents[i] * u.dot(tangents[i])
            if u.length < 1e-6:
                alt = Vector((0, 0, 1)) if abs(tangents[i].z) < 0.9 else Vector((1, 0, 0))
                u = tangents[i].cross(alt)
            u.normalize()
            v = tangents[i].cross(u).normalized()
        r = max(2e-4, rad_list[i])
        ring = []
        for s in range(sides):
            ang = 2.0 * math.pi * s / sides
            offset = u * (math.cos(ang) * r) + v * (math.sin(ang) * r * oval_ratio)
            ring.append(bm.verts.new(pts[i] + offset))
        rings.append(ring)

    seg_count = n if cyclic else n - 1
    for i in range(seg_count):
        r0 = rings[i]
        r1 = rings[(i + 1) % n]
        for s in range(sides):
            sn = (s + 1) % sides
            try:
                bm.faces.new((r0[s], r1[s], r1[sn], r0[sn]))
            except ValueError:
                pass

    if cap_ends and not cyclic:
        try:
            bm.faces.new(list(reversed(rings[0])))
        except ValueError:
            pass
        try:
            bm.faces.new(rings[-1])
        except ValueError:
            pass

    return make_mesh_from_bm(name, bm)


def create_stick_between(name, p0, p1, r0, r1=None, segs=12):
    p0 = Vector(p0)
    p1 = Vector(p1)
    if r1 is None:
        r1 = r0
    vec = p1 - p0
    length = max(1e-5, vec.length)
    mid = (p0 + p1) * 0.5
    obj = create_cylinder(name, r0, r1, length, segs=segs, cap=True, bevel=min(r0, r1) * 0.15)
    rot_q = Vector((0, 0, 1)).rotation_difference(vec.normalized())
    obj.rotation_mode = 'QUATERNION'
    obj.rotation_quaternion = rot_q
    obj.location = mid
    return obj


def _try_boolean_apply(target_obj: bpy.types.Object, cutter: bpy.types.Object, solver_name: str, idx: int) -> bool:
    mod = target_obj.modifiers.new(name=f'BoolDiff_{idx}_{solver_name}', type='BOOLEAN')
    mod.operation = 'DIFFERENCE'
    mod.object = cutter
    avail = [item.identifier for item in mod.bl_rna.properties['solver'].enum_items]
    if solver_name not in avail:
        target_obj.modifiers.remove(mod)
        return False
    mod.solver = solver_name
    if solver_name == 'EXACT' and hasattr(mod, 'use_hole_tolerant'):
        mod.use_hole_tolerant = True
    bpy.ops.object.select_all(action='DESELECT')
    target_obj.select_set(True)
    bpy.context.view_layer.objects.active = target_obj
    try:
        bpy.ops.object.modifier_apply(modifier=mod.name)
    except Exception:
        if mod.name in target_obj.modifiers:
            target_obj.modifiers.remove(mod)
        return False
    return isinstance(target_obj.data, bpy.types.Mesh) and len(target_obj.data.polygons) > 0


def apply_boolean_diff(target_obj: bpy.types.Object, cutter_objs: list):
    """Apply boolean difference cutters with Blender 5.2.5 solver fallback (EXACT -> MANIFOLD -> FLOAT)
    and automatic rollback if a cutter fails or wipes out the target mesh."""
    bpy.context.view_layer.update()
    solvers = ('EXACT', 'MANIFOLD', 'FLOAT', 'FAST')
    for idx, cutter in enumerate(cutter_objs):
        if cutter is None or not isinstance(cutter.data, bpy.types.Mesh) or len(cutter.data.polygons) == 0:
            if cutter is not None and cutter.name in bpy.data.objects:
                bpy.data.objects.remove(cutter, do_unlink=True)
            continue

        backup_mesh = target_obj.data.copy()
        succeeded = False
        for solver_name in solvers:
            if _try_boolean_apply(target_obj, cutter, solver_name, idx):
                succeeded = True
                break
            # Restore pre-cutter mesh before trying next solver
            old_mesh = target_obj.data
            target_obj.data = backup_mesh.copy()
            if old_mesh != backup_mesh and old_mesh.users == 0:
                bpy.data.meshes.remove(old_mesh)

        if not succeeded:
            # All solvers failed or cutter engulfed target -> restore intact pre-cutter mesh cleanly
            old_mesh = target_obj.data
            target_obj.data = backup_mesh
            if old_mesh != backup_mesh and old_mesh.users == 0:
                bpy.data.meshes.remove(old_mesh)
            print(f'[world-forge] warning: boolean_diff cutter {idx} skipped/rolled back (empty or failed)', flush=True)
        else:
            if backup_mesh.users == 0:
                bpy.data.meshes.remove(backup_mesh)

        if cutter.name in bpy.data.objects:
            bpy.data.objects.remove(cutter, do_unlink=True)


# ---------------------------------------------------------------------------
# Tier 1: 12 Handcrafted Parametric Archetype Builders
# ---------------------------------------------------------------------------

def build_cordage(spec, dims):
    """Coiled 3-strand helical twisted rope bundle with bound tie-off collar."""
    W, H, D = dims
    parts = []
    mat_rope = pick_spec_material(spec, ('body', 'cord', 'fiber', 'rope'), 'grass')
    mat_tie = pick_spec_material(spec, ('binding', 'tie', 'collar', 'trim'), 'sinew')

    major_rx = W * 0.36
    major_ry = D * 0.34
    turns = 3
    strand_r = max(0.0055, min(W, D) * 0.032)
    twist_r = strand_r * 0.76
    layer_pitch = strand_r * 3.1

    # 3 interwoven smooth helical strands looping around a stacked oval coil (stays cleanly under 4000 tris!)
    steps = turns * 28
    for s_idx in range(3):
        phase0 = s_idx * (2.0 * math.pi / 3.0)
        pts = []
        for i in range(steps + 1):
            u = i / steps
            theta = u * turns * 2.0 * math.pi
            layer = u * (turns - 1)
            rad_mod = 1.0 + 0.07 * math.sin(layer * math.pi)
            cx = major_rx * rad_mod * math.cos(theta)
            cy = major_ry * rad_mod * math.sin(theta)
            cz = layer * layer_pitch

            tx = -major_rx * math.sin(theta)
            ty = major_ry * math.cos(theta)
            tlen = max(1e-6, math.hypot(tx, ty))
            nx, ny = ty / tlen, -tx / tlen

            twist_ang = u * turns * 7.0 * 2.0 * math.pi + phase0
            px = cx + nx * math.cos(twist_ang) * twist_r
            py = cy + ny * math.cos(twist_ang) * twist_r
            pz = cz + math.sin(twist_ang) * twist_r
            pts.append((px, py, pz))

        obj = create_tube(f'RopeStrand_{s_idx}', pts, strand_r, sides=7, cyclic=False, cap_ends=True)
        register_part(obj, mat_rope, parts, smooth=True)

    # Transverse binding collar cinching the bundle at theta = 0 (+X side)
    bundle_h = (turns - 1) * layer_pitch + strand_r * 3.8
    bundle_w = strand_r * 4.6
    collar_r = strand_r * 0.72
    cx_col = major_rx * 1.04
    cz_col = (turns - 1) * layer_pitch * 0.5
    for k in range(5):
        ang_off = (k - 2) * 0.065
        wrap_pts = []
        for j in range(24):
            a = 2.0 * math.pi * j / 24
            wx = cx_col + math.cos(a) * (bundle_w * 0.52)
            wy = ang_off * major_ry + math.sin(a) * (strand_r * 0.5)
            wz = cz_col + math.sin(a) * (bundle_h * 0.52)
            wrap_pts.append((wx, wy, wz))
        wrap = create_tube(f'CollarWrap_{k}', wrap_pts, collar_r, sides=6, cyclic=True)
        register_part(wrap, mat_tie, parts, smooth=True)

    # Short tucked tail end emerging cleanly from the binding
    tail_pts = [
        (cx_col, 0.04 * major_ry, cz_col + bundle_h * 0.25),
        (cx_col * 0.92, 0.22 * major_ry, cz_col + bundle_h * 0.30),
        (cx_col * 0.72, 0.34 * major_ry, cz_col + bundle_h * 0.14),
    ]
    tail = create_tube('RopeTail', tail_pts, [strand_r * 1.35, strand_r * 1.15, strand_r * 0.75], sides=8)
    register_part(tail, mat_rope, parts, smooth=True)

    grip = [0.0, round(H * 0.5, 4), 0.0]
    return parts, grip


def rotate_parts_euler(parts: list, euler_xyz: tuple):
    rot_m = Euler(euler_xyz, 'XYZ').to_matrix().to_4x4()
    for obj in parts:
        obj.matrix_world = rot_m @ obj.matrix_world


def build_bow(spec, dims):
    """Differentiated ranged tools: recurve hunting bow, woven shepherd's sling, or hooked atlatl spear-thrower."""
    W, H, D = dims
    parts = []
    sub = match_subkind(spec, [
        ('sling', ('sling', 'shepherd')),
        ('atlatl', ('atlatl', 'spear-thrower', 'spear_thrower', 'thrower')),
    ], 'bow')

    if sub == 'sling':
        mat_pouch = pick_spec_material(spec, ('pouch', 'cradle', 'leather', 'body'), 'leather')
        mat_cord = pick_spec_material(spec, ('cord', 'string', 'braid', 'fiber', 'rope'), 'cord')
        mat_bind = pick_spec_material(spec, ('binding', 'trim', 'sinew', 'stitch'), 'sinew')

        flat_layout = H < max(W, D) * 0.45
        span = max(W, D) if flat_layout else H
        cord_r = max(0.004, span * 0.015)

        if flat_layout:
            # Laid out on the ground in a graceful open horseshoe: leather cradle at -Y, braided cords curving around to +Y
            pouch_len = W * 0.36
            pouch_w = D * 0.24
            pouch_h = max(cord_r * 3.2, H * 0.72)
            pouch_y = -D * 0.26

            # Sculpted boat-shaped cupped cradle pouch (double-walled watertight mesh)
            bm = bmesh.new()
            u_n, v_n = 15, 9
            thick = max(0.004, pouch_h * 0.16)
            outer_g, inner_g = [], []
            for ui in range(u_n):
                u = (ui / (u_n - 1)) * 2.0 - 1.0  # -1..+1 along X
                width_u = math.cos(u * math.pi * 0.48) ** 0.85
                o_row, i_row = [], []
                for vi in range(v_n):
                    v = (vi / (v_n - 1)) * 2.0 - 1.0  # -1..+1 across pouch width
                    px = u * pouch_len * 0.5
                    py = pouch_y + v * pouch_w * 0.5 * width_u
                    # Cupped bowl depression in middle, raised tapered ends
                    cup = (v * v) * pouch_h * 0.72 + (u * u) * pouch_h * 0.26
                    pz = thick + cup
                    o_row.append(bm.verts.new((px, py, max(0.0, pz - thick))))
                    i_row.append(bm.verts.new((px, py, pz)))
                outer_g.append(o_row)
                inner_g.append(i_row)
            for ui in range(u_n - 1):
                for vi in range(v_n - 1):
                    bm.faces.new((inner_g[ui][vi], inner_g[ui + 1][vi], inner_g[ui + 1][vi + 1], inner_g[ui][vi + 1]))
                    bm.faces.new((outer_g[ui][vi], outer_g[ui][vi + 1], outer_g[ui + 1][vi + 1], outer_g[ui + 1][vi]))
            for ui in range(u_n - 1):
                bm.faces.new((outer_g[ui][0], outer_g[ui + 1][0], inner_g[ui + 1][0], inner_g[ui][0]))
                bm.faces.new((outer_g[ui][-1], inner_g[ui][-1], inner_g[ui + 1][-1], outer_g[ui + 1][-1]))
            for vi in range(v_n - 1):
                bm.faces.new((outer_g[0][vi], inner_g[0][vi], inner_g[0][vi + 1], outer_g[0][vi + 1]))
                bm.faces.new((outer_g[-1][vi], outer_g[-1][vi + 1], inner_g[-1][vi + 1], inner_g[-1][vi]))
            pouch = make_mesh_from_bm('SlingCradle', bm)
            register_part(pouch, mat_pouch, parts, smooth=True)

            # Stitched perimeter welt along cradle pouch edges
            for side_sgn in (-1, 1):
                rim_pts = []
                for ui in range(u_n):
                    u = (ui / (u_n - 1)) * 2.0 - 1.0
                    width_u = math.cos(u * math.pi * 0.48) ** 0.85
                    px = u * pouch_len * 0.5
                    py = pouch_y + side_sgn * pouch_w * 0.5 * width_u
                    pz = thick + pouch_h * 0.72 + (u * u) * pouch_h * 0.26
                    rim_pts.append((px, py, pz))
                welt = create_tube(f'CradleWelt_{side_sgn}', rim_pts, cord_r * 0.65, sides=6)
                register_part(welt, mat_bind, parts, smooth=True)

            # Twin braided retention cords sweeping out from cradle ends into curved arcs
            tip_z = thick + pouch_h * 0.52
            for sgn, cname in [(-1, 'RetentionCord'), (1, 'ReleaseCord')]:
                c_pts = []
                for k in range(22):
                    t = k / 21.0
                    # Sweep outward from pouch tip, curve toward +Y, gently converge near front
                    ang = t * math.pi * 0.86
                    cx = sgn * (pouch_len * 0.48 + W * 0.26 * math.sin(ang) - W * 0.14 * (t ** 1.6))
                    cy = pouch_y + D * 0.58 * (t ** 1.15) - D * 0.08 * math.sin(t * math.pi)
                    cz = tip_z * (1.0 - t) + cord_r * 1.15 * t + cord_r * 0.35 * math.sin(t * math.pi * 3.0)
                    c_pts.append((cx, cy, cz))
                # Dual twisted strands for authentic braided look
                for st_i in range(2):
                    phase = st_i * math.pi
                    st_pts = []
                    for k, (cx, cy, cz) in enumerate(c_pts):
                        tw = k * 0.85 + phase
                        off = cord_r * 0.42
                        st_pts.append((cx + math.cos(tw) * off, cy + math.sin(tw) * off * 0.4, cz + math.sin(tw) * off))
                    strand = create_tube(f'{cname}_S{st_i}', st_pts, cord_r * 0.72, sides=6)
                    register_part(strand, mat_cord, parts, smooth=True)

                # Binding collar at cradle junction
                collar = create_torus(f'CradleEyelet_{sgn}', cord_r * 1.45, cord_r * 0.48, maj_segs=14, min_segs=6,
                                      loc=(sgn * pouch_len * 0.49, pouch_y, tip_z), rot=(0, math.pi * 0.5, 0))
                register_part(collar, mat_bind, parts, smooth=True)

                end_p = c_pts[-1]
                if sgn == -1:
                    # Finger retention loop at end of left cord
                    loop_r = max(cord_r * 3.2, min(W, D) * 0.075)
                    floop = create_torus('FingerLoop', loop_r, cord_r * 0.82, maj_segs=22, min_segs=8,
                                         loc=(end_p[0] + loop_r * 0.55, end_p[1] + loop_r * 0.55, cord_r * 1.1))
                    register_part(floop, mat_cord, parts, smooth=True)
                    knot = create_sphere('LoopKnot', cord_r * 1.4, segs=10, rings=8, loc=end_p)
                    register_part(knot, mat_bind, parts, smooth=True)
                else:
                    # Knotted release toggle / tassel tab at end of right cord
                    rknot = create_sphere('ReleaseKnot', cord_r * 1.85, segs=12, rings=8, loc=end_p)
                    register_part(rknot, mat_bind, parts, smooth=True)
                    for ti in (-1, 0, 1):
                        tass = create_tube(f'ReleaseTassel_{ti}', [
                            end_p,
                            (end_p[0] - cord_r * (2.5 + ti * 0.8), end_p[1] + cord_r * (3.2 + abs(ti)), cord_r * 0.9),
                        ], [cord_r * 0.55, cord_r * 0.3], sides=6)
                        register_part(tass, mat_cord, parts, smooth=True)

            return parts, [0.0, round(H * 0.5, 4), 0.0]
        else:
            # Standing hung U-sling with cradle pouch at bottom and twin cords rising to top finger loop + release knot
            pouch_w = W * 0.48
            pouch_d = D * 0.72
            pouch_h = H * 0.22
            bm = bmesh.new()
            u_n, v_n = 15, 9
            thick = max(0.004, min(W, D) * 0.04)
            outer_g, inner_g = [], []
            for ui in range(u_n):
                u = (ui / (u_n - 1)) * 2.0 - 1.0
                w_u = math.cos(u * math.pi * 0.48) ** 0.85
                o_r, i_r = [], []
                for vi in range(v_n):
                    v = (vi / (v_n - 1)) * 2.0 - 1.0
                    px = u * pouch_w * 0.5
                    py = v * pouch_d * 0.5 * w_u
                    pz = thick + (u * u) * pouch_h * 0.75 + (v * v) * pouch_h * 0.32
                    o_r.append(bm.verts.new((px, py, max(0.0, pz - thick))))
                    i_r.append(bm.verts.new((px, py, pz)))
                outer_g.append(o_r)
                inner_g.append(i_r)
            for ui in range(u_n - 1):
                for vi in range(v_n - 1):
                    bm.faces.new((inner_g[ui][vi], inner_g[ui + 1][vi], inner_g[ui + 1][vi + 1], inner_g[ui][vi + 1]))
                    bm.faces.new((outer_g[ui][vi], outer_g[ui][vi + 1], outer_g[ui + 1][vi + 1], outer_g[ui + 1][vi]))
            pouch = make_mesh_from_bm('SlingCradleUpright', bm)
            register_part(pouch, mat_pouch, parts, smooth=True)
            for sgn in (-1, 1):
                c_pts = [
                    (sgn * pouch_w * 0.49, 0.0, pouch_h * 0.85),
                    (sgn * W * 0.34, 0.0, H * 0.48),
                    (sgn * W * 0.16, 0.0, H * 0.88),
                ]
                cord = create_tube(f'UprightCord_{sgn}', c_pts, cord_r, sides=8)
                register_part(cord, mat_cord, parts, smooth=True)
            floop = create_torus('FingerLoopUp', W * 0.09, cord_r * 0.8, maj_segs=20, min_segs=8,
                                 loc=(-W * 0.16, 0.0, H * 0.93), rot=(math.pi * 0.5, 0, 0))
            register_part(floop, mat_cord, parts, smooth=True)
            rknot = create_sphere('ReleaseKnotUp', cord_r * 1.8, segs=10, rings=8, loc=(W * 0.16, 0.0, H * 0.89))
            register_part(rknot, mat_bind, parts, smooth=True)
            return parts, [0.0, round(H * 0.82, 4), 0.0]

    if sub == 'atlatl':
        mat_wood = pick_spec_material(spec, ('body', 'shaft', 'wood', 'frame'), 'hardwood')
        mat_spur = pick_spec_material(spec, ('spur', 'hook', 'tip', 'bone'), 'bone')
        mat_grip = pick_spec_material(spec, ('grip', 'loop', 'leather', 'binding'), 'leather')
        mat_weight = pick_spec_material(spec, ('weight', 'stone', 'bannerstone'), 'stone')

        horizontal = W > H * 1.4
        length = W if horizontal else H
        shaft_r = max(0.009, length * 0.022)
        n_pts = 18
        pts = []
        rads = []
        for i in range(n_pts):
            u = i / (n_pts - 1)
            z = u * length
            # Subtle ergonomic upward recurve near tail hook
            x = length * 0.025 * math.sin(u * math.pi * 1.2)
            pts.append((x, 0.0, z))
            r = shaft_r * (0.86 + 0.34 * math.sin(u * math.pi * 0.85))
            rads.append(r)
        shaft = create_tube('AtlatlShaft', pts, rads, sides=12, oval_ratio=0.58)
        register_part(shaft, mat_wood, parts, smooth=True)

        # Hooked bone/antler spur at top tail (u ~ 0.95) pointing back toward grip
        p_tail = Vector(pts[-2])
        spur_pts = [
            (p_tail.x, 0.0, p_tail.z - shaft_r * 0.4),
            (p_tail.x + shaft_r * 1.6, 0.0, p_tail.z + shaft_r * 1.8),
            (p_tail.x + shaft_r * 2.6, 0.0, p_tail.z + shaft_r * 0.4),
        ]
        spur = create_tube('AtlatlSpur', spur_pts, [shaft_r * 0.55, shaft_r * 0.46, shaft_r * 0.20], sides=8)
        register_part(spur, mat_spur, parts, smooth=True)
        for k in range(3):
            wrap = create_torus(f'SpurWrap_{k}', shaft_r * 1.05, shaft_r * 0.24, maj_segs=14, min_segs=6,
                                loc=(p_tail.x, 0.0, p_tail.z - shaft_r * (0.8 - k * 0.5)))
            register_part(wrap, 'sinew', parts, smooth=True)

        # Twin leather finger loops lashed near handle (u ~ 0.22)
        p_grip = Vector(pts[3])
        for sgn in (-1, 1):
            floop = create_torus(f'AtlatlFingerLoop_{sgn}', shaft_r * 1.75, shaft_r * 0.36, maj_segs=18, min_segs=7,
                                 loc=(p_grip.x, sgn * shaft_r * 1.65, p_grip.z), rot=(0, math.pi * 0.5, 0),
                                 scale=(1.15, 0.9, 1.0))
            register_part(floop, mat_grip, parts, smooth=True)
        grip_wrap = create_cylinder('AtlatlGripWrap', shaft_r * 1.18, shaft_r * 1.12, length * 0.14, segs=14,
                                    loc=(p_grip.x, 0.0, p_grip.z - length * 0.05), bevel=0.002)
        register_part(grip_wrap, mat_grip, parts, smooth=True)

        # Carved stone counterweight lashed mid-shaft (u ~ 0.55)
        p_mid = Vector(pts[n_pts // 2])
        wt = create_sphere('AtlatlWeight', shaft_r * 1.85, segs=14, rings=10,
                           loc=(p_mid.x - shaft_r * 1.35, 0.0, p_mid.z), scale=(0.72, 0.85, 1.75))
        register_part(wt, mat_weight, parts, smooth=True)
        for k in (-1, 1):
            wband = create_torus(f'WeightLash_{k}', shaft_r * 1.85, shaft_r * 0.24, maj_segs=16, min_segs=6,
                                 loc=(p_mid.x - shaft_r * 0.6, 0.0, p_mid.z + k * shaft_r * 1.1), scale=(1.2, 0.85, 1.0))
            register_part(wband, 'sinew', parts, smooth=True)

        if horizontal:
            rotate_parts_euler(parts, (0.0, math.pi * 0.5, 0.0))
            return parts, [round(-W * 0.28, 4), round(H * 0.5, 4), 0.0]
        return parts, [0.0, round(H * 0.20, 4), 0.0]

    mat_wood = pick_spec_material(spec, ('body', 'stave', 'frame', 'wood'), 'hardwood')
    mat_grip = pick_spec_material(spec, ('grip', 'handle', 'wrap', 'binding'), 'leather')
    mat_str = pick_spec_material(spec, ('string', 'cord', 'fiber'), 'grass')

    # Bow stands upright along Z (0..H), arching forward in +X and back in -X
    span_z = H
    brace_x = max(W * 0.78, H * 0.16)
    n_pts = 33
    stave_pts = []
    stave_radii = []
    for i in range(n_pts):
        t = (i / (n_pts - 1)) * 2.0 - 1.0  # -1 (bottom tip) .. +1 (top tip)
        z = (t + 1.0) * 0.5 * span_z
        # C2-smooth classic recurve profile: proud riser belly (+X), sweeping limbs, gently reflexed siyah tips
        at = abs(t)
        arch = math.cos(at * math.pi * 0.5)
        u_rec = max(0.0, (at - 0.54) / 0.46)
        s_rec = u_rec * u_rec * (3.0 - 2.0 * u_rec)  # smoothstep 0 -> 1 with zero kink
        recurve = 0.16 * s_rec * math.sin(u_rec * math.pi * 0.85)
        x = brace_x * (arch ** 1.12) - brace_x * 0.10 * (at ** 2.2) + brace_x * recurve
        stave_pts.append((x, 0.0, z))
        # Taper from thick central riser to slender tips
        base_r = max(0.008, H * 0.0155)
        r = base_r * (1.0 - 0.58 * (abs(t) ** 1.35))
        if abs(t) < 0.12:
            r *= 1.16  # ergonomic central riser swell
        stave_radii.append(r)

    stave = create_tube('BowStave', stave_pts, stave_radii, sides=12, cyclic=False, cap_ends=True, oval_ratio=0.72)
    register_part(stave, mat_wood, parts, smooth=True)

    # Carved tip nock collars
    for idx_tip, label in [(1, 'BottomNock'), (n_pts - 2, 'TopNock')]:
        p = Vector(stave_pts[idx_tip])
        nock = create_sphere(label, stave_radii[idx_tip] * 1.42, segs=12, rings=8, loc=p)
        register_part(nock, mat_grip, parts, smooth=True)

    # Ribbed leather grip wrap at center riser
    grip_center_idx = n_pts // 2
    p_mid = Vector(stave_pts[grip_center_idx])
    grip_len = H * 0.14
    grip_r = stave_radii[grip_center_idx] * 1.16
    grip_core = create_cylinder('GripCore', grip_r, grip_r, grip_len, segs=16, loc=p_mid, bevel=0.002)
    register_part(grip_core, mat_grip, parts, smooth=True)
    for k in range(7):
        zk = p_mid.z + (k - 3) * (grip_len / 7.5)
        ring = create_torus(f'GripWrap_{k}', grip_r * 0.98, grip_r * 0.16, maj_segs=18, min_segs=8, loc=(p_mid.x, 0, zk))
        register_part(ring, mat_grip, parts, smooth=True)

    # Taut braided bowstring connecting lower and upper nock points
    p_bot = Vector(stave_pts[1])
    p_top = Vector(stave_pts[-2])
    str_r = max(0.0018, H * 0.0022)
    bowstring = create_stick_between('Bowstring', p_bot, p_top, str_r, str_r, segs=8)
    register_part(bowstring, mat_str, parts, smooth=True)

    # Center nocking serving wrap on bowstring
    p_str_mid = (p_bot + p_top) * 0.5
    serving = create_cylinder('StringServing', str_r * 1.85, str_r * 1.85, H * 0.055, segs=10, loc=p_str_mid)
    register_part(serving, mat_grip, parts, smooth=True)

    grip = [round(p_mid.x - brace_x * 0.5, 4), round(H * 0.5, 4), 0.0]
    return parts, grip


def build_arrow(spec, dims):
    """Tapered arrow/spear shaft with knapped flint head, sinew lashing, and 3 swept fletchings."""
    W, H, D = dims
    parts = []
    mat_shaft = pick_spec_material(spec, ('body', 'shaft', 'handle', 'wood'), 'wood')
    mat_head = pick_spec_material(spec, ('head', 'blade', 'tip', 'point'), 'flint')
    mat_bind = pick_spec_material(spec, ('binding', 'lashing', 'cord'), 'sinew')
    mat_fletch = pick_spec_material(spec, ('fletching', 'feather', 'trim'), 'feather')

    length = max(W, H, D)
    shaft_r = max(0.004, length * 0.008)
    shaft = create_cylinder('ArrowShaft', shaft_r * 0.85, shaft_r * 1.05, length * 0.84, segs=14,
                            loc=(0, 0, length * 0.44))
    register_part(shaft, mat_shaft, parts, smooth=True)

    # Knapped leaf-shaped arrowhead at top (+Z)
    head_len = length * 0.14
    head_w = shaft_r * 3.2
    head_t = shaft_r * 1.15
    bm = bmesh.new()
    z0 = length * 0.84
    v_tip = bm.verts.new((0, 0, z0 + head_len))
    v_ml = bm.verts.new((-head_w, 0, z0 + head_len * 0.25))
    v_mr = bm.verts.new((head_w, 0, z0 + head_len * 0.25))
    v_mf = bm.verts.new((0, head_t, z0 + head_len * 0.28))
    v_mb = bm.verts.new((0, -head_t, z0 + head_len * 0.28))
    v_base = bm.verts.new((0, 0, z0 - head_len * 0.12))
    ring_m = [v_ml, v_mf, v_mr, v_mb]
    for i in range(4):
        bm.faces.new((v_tip, ring_m[i], ring_m[(i + 1) % 4]))
        bm.faces.new((v_base, ring_m[(i + 1) % 4], ring_m[i]))
    head = make_mesh_from_bm('Arrowhead', bm)
    register_part(head, mat_head, parts, smooth=False)

    # Sinew lashing collar
    for k in range(4):
        ring = create_torus(f'ArrowLash_{k}', shaft_r * 1.15, shaft_r * 0.28, maj_segs=14, min_segs=6,
                            loc=(0, 0, z0 - shaft_r * (1.2 - k * 0.6)))
        register_part(ring, mat_bind, parts, smooth=True)

    # 3 feather fletchings near tail
    f_z0 = length * 0.05
    f_len = length * 0.15
    f_w = shaft_r * 3.1
    for i in range(3):
        ang = i * (2.0 * math.pi / 3.0)
        bm = bmesh.new()
        p0 = bm.verts.new((shaft_r * 0.8, 0, f_z0))
        p1 = bm.verts.new((shaft_r * 0.8, 0, f_z0 + f_len))
        p2 = bm.verts.new((shaft_r + f_w, 0.001, f_z0 + f_len * 0.72))
        p3 = bm.verts.new((shaft_r + f_w * 0.85, 0.001, f_z0 + f_len * 0.12))
        f_face = bm.faces.new((p0, p1, p2, p3))
        bmesh.ops.solidify(bm, geom=[f_face], thickness=shaft_r * 0.22)
        vane = make_mesh_from_bm(f'Fletch_{i}', bm)
        vane.rotation_euler = Euler((0, 0, ang), 'XYZ')
        register_part(vane, mat_fletch, parts, smooth=True)

    grip = [0.0, round(length * 0.45, 4), 0.0]
    return parts, grip


def build_pot(spec, dims):
    """Differentiated vessels: coopered staved bucket/pail, spouted jug, hollow bowl, cup, or terracotta amphora/pot."""
    W, H, D = dims
    parts = []
    sub = match_subkind(spec, [
        ('bucket', ('bucket', 'pail', 'tub')),
        ('jug', ('jug', 'pitcher', 'ewer')),
        ('cup', ('cup', 'mug', 'tankard', 'goblet')),
        ('bowl', ('bowl', 'dish', 'basin', 'plate')),
    ], 'pot')

    if sub == 'bucket':
        has_metal = spec_has_metal(spec)
        mat_stave = pick_spec_material(spec, ('body', 'stave', 'wood', 'plank'), 'wood')
        mat_hoop = pick_spec_material(spec, ('hoop', 'rim', 'band', 'handle', 'iron', 'metal'), 'iron' if has_metal else 'cord')
        mat_grip = pick_spec_material(spec, ('grip', 'roller', 'wood'), 'hardwood')

        body_h = H * 0.68
        r_bot = min(W, D) * 0.36
        r_top = min(W, D) * 0.48
        stave_t = max(0.010, r_top * 0.11)
        n_staves = 14
        slope_ang = math.atan2(r_top - r_bot, body_h)
        stave_len = math.hypot(body_h, r_top - r_bot)

        # 14 distinct beveled tapered coopered wooden staves forming a hollow flared barrel
        for i in range(n_staves):
            ang = 2.0 * math.pi * i / n_staves
            r_mid = (r_bot + r_top) * 0.5
            w_bot = (2.0 * math.pi * r_bot / n_staves) * 0.96
            w_top = (2.0 * math.pi * r_top / n_staves) * 0.96
            # Trapezoidal stave prism in local coords (X=thickness, Y=width, Z=length)
            bm = bmesh.new()
            hl = stave_len * 0.5
            ht = stave_t * 0.5
            hb = w_bot * 0.5
            hp = w_top * 0.5
            v = [
                bm.verts.new((-ht, -hb, -hl)), bm.verts.new((ht, -hb, -hl)),
                bm.verts.new((ht, hb, -hl)), bm.verts.new((-ht, hb, -hl)),
                bm.verts.new((-ht, -hp, hl)), bm.verts.new((ht, -hp, hl)),
                bm.verts.new((ht, hp, hl)), bm.verts.new((-ht, hp, hl)),
            ]
            bm.faces.new((v[0], v[3], v[2], v[1]))
            bm.faces.new((v[4], v[5], v[6], v[7]))
            bm.faces.new((v[0], v[1], v[5], v[4]))
            bm.faces.new((v[1], v[2], v[6], v[5]))
            bm.faces.new((v[2], v[3], v[7], v[6]))
            bm.faces.new((v[3], v[0], v[4], v[7]))
            bmesh.ops.bevel(bm, geom=list(bm.edges), offset=stave_t * 0.16, segments=1, affect='EDGES', clamp_overlap=True)
            stave = make_mesh_from_bm(f'BucketStave_{i}', bm)
            stave.rotation_euler = Euler((0.0, slope_ang, ang), 'XYZ')
            stave.location = Vector((r_mid * math.cos(ang), r_mid * math.sin(ang), body_h * 0.5))
            register_part(stave, mat_stave, parts, smooth=True)

        # Solid recessed wooden bucket floor disc inside lower staves
        floor_z = body_h * 0.08
        floor_r = r_bot + (r_top - r_bot) * 0.08 - stave_t * 0.25
        floor = create_cylinder('BucketFloor', floor_r, floor_r, stave_t * 1.15, segs=24, loc=(0, 0, floor_z))
        register_part(floor, mat_stave, parts, smooth=True)

        # Two iron/rope cooperage hoops encircling exterior
        for h_idx, frac in enumerate((0.22, 0.78)):
            hz = body_h * frac
            hr = r_bot + (r_top - r_bot) * frac + stave_t * 0.56
            hoop_h = body_h * 0.075
            hoop_t = max(0.004, stave_t * 0.35)
            h_prof = [
                (hr - hoop_t * 0.3, hz - hoop_h * 0.5),
                (hr + hoop_t, hz - hoop_h * 0.45),
                (hr + hoop_t, hz + hoop_h * 0.45),
                (hr - hoop_t * 0.3, hz + hoop_h * 0.5),
            ]
            hoop = create_lathe_z(f'BucketHoop_{h_idx}', h_prof, segs=32, closed_loop=True)
            register_part(hoop, mat_hoop, parts, smooth=True)

        # Twin iron ear lugs at +/-X rim + arched bail handle + turned wooden grip roller
        bail_r = max(0.005, r_top * 0.042)
        lug_z = body_h + bail_r * 1.2
        for sgn in (-1, 1):
            lug = create_box(f'BucketLug_{sgn}', (stave_t * 0.9, stave_t * 1.4, body_h * 0.14),
                             loc=(sgn * (r_top + stave_t * 0.5), 0.0, body_h * 0.96), bevel=stave_t * 0.18)
            register_part(lug, mat_hoop, parts, smooth=True)
            eye = create_torus(f'BucketEye_{sgn}', bail_r * 1.65, bail_r * 0.65, maj_segs=14, min_segs=6,
                               loc=(sgn * (r_top + stave_t * 0.6), 0.0, lug_z), rot=(math.pi * 0.5, 0, 0))
            register_part(eye, mat_hoop, parts, smooth=True)

        bail_pts = []
        bail_span = r_top + stave_t * 0.65
        bail_h = H - lug_z - bail_r * 1.6
        for k in range(21):
            a = math.pi * k / 20.0
            bx = bail_span * math.cos(a)
            bz = lug_z + bail_h * math.sin(a)
            bail_pts.append((bx, 0.0, bz))
        bail = create_tube('BucketBail', bail_pts, bail_r, sides=8)
        register_part(bail, mat_hoop, parts, smooth=True)

        # Turned wooden center handle grip on bail apex
        grip_roller = create_cylinder('BailGrip', bail_r * 2.1, bail_r * 2.1, r_top * 0.62, segs=14,
                                      loc=(0.0, 0.0, lug_z + bail_h), rot=(0, math.pi * 0.5, 0), bevel=bail_r * 0.6)
        register_part(grip_roller, mat_grip, parts, smooth=True)

        return parts, [0.0, round(lug_z + bail_h, 4), 0.0]

    mat_body = pick_spec_material(spec, ('body', 'vessel', 'clay', 'ceramic'), 'clay')
    mat_handle = pick_spec_material(spec, ('handle', 'trim', 'rim'), mat_body)

    is_bowl = sub in ('bowl', 'cup')
    is_jug = sub == 'jug'
    has_handles = sub in ('cup', 'jug', 'pot')
    single_handle = sub in ('cup', 'jug')

    max_r = min(W, D) * (0.42 if (has_handles and not single_handle) else 0.45)
    wall = max(0.008, max_r * 0.12)

    if is_bowl:
        outer = [
            (0.0, 0.0),
            (max_r * 0.56, 0.0),
            (max_r * 0.62, H * 0.06),
            (max_r * 0.84, H * 0.28),
            (max_r * 0.96, H * 0.62),
            (max_r * 1.00, H * 0.88),
            (max_r * 1.03, H * 0.96),
            (max_r * 0.97, H * 1.00),
        ]
        inner = [
            (max_r * 0.88, H * 0.96),
            (max_r * 0.84, H * 0.64),
            (max_r * 0.70, H * 0.30),
            (max_r * 0.48, H * 0.12),
            (0.0, H * 0.10),
        ]
    elif is_jug:
        # Narrow-necked pitcher silhouette with pinched pouring lip at +X
        outer = [
            (0.0, 0.0),
            (max_r * 0.52, 0.0),
            (max_r * 0.56, H * 0.05),
            (max_r * 0.84, H * 0.26),
            (max_r * 0.98, H * 0.46),
            (max_r * 0.88, H * 0.64),
            (max_r * 0.52, H * 0.76),
            (max_r * 0.42, H * 0.86),
            (max_r * 0.46, H * 0.95),
            (max_r * 0.52, H * 0.99),
            (max_r * 0.47, H * 1.00),
        ]
        inner = [
            (max_r * 0.38, H * 0.97),
            (max_r * 0.34, H * 0.84),
            (max_r * 0.44, H * 0.74),
            (max_r * 0.82, H * 0.48),
            (max_r * 0.46, H * 0.10),
            (0.0, H * 0.08),
        ]
    else:
        # Classic graceful amphora / storage jar silhouette with subtle turned shoulder rings
        outer = [
            (0.0, 0.0),
            (max_r * 0.48, 0.0),
            (max_r * 0.52, H * 0.045),
            (max_r * 0.49, H * 0.07),
            (max_r * 0.72, H * 0.22),
            (max_r * 0.94, H * 0.42),
            (max_r * 1.00, H * 0.56),
            (max_r * 0.93, H * 0.68),
            (max_r * 0.72, H * 0.76),
            (max_r * 0.50, H * 0.82),
            (max_r * 0.46, H * 0.89),
            (max_r * 0.53, H * 0.95),
            (max_r * 0.58, H * 0.985),
            (max_r * 0.53, H * 1.00),
        ]
        inner = [
            (max_r * 0.42, H * 0.98),
            (max_r * 0.37, H * 0.86),
            (max_r * 0.58, H * 0.74),
            (max_r * 0.84, H * 0.54),
            (max_r * 0.78, H * 0.36),
            (max_r * 0.45, H * 0.12),
            (0.0, H * 0.08),
        ]

    profile = outer + inner
    vessel = create_lathe_z('PotVessel', profile, segs=36, closed_loop=False)
    register_part(vessel, mat_body, parts, smooth=True)

    # Pouring spout projecting cleanly at +X rim for jugs
    if is_jug:
        bm_sp = bmesh.new()
        sp_len = max_r * 0.46
        sp_w0 = max_r * 0.24
        sp_w1 = max_r * 0.09
        sp_z0 = H * 0.89
        sp_z1 = H * 1.01
        sp_t = wall * 0.72
        sp_n = 7
        o_rows, i_rows = [], []
        for k in range(sp_n):
            u = k / (sp_n - 1)
            x = max_r * 0.38 + u * sp_len
            wy = sp_w0 * (1.0 - u) + sp_w1 * u
            z_bot = sp_z0 + u * (sp_z1 - sp_z0) * 0.78
            z_top = H * 0.98 + u * (sp_z1 - H * 0.98)
            o_row = [
                bm_sp.verts.new((x, -wy, z_top)),
                bm_sp.verts.new((x, -wy * 0.55, z_bot)),
                bm_sp.verts.new((x, 0.0, z_bot - sp_t * 0.4)),
                bm_sp.verts.new((x, wy * 0.55, z_bot)),
                bm_sp.verts.new((x, wy, z_top)),
            ]
            i_row = [
                bm_sp.verts.new((x, -wy + sp_t * 0.65, z_top)),
                bm_sp.verts.new((x, -wy * 0.42, z_bot + sp_t * 0.65)),
                bm_sp.verts.new((x, 0.0, z_bot + sp_t * 0.35)),
                bm_sp.verts.new((x, wy * 0.42, z_bot + sp_t * 0.65)),
                bm_sp.verts.new((x, wy - sp_t * 0.65, z_top)),
            ]
            o_rows.append(o_row)
            i_rows.append(i_row)
        for k in range(sp_n - 1):
            for j in range(4):
                bm_sp.faces.new((o_rows[k][j], o_rows[k + 1][j], o_rows[k + 1][j + 1], o_rows[k][j + 1]))
                bm_sp.faces.new((i_rows[k][j], i_rows[k][j + 1], i_rows[k + 1][j + 1], i_rows[k + 1][j]))
            bm_sp.faces.new((o_rows[k][0], i_rows[k][0], i_rows[k + 1][0], o_rows[k + 1][0]))
            bm_sp.faces.new((o_rows[k][-1], o_rows[k + 1][-1], i_rows[k + 1][-1], i_rows[k][-1]))
        for j in range(4):
            bm_sp.faces.new((o_rows[-1][j], i_rows[-1][j], i_rows[-1][j + 1], o_rows[-1][j + 1]))
        spout = make_mesh_from_bm('JugSpout', bm_sp)
        register_part(spout, mat_body, parts, smooth=True)

    # Decorative turned shoulder bead ring on amphora/jars/jugs
    if not is_bowl:
        bead = create_torus('ShoulderBead', max_r * (0.52 if is_jug else 0.72), wall * 0.35,
                            maj_segs=32, min_segs=8, loc=(0, 0, H * 0.76))
        register_part(bead, mat_body, parts, smooth=True)

    # Sculpted curved loop handles (smooth cubic Bezier arch from neck to shoulder)
    if has_handles:
        sides_to_add = [-1] if is_jug else ([1] if single_handle else [-1, 1])
        h_rad = max(0.007, max_r * 0.10)
        for sgn in sides_to_add:
            p0 = Vector((sgn * max_r * (0.42 if is_jug else 0.45), 0.0, H * 0.89))
            p1 = Vector((sgn * max_r * 1.18, 0.0, H * 0.96))
            p2 = Vector((sgn * max_r * 1.24, 0.0, H * 0.64))
            p3 = Vector((sgn * max_r * 0.88, 0.0, H * 0.54))
            pts = []
            for k in range(15):
                u = k / 14.0
                om = 1.0 - u
                pt = (om ** 3) * p0 + 3 * (om ** 2) * u * p1 + 3 * om * (u ** 2) * p2 + (u ** 3) * p3
                pts.append((pt.x, pt.y, pt.z))
            handle = create_tube(f'PotHandle_{sgn}', pts, h_rad, sides=10, cyclic=False, cap_ends=True, oval_ratio=0.68)
            register_part(handle, mat_handle, parts, smooth=True)

    grip_x = -max_r * 1.06 if is_jug else (max_r * 1.06 if has_handles else 0.0)
    grip = [round(grip_x, 4), round(H * 0.74, 4), 0.0]
    return parts, grip


def build_basket(spec, dims):
    """Flared woven reed harvest basket with warp ribs, undulating braided weft rings, rim, and arched handle."""
    W, H, D = dims
    parts = []
    mat_reed = pick_spec_material(spec, ('body', 'reed', 'weft', 'warp'), 'reed')
    mat_rim = pick_spec_material(spec, ('rim', 'handle', 'binding', 'trim'), 'wood')

    has_handle = 'tray' not in (spec.get('label') or '').lower()
    body_h = H * (0.62 if has_handle else 0.96)
    rx_bot, ry_bot = W * 0.33, D * 0.33
    rx_top, ry_top = W * 0.48, D * 0.48
    strand_r = max(0.005, min(W, D) * 0.022)

    # Woven flat base disc
    base = create_cylinder('BasketBase', rx_bot * 1.02, rx_bot * 1.04, strand_r * 2.2, segs=24,
                           loc=(0, 0, strand_r * 1.1), bevel=strand_r * 0.4)
    base.scale = Vector((1.0, ry_bot / max(1e-5, rx_bot), 1.0))
    register_part(base, mat_reed, parts, smooth=True)

    # 16 radial vertical warp ribs flaring outward
    n_ribs = 16
    for i in range(n_ribs):
        ang = 2.0 * math.pi * i / n_ribs
        ca, sa = math.cos(ang), math.sin(ang)
        pts = []
        for k in range(8):
            u = k / 7.0
            flare = math.sin(u * math.pi * 0.5) ** 0.85
            rx = rx_bot + (rx_top - rx_bot) * flare
            ry = ry_bot + (ry_top - ry_bot) * flare
            pts.append((rx * ca, ry * sa, strand_r * 1.2 + u * (body_h - strand_r * 1.6)))
        rib = create_tube(f'WarpRib_{i}', pts, strand_r * 0.65, sides=6, cyclic=False, cap_ends=True)
        register_part(rib, mat_rim, parts, smooth=True)

    # 10 stacked alternating undulating horizontal weft rings
    n_rings = 10
    ring_segs = n_ribs * 2
    for r_idx in range(n_rings):
        u = (r_idx + 0.5) / n_rings
        flare = math.sin(u * math.pi * 0.5) ** 0.85
        rx = rx_bot + (rx_top - rx_bot) * flare
        ry = ry_bot + (ry_top - ry_bot) * flare
        z = strand_r * 1.8 + u * (body_h - strand_r * 2.4)
        pts = []
        for j in range(ring_segs):
            ang = 2.0 * math.pi * j / ring_segs
            # Alternating over-under wave around warp ribs
            wave = (1 if ((j + r_idx) % 2 == 0) else -1) * strand_r * 0.52
            pts.append(((rx + wave) * math.cos(ang), (ry + wave) * math.sin(ang), z))
        weft = create_tube(f'WeftRing_{r_idx}', pts, strand_r * 0.88, sides=6, cyclic=True)
        register_part(weft, mat_reed, parts, smooth=True)

    # Thick braided rolled rim collar
    rim_pts = []
    for j in range(36):
        ang = 2.0 * math.pi * j / 36
        rim_pts.append((rx_top * math.cos(ang), ry_top * math.sin(ang), body_h))
    rim = create_tube('BasketRim', rim_pts, strand_r * 1.65, sides=10, cyclic=True)
    register_part(rim, mat_rim, parts, smooth=True)

    # Arched twisted carrying handle anchored with lashings at +/-X
    if has_handle:
        h_pts = []
        for k in range(19):
            a = math.pi * k / 18.0
            hx = rx_top * 0.98 * math.cos(a)
            hz = body_h + (H - body_h - strand_r * 1.5) * math.sin(a)
            h_pts.append((hx, 0.0, hz))
        handle = create_tube('BasketHandle', h_pts, strand_r * 1.38, sides=8, cyclic=False, cap_ends=True)
        register_part(handle, mat_rim, parts, smooth=True)
        for sgn in (-1, 1):
            lash = create_torus(f'HandleLash_{sgn}', strand_r * 2.1, strand_r * 0.58, maj_segs=14, min_segs=6,
                                loc=(sgn * rx_top * 0.98, 0.0, body_h), rot=(math.pi * 0.5, 0, 0))
            register_part(lash, mat_reed, parts, smooth=True)

    grip = [0.0, round(H - strand_r * 2.0 if has_handle else body_h, 4), 0.0]
    return parts, grip


def build_trap(spec, dims):
    """Authentic Figure-4 wooden deadfall trigger + angled flat stone slab + pegged cordage snare loop."""
    W, H, D = dims
    parts = []
    mat_wood = pick_spec_material(spec, ('frame', 'trigger', 'wood', 'stick'), 'wood')
    mat_stone = pick_spec_material(spec, ('weight', 'slab', 'stone', 'body'), 'stone')
    mat_cord = pick_spec_material(spec, ('snare', 'cord', 'rope', 'binding'), 'cord')

    # Angled flat stone deadfall slab touching ground cleanly on its left (-X) bottom edge
    tilt = math.radians(34.0)
    slab_len = W * 0.72
    slab_d = D * 0.68
    slab_t = max(0.025, H * 0.13)

    # Clean chiseled beveled flat stone slab (zero mid-edge crease artifacts)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector((slab_len, slab_d, slab_t)), verts=bm.verts)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=slab_t * 0.24, segments=2, profile=0.5, affect='EDGES', clamp_overlap=True)
    slab = make_mesh_from_bm('DeadfallSlab', bm)
    slab.rotation_euler = Euler((0, -tilt, 0), 'XYZ')
    # Compute exact Z lift so lowest rotated corner touches Z=0
    c_half = Vector((-slab_len * 0.5, 0.0, -slab_t * 0.5))
    c_rot = slab.rotation_euler.to_matrix() @ c_half
    slab_cx = -W * 0.06
    slab_cz = -c_rot.z
    slab.location = Vector((slab_cx, 0.0, slab_cz))
    register_part(slab, mat_stone, parts, smooth=True)

    # Calculate underside point on stone slab at x = +slab_len * 0.28 (right side propped up)
    rot_m = slab.rotation_euler.to_matrix()
    prop_world = Vector((slab_cx, 0.0, slab_cz)) + (rot_m @ Vector((slab_len * 0.28, 0.0, -slab_t * 0.5)))

    stick_r = max(0.008, min(W, H) * 0.024)
    # 1. Vertical upright stick standing cleanly at x = prop_world.x - W*0.055, z = 0 .. upright_h
    ux = prop_world.x - W * 0.055
    upright_h = prop_world.z * 0.80
    p_up_bot = Vector((ux, 0.0, 0.0))
    p_up_top = Vector((ux, 0.0, upright_h))
    upright = create_stick_between('TriggerUpright', p_up_bot, p_up_top, stick_r * 1.1, stick_r * 0.88, segs=10)
    register_part(upright, mat_wood, parts, smooth=True)

    # 2. Diagonal release lever resting on upright tip (p_up_top), propping stone underside, sloping down-left to bait stick
    bait_z = upright_h * 0.44
    p_bait_catch = Vector((ux - W * 0.20, 0.0, bait_z))
    t_slab = (prop_world.z - bait_z) / max(1e-4, (p_up_top.z - bait_z))
    p_diag_end = p_bait_catch + (p_up_top - p_bait_catch) * min(1.36, max(1.16, t_slab))
    diag = create_stick_between('TriggerDiagonal', p_bait_catch, p_diag_end, stick_r * 0.92, stick_r * 0.88, segs=10)
    register_part(diag, mat_wood, parts, smooth=True)

    # 3. Truly horizontal bait stick notched across upright at z = bait_z
    p_bait_l = Vector((p_bait_catch.x - stick_r * 2.5, stick_r * 0.85, bait_z))
    p_bait_r = Vector((ux + W * 0.16, stick_r * 0.85, bait_z))
    bait = create_stick_between('TriggerBaitStick', p_bait_l, p_bait_r, stick_r * 0.84, stick_r * 0.74, segs=10)
    register_part(bait, mat_wood, parts, smooth=True)

    # Small notched lashing collar / trigger cross-notch accent
    notch_ring = create_torus('TriggerNotchWrap', stick_r * 1.4, stick_r * 0.35, maj_segs=12, min_segs=6,
                              loc=(ux, stick_r * 0.4, p_bait_catch.z))
    register_part(notch_ring, mat_cord, parts, smooth=True)

    # 4. Pegged wooden anchor stake & coiled cordage snare loop resting on ground in front (+X/+Y)
    peg_x = ux + W * 0.18
    peg_y = D * 0.24
    peg = create_cylinder('SnarePeg', stick_r * 0.75, stick_r * 1.05, H * 0.22, segs=10,
                          loc=(peg_x, peg_y, H * 0.10), rot=(0.12, -0.15, 0))
    register_part(peg, mat_wood, parts, smooth=True)

    loop_r = min(W, D) * 0.14
    snare_r = max(0.003, stick_r * 0.36)
    snare = create_torus('SnareLoop', loop_r, snare_r, maj_segs=26, min_segs=8,
                         loc=(ux + W * 0.08, D * 0.26, snare_r * 1.1))
    register_part(snare, mat_cord, parts, smooth=True)

    tether = create_tube(
        'SnareTether',
        [
            (peg_x, peg_y, H * 0.14),
            (peg_x - W * 0.04, D * 0.27, H * 0.07),
            (ux + W * 0.08 + loop_r * 0.8, D * 0.26, snare_r * 1.4),
        ],
        snare_r,
        sides=7,
    )
    register_part(tether, mat_cord, parts, smooth=True)

    grip = [round(ux, 4), round(upright_h * 0.5, 4), 0.0]
    return parts, grip


def build_raft(spec, dims):
    """Differentiated watercraft & haulers: hollowed dugout canoe/boat, curved wooden sled/travois, or lashed 6-log raft."""
    W, H, D = dims
    parts = []
    sub = match_subkind(spec, [
        ('canoe', ('canoe', 'boat', 'dugout', 'kayak', 'skiff', 'coracle')),
        ('sled', ('sled', 'sledge', 'travois', 'toboggan')),
    ], 'raft')

    if sub == 'canoe':
        mat_hull = pick_spec_material(spec, ('body', 'hull', 'wood', 'log', 'timber'), 'hardwood')
        mat_trim = pick_spec_material(spec, ('trim', 'gunwale', 'thwart', 'paddle', 'frame'), 'wood')
        mat_bind = pick_spec_material(spec, ('binding', 'lashing', 'cord', 'rope'), 'cord')

        rot_90 = D > W * 1.15
        L = D if rot_90 else W
        B = W if rot_90 else D

        # Hollowed tapered dugout hull along X (-L/2..+L/2), beam along Y (-B/2..+B/2), height Z (0..H)
        u_n = 19
        v_n = 9  # -1 (port gunwale) .. 0 (keel) .. +1 (starboard gunwale)
        wall_t = max(0.018, B * 0.068)
        bm = bmesh.new()
        outer_g, inner_g = [], []
        port_gun, stbd_gun = [], []

        for ui in range(u_n):
            u = (ui / (u_n - 1)) * 2.0 - 1.0  # -1 stern .. +1 bow
            au = abs(u)
            x = u * L * 0.5
            beam_f = max(0.035, (max(0.0, 1.0 - au ** 2.15)) ** 0.72)
            half_b = B * 0.5 * beam_f
            z_keel = H * 0.24 * (au ** 2.8)
            z_gun = H * (0.76 + 0.24 * (au ** 2.1))
            hull_h = max(wall_t * 1.6, z_gun - z_keel)

            o_row, i_row = [], []
            for vi in range(v_n):
                v = (vi / (v_n - 1)) * 2.0 - 1.0  # -1..+1
                av = abs(v)
                # U-shaped canoe hull cross section with flat grounded belly and flared sides
                y_out = v * half_b * (0.72 + 0.28 * (av ** 0.55))
                z_out = z_keel + hull_h * (av ** 2.15)
                o_row.append(bm.verts.new((x, y_out, z_out)))

                # Inner carved cockpit cavity (thicker at solid bow/stern stems)
                stem_fill = max(0.0, (au - 0.78) / 0.22)
                y_in = y_out * max(0.18, (1.0 - wall_t / max(half_b, wall_t * 1.25)) * (1.0 - stem_fill * 0.65))
                z_in = min(z_gun - wall_t * 0.2, z_out + wall_t * (1.15 - 0.85 * av) + stem_fill * hull_h * 0.45)
                i_row.append(bm.verts.new((x, y_in, z_in)))
            outer_g.append(o_row)
            inner_g.append(i_row)
            port_gun.append((x, -half_b, z_gun))
            stbd_gun.append((x, half_b, z_gun))

        for ui in range(u_n - 1):
            for vi in range(v_n - 1):
                bm.faces.new((outer_g[ui][vi], outer_g[ui + 1][vi], outer_g[ui + 1][vi + 1], outer_g[ui][vi + 1]))
                bm.faces.new((inner_g[ui][vi], inner_g[ui][vi + 1], inner_g[ui + 1][vi + 1], inner_g[ui + 1][vi]))
            # Stitch port & starboard gunwale rims
            bm.faces.new((outer_g[ui][0], inner_g[ui][0], inner_g[ui + 1][0], outer_g[ui + 1][0]))
            bm.faces.new((outer_g[ui][-1], outer_g[ui + 1][-1], inner_g[ui + 1][-1], inner_g[ui][-1]))
        # Stitch bow & stern stem ends
        for vi in range(v_n - 1):
            bm.faces.new((outer_g[0][vi], outer_g[0][vi + 1], inner_g[0][vi + 1], inner_g[0][vi]))
            bm.faces.new((outer_g[-1][vi], inner_g[-1][vi], inner_g[-1][vi + 1], outer_g[-1][vi + 1]))

        hull = make_mesh_from_bm('DugoutHull', bm)
        register_part(hull, mat_hull, parts, smooth=True)

        # Rolled gunwale rails along port and starboard edges
        rail_r = max(0.009, wall_t * 0.56)
        register_part(create_tube('PortGunwale', port_gun, rail_r, sides=8), mat_trim, parts, smooth=True)
        register_part(create_tube('StbdGunwale', stbd_gun, rail_r, sides=8), mat_trim, parts, smooth=True)

        # 3 transverse wooden thwarts (benches) mortised across interior
        thwart_t = max(0.016, H * 0.065)
        thwart_w = max(0.075, L * 0.055)
        for idx_t, uf in enumerate((-0.34, 0.0, 0.34)):
            tx = uf * L * 0.5
            bf = (max(0.0, 1.0 - abs(uf) ** 2.15)) ** 0.72
            span_y = B * bf * 0.94
            tz = H * (0.64 + 0.14 * (abs(uf) ** 2.1))
            thwart = create_box(f'CanoeThwart_{idx_t}', (thwart_w, span_y, thwart_t),
                                loc=(tx, 0.0, tz), bevel=thwart_t * 0.22)
            register_part(thwart, mat_trim, parts, smooth=True)

        # Bow and stern deck plates
        for sgn, nm in [(-1, 'SternDeck'), (1, 'BowDeck')]:
            dx = sgn * L * 0.41
            deck = create_box(nm, (L * 0.11, B * 0.26, thwart_t * 0.85),
                              loc=(dx, 0.0, H * 0.84), bevel=thwart_t * 0.18)
            register_part(deck, mat_trim, parts, smooth=True)

        # Carved wooden canoe paddle resting diagonally across center & stern thwarts
        pad_z = H * 0.72
        pad_r = max(0.011, B * 0.024)
        p_shaft = create_stick_between('CanoePaddleShaft',
                                       (-L * 0.34, -B * 0.12, pad_z),
                                       (L * 0.14, B * 0.14, pad_z + H * 0.04),
                                       pad_r, pad_r * 0.92, segs=10)
        register_part(p_shaft, mat_trim, parts, smooth=True)
        p_ang = math.atan2(B * 0.26, L * 0.48)
        p_blade = create_box('CanoePaddleBlade', (L * 0.20, B * 0.18, pad_r * 0.85),
                             loc=(L * 0.22, B * 0.18, pad_z + H * 0.05),
                             rot=(0, 0, p_ang), bevel=pad_r * 0.35)
        register_part(p_blade, mat_trim, parts, smooth=True)
        # T-grip on paddle handle end
        t_grip = create_cylinder('PaddleTGrip', pad_r * 0.95, pad_r * 0.95, B * 0.14, segs=10,
                                 loc=(-L * 0.34, -B * 0.12, pad_z), rot=(math.pi * 0.5, 0, p_ang), bevel=pad_r * 0.2)
        register_part(t_grip, mat_trim, parts, smooth=True)

        if rot_90:
            rotate_parts_euler(parts, (0.0, 0.0, math.pi * 0.5))
        return parts, [0.0, round(H * 0.72, 4), 0.0]

    if sub == 'sled':
        mat_wood = pick_spec_material(spec, ('body', 'runner', 'frame', 'wood'), 'hardwood')
        mat_slat = pick_spec_material(spec, ('deck', 'slat', 'plank', 'trim'), 'wood')
        mat_rope = pick_spec_material(spec, ('rope', 'cord', 'binding', 'lashing', 'pull'), 'cord')

        rot_90 = D > W * 1.15
        L = D if rot_90 else W
        B = W if rot_90 else D

        runner_y = B * 0.38
        runner_r = max(0.012, min(H * 0.085, B * 0.048))
        bed_z = H * 0.56

        # Twin curved wooden ski runners sweeping smoothly upward at +X front prow
        for sgn in (-1, 1):
            ry = sgn * runner_y
            r_pts = []
            # Flat grounded base from -0.46L to +0.20L
            for k in range(8):
                u = k / 7.0
                r_pts.append((-L * 0.46 + u * (L * 0.66), ry, runner_r))
            # Sweeping curved front ski upturn from +0.20L to +0.46L rising to H*0.86
            for k in range(1, 12):
                t = k / 11.0
                ang = t * math.pi * 0.62
                rx = L * 0.20 + L * 0.27 * math.sin(ang)
                rz = runner_r + (H * 0.86 - runner_r) * (1.0 - math.cos(ang)) * 0.76
                r_pts.append((rx, ry, rz))
            runner = create_tube(f'SledRunner_{sgn}', r_pts, runner_r, sides=8, oval_ratio=0.58)
            register_part(runner, mat_wood, parts, smooth=True)

            # Longitudinal upper bed rail
            rail = create_box(f'SledBedRail_{sgn}', (L * 0.68, runner_r * 1.35, runner_r * 1.25),
                              loc=(-L * 0.11, ry, bed_z), bevel=runner_r * 0.22)
            register_part(rail, mat_wood, parts, smooth=True)

            # 3 vertical mortised stanchions supporting bed rail from runner
            for st_i, sx in enumerate((-L * 0.38, -L * 0.12, L * 0.14)):
                st = create_box(f'SledStanchion_{sgn}_{st_i}', (runner_r * 1.25, runner_r * 1.15, bed_z - runner_r),
                                loc=(sx, ry, (bed_z + runner_r) * 0.5), bevel=runner_r * 0.18)
                register_part(st, mat_wood, parts, smooth=True)
                lash = create_torus(f'SledLash_{sgn}_{st_i}', runner_r * 1.25, runner_r * 0.28, maj_segs=12, min_segs=6,
                                    loc=(sx, ry, bed_z))
                register_part(lash, mat_rope, parts, smooth=True)

        # 7 beveled transverse wooden deck cross-slats lashed across the bed rails
        n_slats = 7
        slat_w = (L * 0.64) / n_slats * 0.72
        slat_t = max(0.010, runner_r * 0.68)
        slat_z = bed_z + runner_r * 0.65 + slat_t * 0.5
        for i in range(n_slats):
            u = i / (n_slats - 1)
            sx = -L * 0.41 + u * (L * 0.60)
            slat = create_box(f'SledSlat_{i}', (slat_w, B * 0.94, slat_t),
                              loc=(sx, 0.0, slat_z), bevel=slat_t * 0.2)
            register_part(slat, mat_slat, parts, smooth=True)

        # Front wooden bumper crossbar connecting the two upturned runner tips
        front_x = L * 0.43
        front_z = H * 0.78
        fbar = create_cylinder('SledFrontBar', runner_r * 0.85, runner_r * 0.85, B * 0.86, segs=12,
                               loc=(front_x, 0.0, front_z), rot=(math.pi * 0.5, 0, 0), bevel=runner_r * 0.18)
        register_part(fbar, mat_wood, parts, smooth=True)

        # Braided hemp pull-rope loop attached to front crossbar tips
        rope_r = max(0.005, runner_r * 0.38)
        pull_pts = [
            (front_x, -runner_y * 0.85, front_z),
            (front_x + L * 0.07, -runner_y * 0.50, front_z * 0.82),
            (front_x + L * 0.11, 0.0, front_z * 0.72),
            (front_x + L * 0.07, runner_y * 0.50, front_z * 0.82),
            (front_x, runner_y * 0.85, front_z),
        ]
        pull_rope = create_tube('SledPullRope', pull_pts, rope_r, sides=8)
        register_part(pull_rope, mat_rope, parts, smooth=True)

        if rot_90:
            rotate_parts_euler(parts, (0.0, 0.0, math.pi * 0.5))
        return parts, [round(L * 0.42 if not rot_90 else 0.0, 4), round(front_z, 4), 0.0]

    mat_bark = pick_spec_material(spec, ('body', 'log', 'timber', 'hull'), 'bark')
    mat_beam = pick_spec_material(spec, ('frame', 'beam', 'crossbeam', 'deck'), 'wood')
    mat_rope = pick_spec_material(spec, ('binding', 'lashing', 'rope', 'cord'), 'cord')

    n_logs = 6
    raft_len = max(W, D)
    raft_w = min(W, D)
    log_r = min(raft_w / (n_logs * 2.05), H * 0.34)
    spacing = (raft_w - log_r * 2.0) / max(1, n_logs - 1)

    # Logs run along X (bow at +X, stern at -X)
    log_ys = []
    for i in range(n_logs):
        ly = -raft_w * 0.5 + log_r + i * spacing
        log_ys.append(ly)
        r_var = log_r * (0.95 + 0.08 * math.sin(i * 1.7 + 0.4))
        # Main log shaft along X
        shaft_len = raft_len * 0.86
        log = create_cylinder(f'RaftLog_{i}', r_var, r_var * 0.96, shaft_len, segs=16,
                              loc=(-raft_len * 0.04, ly, r_var), rot=(0, math.pi * 0.5, 0), bevel=r_var * 0.12)
        register_part(log, mat_bark, parts, smooth=True)

        # Chamfered prow nose cone at +X bow
        prow_len = raft_len * 0.11
        prow = create_cylinder(f'RaftProw_{i}', r_var * 0.96, r_var * 0.48, prow_len, segs=16,
                               loc=(shaft_len * 0.5 - raft_len * 0.04 + prow_len * 0.48, ly, r_var),
                               rot=(0, math.pi * 0.5, 0))
        register_part(prow, 'endgrain', parts, smooth=True)

        # Cut end-grain stern cap at -X
        cap = create_cylinder(f'RaftStern_{i}', r_var * 0.92, r_var * 0.92, 0.008, segs=14,
                              loc=(-shaft_len * 0.5 - raft_len * 0.04, ly, r_var), rot=(0, math.pi * 0.5, 0))
        register_part(cap, 'endgrain', parts, smooth=True)

    # 2 sturdy transverse hardwood cross-beams across top of logs
    beam_h = log_r * 0.68
    beam_w = log_r * 0.88
    beam_xs = [-raft_len * 0.28, raft_len * 0.26]
    beam_z = log_r * 2.0 + beam_h * 0.42
    for b_idx, bx in enumerate(beam_xs):
        beam = create_box(f'CrossBeam_{b_idx}', (beam_w, raft_w * 0.98, beam_h),
                          loc=(bx, 0.0, beam_z), bevel=beam_h * 0.2)
        register_part(beam, mat_beam, parts, smooth=True)

        # Rope lashings binding each log to the cross-beam
        lash_r = max(0.005, log_r * 0.14)
        for i, ly in enumerate(log_ys):
            # Criss-cross lashing loops around log and beam
            for tilt_sgn in (-1, 1):
                loop = create_torus(
                    f'Lashing_{b_idx}_{i}_{tilt_sgn}',
                    log_r * 1.18,
                    lash_r,
                    maj_segs=16,
                    min_segs=6,
                    loc=(bx, ly, log_r * 1.38),
                    rot=(math.pi * 0.5, 0.34 * tilt_sgn, 0),
                    scale=(0.82, 1.0, 1.18),
                )
                register_part(loop, mat_rope, parts, smooth=True)

    # Carved wooden steering paddle resting cleanly across the cross-beams
    pad_z = beam_z + beam_h * 0.5 + log_r * 0.22
    pad_r = max(0.010, log_r * 0.22)
    paddle_shaft = create_stick_between(
        'PaddleShaft',
        (-raft_len * 0.36, -raft_w * 0.20, pad_z),
        (raft_len * 0.16, raft_w * 0.16, pad_z),
        pad_r, pad_r, segs=10,
    )
    register_part(paddle_shaft, mat_beam, parts, smooth=True)
    blade = create_box('PaddleBlade', (raft_len * 0.22, raft_w * 0.15, pad_r * 0.95),
                       loc=(raft_len * 0.24, raft_w * 0.21, pad_z),
                       rot=(0, 0, math.atan2(raft_w * 0.36, raft_len * 0.52)), bevel=pad_r * 0.35)
    register_part(blade, mat_beam, parts, smooth=True)

    grip = [0.0, round(beam_z + beam_h * 0.5, 4), 0.0]
    return parts, grip


def build_clothing(spec, dims):
    """Differentiated wearables: stitched shoulder pouch/satchel, wide-brim woven hat, hide moccasins, or hooded cloak."""
    W, H, D = dims
    parts = []
    sub = match_subkind(spec, [
        ('pouch', ('pouch', 'satchel', 'bag', 'pack', 'knapsack', 'purse')),
        ('hat', ('hat', 'sunhat', 'cap', 'sombrero', 'helm')),
        ('moccasin', ('moccasin', 'moccasins', 'boot', 'boots', 'shoe', 'shoes', 'sandal')),
    ], 'cloak')
    mat_cloth = pick_spec_material(spec, ('body', 'fabric', 'cloth', 'cloak'), 'cloth')
    mat_trim = pick_spec_material(spec, ('trim', 'yoke', 'lining', 'leather', 'body'), 'leather')
    mat_cord = pick_spec_material(spec, ('cord', 'binding', 'tie', 'clasp', 'strap'), 'cord')

    if sub == 'pouch':
        # Stitched leather/cloth shoulder satchel with gusseted body, fold-over front flap, horn toggle clasp, and arched strap
        mat_bag = pick_spec_material(spec, ('body', 'leather', 'cloth', 'bag', 'pouch'), 'leather')
        mat_strap = pick_spec_material(spec, ('strap', 'trim', 'binding', 'leather'), 'hardwood' if mat_bag == 'cloth' else 'leather')
        mat_clasp = pick_spec_material(spec, ('clasp', 'toggle', 'buckle', 'bone', 'bronze'), 'bone')
        mat_ring = pick_spec_material(spec, ('ring', 'metal', 'brass', 'bronze'), 'bronze' if spec_has_metal(spec) else 'bone')

        bag_w = W * 0.90
        bag_d = D * 0.80
        bag_h = H * 0.62
        strap_r = max(0.005, min(W, D) * 0.048)

        # Rounded gusseted bag body standing cleanly on Z=0
        body_bevel = min(bag_d * 0.26, bag_w * 0.10)
        body = create_box('SatchelBody', (bag_w, bag_d, bag_h),
                          loc=(0.0, 0.0, bag_h * 0.5), bevel=body_bevel, segments=3)
        register_part(body, mat_bag, parts, smooth=True)

        # Flush stitched side gusset accent bands embedded cleanly into left/right bag flanks
        for sx in (-1, 1):
            gusset_band = create_box(f'SatchelGusset_{sx}', (bag_w * 0.04, bag_d * 0.72, bag_h * 0.76),
                                     loc=(sx * (bag_w * 0.485), 0.0, bag_h * 0.48), bevel=bag_d * 0.05)
            register_part(gusset_band, mat_strap, parts, smooth=True)

        # Sculpted curved fold-over front flap draping over top and down -Y face
        flap_t = max(0.007, bag_d * 0.12)
        flap_w = bag_w * 0.96
        bm = bmesh.new()
        u_n, v_n = 11, 9
        o_g, i_g = [], []
        for ui in range(u_n):
            u = ui / (u_n - 1)  # 0=back hinge, 0.32=top crest, 1.0=bottom front edge
            if u < 0.35:
                t = u / 0.35
                ang = t * math.pi * 0.5
                fy = bag_d * 0.34 - (bag_d * 0.86) * math.sin(ang)
                fz = bag_h * 0.88 + bag_h * 0.14 * math.sin(ang * 1.6)
            else:
                t = (u - 0.35) / 0.65
                fy = -bag_d * 0.52 - flap_t * 0.45 * math.sin(t * math.pi * 0.7)
                fz = bag_h * 0.94 - t * (bag_h * 0.56)
            # Tapered rounded shield bottom on flap tip
            tip_taper = 1.0 - 0.24 * (max(0.0, (u - 0.65) / 0.35) ** 1.6)
            o_r, i_r = [], []
            for vi in range(v_n):
                vf = (vi / (v_n - 1)) * 2.0 - 1.0
                fx = vf * (flap_w * 0.5) * tip_taper
                # Slight convex drape across width
                drape_y = -abs(vf) * bag_d * 0.04
                o_r.append(bm.verts.new((fx, fy - flap_t * 0.5 + drape_y, fz + flap_t * 0.5 * (1.0 - u))))
                i_r.append(bm.verts.new((fx, fy + flap_t * 0.5 + drape_y, fz - flap_t * 0.5 * (1.0 - u))))
            o_g.append(o_r)
            i_g.append(i_r)
        for ui in range(u_n - 1):
            for vi in range(v_n - 1):
                bm.faces.new((o_g[ui][vi], o_g[ui][vi + 1], o_g[ui + 1][vi + 1], o_g[ui + 1][vi]))
                bm.faces.new((i_g[ui][vi], i_g[ui + 1][vi], i_g[ui + 1][vi + 1], i_g[ui][vi + 1]))
        for ui in range(u_n - 1):
            bm.faces.new((o_g[ui][0], o_g[ui + 1][0], i_g[ui + 1][0], i_g[ui][0]))
            bm.faces.new((o_g[ui][-1], i_g[ui][-1], i_g[ui + 1][-1], o_g[ui + 1][-1]))
        for vi in range(v_n - 1):
            bm.faces.new((o_g[0][vi], i_g[0][vi], i_g[0][vi + 1], o_g[0][vi + 1]))
            bm.faces.new((o_g[-1][vi], o_g[-1][vi + 1], i_g[-1][vi + 1], i_g[-1][vi]))
        flap = make_mesh_from_bm('SatchelFlap', bm)
        register_part(flap, mat_bag, parts, smooth=True)

        # Carved horn/bone toggle bar + braided cord clasp loop centered on -Y front
        clasp_y = -bag_d * 0.56 - flap_t * 0.5
        clasp_z = bag_h * 0.34
        toggle = create_cylinder('SatchelToggle', strap_r * 0.85, strap_r * 0.72, bag_w * 0.22, segs=12,
                                 loc=(0.0, clasp_y - strap_r * 0.6, clasp_z), rot=(0, math.pi * 0.5, 0), bevel=strap_r * 0.25)
        register_part(toggle, mat_clasp, parts, smooth=True)
        cloop = create_torus('ToggleLoop', strap_r * 1.85, strap_r * 0.38, maj_segs=16, min_segs=6,
                             loc=(0.0, clasp_y - strap_r * 0.2, clasp_z + strap_r * 1.1), rot=(math.pi * 0.5, 0, 0),
                             scale=(0.65, 1.0, 1.35))
        register_part(cloop, mat_cord, parts, smooth=True)

        # Twin bronze/iron side D-rings & leather anchor tabs at +/-X upper sides
        ring_r = max(0.008, bag_d * 0.14)
        for sgn in (-1, 1):
            tab = create_box(f'StrapTab_{sgn}', (flap_t * 1.2, bag_d * 0.26, bag_h * 0.16),
                             loc=(sgn * (bag_w * 0.49), 0.0, bag_h * 0.80), bevel=flap_t * 0.2)
            register_part(tab, mat_strap, parts, smooth=True)
            dring = create_torus(f'SideRing_{sgn}', ring_r, ring_r * 0.26, maj_segs=18, min_segs=7,
                                 loc=(sgn * (bag_w * 0.51), 0.0, bag_h * 0.88), rot=(0, math.pi * 0.5, 0))
            register_part(dring, mat_ring, parts, smooth=True)

        # Arched flat leather shoulder strap rising cleanly between the two D-rings
        strap_pts = []
        strap_span = bag_w * 0.51
        strap_arch_h = H - bag_h * 0.88 - strap_r
        for k in range(21):
            a = math.pi * k / 20.0
            sx = strap_span * math.cos(a)
            sz = bag_h * 0.88 + strap_arch_h * math.sin(a)
            strap_pts.append((sx, 0.0, sz))
        strap = create_tube('ShoulderStrap', strap_pts, strap_r * 1.35, sides=8, oval_ratio=0.36)
        register_part(strap, mat_strap, parts, smooth=True)

        return parts, [0.0, round(H * 0.94, 4), 0.0]

    if sub == 'hat':
        # Woven wide-brim conical/domed straw or reed hat with braided coil texture and leather hatband
        mat_straw = pick_spec_material(spec, ('body', 'straw', 'reed', 'grass', 'hat', 'woven'), 'reed')
        mat_band = pick_spec_material(spec, ('band', 'trim', 'leather', 'ribbon', 'cloth'), 'leather')

        r_brim = min(W, D) * 0.50
        r_crown = r_brim * 0.50
        brim_h = H * 0.30
        wall = max(0.006, r_brim * 0.045)

        # Double-walled revolved hat shell (wide gentle brim sweeping up into conical-domed crown)
        outer = [
            (r_brim, wall * 0.6),
            (r_brim * 0.97, brim_h * 0.14),
            (r_brim * 0.82, brim_h * 0.42),
            (r_brim * 0.64, brim_h * 0.72),
            (r_crown * 1.05, brim_h * 0.96),
            (r_crown * 0.96, H * 0.52),
            (r_crown * 0.78, H * 0.76),
            (r_crown * 0.46, H * 0.93),
            (r_crown * 0.18, H * 0.99),
            (0.0, H),
        ]
        inner = [
            (0.0, H - wall * 1.2),
            (r_crown * 0.42, H * 0.89),
            (r_crown * 0.74, H * 0.72),
            (r_crown * 0.90, H * 0.48),
            (r_crown * 0.98, brim_h * 0.84),
            (r_brim * 0.66, brim_h * 0.58),
            (r_brim * 0.84, brim_h * 0.28),
            (r_brim * 0.98, 0.0),
            (r_brim, wall * 0.6),
        ]
        hat_shell = create_lathe_z('WovenHatShell', outer + inner, segs=36, closed_loop=False)
        register_part(hat_shell, mat_straw, parts, smooth=True)

        # Concentric braided reed coil ridges along brim & crown for tactile woven relief
        coil_r = max(0.0035, wall * 0.52)
        coil_levels = [
            (r_brim * 0.99, wall * 0.65),
            (r_brim * 0.84, brim_h * 0.40),
            (r_brim * 0.68, brim_h * 0.67),
            (r_crown * 0.95, H * 0.52),
            (r_crown * 0.84, H * 0.68),
            (r_crown * 0.64, H * 0.84),
            (r_crown * 0.36, H * 0.95),
        ]
        for ci, (cr, cz) in enumerate(coil_levels):
            coil = create_torus(f'HatCoil_{ci}', cr, coil_r * (1.25 if ci == 0 else 0.82),
                                maj_segs=32, min_segs=6, loc=(0.0, 0.0, cz))
            register_part(coil, mat_straw, parts, smooth=True)

        # Contrasting leather hatband + side knot at crown base
        band_z = brim_h * 1.06
        band_h = H * 0.12
        band_r = r_crown * 1.04
        band = create_cylinder('HatBand', band_r * 1.04, band_r * 0.98, band_h, segs=32,
                               loc=(0.0, 0.0, band_z + band_h * 0.42), cap=False)
        # Thicken band cleanly with torus rims
        register_part(band, mat_band, parts, smooth=True)
        band_ring = create_torus('HatBandRoll', band_r * 1.01, band_h * 0.44, maj_segs=32, min_segs=8,
                                 loc=(0.0, 0.0, band_z + band_h * 0.42), scale=(1.0, 1.0, 1.35))
        register_part(band_ring, mat_band, parts, smooth=True)
        knot = create_sphere('HatBandKnot', band_h * 0.48, segs=10, rings=8,
                             loc=(band_r * 1.05, -band_r * 0.20, band_z + band_h * 0.42))
        register_part(knot, mat_band, parts, smooth=True)

        return parts, [0.0, round(H * 0.78, 4), 0.0]

    if sub == 'moccasin':
        # Pair of stitched hide moccasins / boots with curved toe vamp, apron stitching, folded ankle cuff, and rawhide laces
        mat_hide = pick_spec_material(spec, ('body', 'leather', 'hide', 'upper'), 'leather')
        mat_sole = pick_spec_material(spec, ('sole', 'bottom', 'trim'), 'hardwood' if mat_hide == 'cloth' else 'bark')
        mat_lace = pick_spec_material(spec, ('lace', 'cord', 'stitch', 'binding'), 'sinew')

        # Decide pair vs single from W/D ratio
        is_pair = W >= D * 0.62
        offsets = [-W * 0.26, W * 0.26] if is_pair else [0.0]
        foot_w = (W * 0.42) if is_pair else (W * 0.90)
        foot_l = D * 0.94
        cuff_h = H * 0.96

        for idx_f, fx in enumerate(offsets):
            # Foot points toward -Y (front camera view), heel at +Y
            sole_t = max(0.008, H * 0.12)
            # Sculpted foot-shaped sole + lower vamp via layered profile
            bm = bmesh.new()
            segs = 22
            rings = 9
            ring_vs = []
            for ri in range(rings):
                u = ri / (rings - 1)  # 0=ground sole, 0.55=vamp top, 1.0=ankle collar
                z = u * (cuff_h * 0.56)
                ring = []
                for si in range(segs):
                    a = 2.0 * math.pi * si / segs
                    ca, sa = math.cos(a), math.sin(a)
                    # Wider forefoot (-Y, sa < 0), narrower heel (+Y, sa > 0)
                    w_mod = 1.0 + 0.14 * max(0.0, -sa) - 0.16 * max(0.0, sa)
                    # Upper vamp pulls back from toe (-Y) smoothly toward ankle opening
                    toe_pull = 0.0
                    if u > 0.35 and sa < 0.0:
                        toe_pull = ((u - 0.35) / 0.65) * foot_l * 0.36 * (-sa)
                    rx = (foot_w * 0.5) * w_mod * (1.0 - 0.14 * (u ** 1.4))
                    ry = (foot_l * 0.5) * (1.0 - 0.08 * u)
                    px = fx + rx * ca
                    py = ry * sa + toe_pull
                    ring.append(bm.verts.new((px, py, z)))
                ring_vs.append(ring)
            for ri in range(rings - 1):
                for si in range(segs):
                    sn = (si + 1) % segs
                    bm.faces.new((ring_vs[ri][si], ring_vs[ri + 1][si], ring_vs[ri + 1][sn], ring_vs[ri][sn]))
            # Cap bottom sole
            c_bot = bm.verts.new((fx, 0.0, 0.0))
            for si in range(segs):
                sn = (si + 1) % segs
                bm.faces.new((c_bot, ring_vs[0][sn], ring_vs[0][si]))
            # Close instep tongue smoothly inside top ring
            c_top = bm.verts.new((fx, foot_l * 0.16, cuff_h * 0.44))
            for si in range(segs):
                sn = (si + 1) % segs
                bm.faces.new((ring_vs[-1][si], c_top, ring_vs[-1][sn]))
            shoe = make_mesh_from_bm(f'MoccasinBody_{idx_f}', bm)
            register_part(shoe, mat_hide, parts, smooth=True)

            # Raised stitched U-shaped toe apron piping seam
            apron_pts = []
            for k in range(15):
                a = -math.pi * 0.92 + (k / 14.0) * math.pi * 0.84
                ax = fx + (foot_w * 0.34) * math.cos(a)
                ay = -foot_l * 0.06 + (foot_l * 0.34) * math.sin(a)
                az = cuff_h * (0.44 + 0.08 * math.sin(k / 14.0 * math.pi))
                apron_pts.append((ax, ay, az))
            apron = create_tube(f'MoccasinApron_{idx_f}', apron_pts, max(0.0035, foot_w * 0.045), sides=6)
            register_part(apron, mat_lace, parts, smooth=True)

            # Wrapped hollow ankle cuff rising from instep to cuff_h
            ank_r = foot_w * 0.40
            ank_y = foot_l * 0.18
            cuff_prof = [
                (ank_r * 0.96, cuff_h * 0.44),
                (ank_r * 1.02, cuff_h * 0.72),
                (ank_r * 1.12, cuff_h * 0.94),
                (ank_r * 1.06, cuff_h),
                (ank_r * 0.86, cuff_h * 0.98),
                (ank_r * 0.80, cuff_h * 0.50),
            ]
            cuff = create_lathe_z(f'MoccasinCuff_{idx_f}', cuff_prof, segs=22, closed_loop=True)
            cuff.location = Vector((fx, ank_y, 0.0))
            register_part(cuff, mat_hide, parts, smooth=True)

            # Rawhide ankle tie lace + knotted front bow
            lace_r = max(0.003, foot_w * 0.036)
            lace = create_torus(f'MoccasinLace_{idx_f}', ank_r * 1.05, lace_r, maj_segs=22, min_segs=6,
                                loc=(fx, ank_y, cuff_h * 0.72))
            register_part(lace, mat_lace, parts, smooth=True)
            knot = create_sphere(f'LaceKnot_{idx_f}', lace_r * 1.8, segs=10, rings=8,
                                 loc=(fx, ank_y - ank_r * 1.08, cuff_h * 0.72))
            register_part(knot, mat_lace, parts, smooth=True)

        return parts, [0.0, round(H * 0.72, 4), 0.0]

    # Draped Hooded Cloak standing cleanly on its hem (Z = 0 .. H)
    cloak_h = H * 0.77  # Shoulder top at 77% height, hood rises to 100%
    hem_rx = W * 0.46
    hem_ry = D * 0.44
    sh_rx = W * 0.30
    sh_ry = D * 0.25
    neck_r = min(W, D) * 0.145
    cloth_t = max(0.008, min(W, D) * 0.022)

    # Open-front pleated bell cloak mesh (gap at front -Y = -pi/2 so open lapels face viewer!)
    u_steps = 16
    v_steps = 34
    start_ang = -math.pi * 0.42
    end_ang = math.pi * 1.42
    bm = bmesh.new()
    outer_grid = []
    inner_grid = []

    for ui in range(u_steps):
        u = ui / (u_steps - 1)  # 0=hem, 1=collar
        z = u * cloak_h
        # Graceful shoulder curve near top
        if u < 0.78:
            t = u / 0.78
            rx = hem_rx * (1.0 - t) + sh_rx * t
            ry = hem_ry * (1.0 - t) + sh_ry * t
        else:
            t = (u - 0.78) / 0.22
            s = math.sin(t * math.pi * 0.5)
            rx = sh_rx * (1.0 - s) + neck_r * s
            ry = sh_ry * (1.0 - s) + neck_r * 0.92 * s
            z = cloak_h * (0.78 + 0.22 * math.sin(t * math.pi * 0.5))

        pleat_fade = (1.0 - u) ** 1.15
        o_row, i_row = [], []
        for vi in range(v_steps):
            vf = vi / (v_steps - 1)
            # Front slit narrows smoothly toward throat clasp
            slit_narrow = 0.08 * (1.0 - u)
            ang = (start_ang + slit_narrow) + vf * ((end_ang - start_ang) - 2.0 * slit_narrow)
            pleat = 1.0 + pleat_fade * (0.075 * math.sin(ang * 9.0) + 0.035 * math.cos(ang * 5.0 + 0.6))
            ox = rx * pleat * math.cos(ang)
            oy = ry * pleat * math.sin(ang)
            ix = max(0.01, (rx * pleat - cloth_t)) * math.cos(ang)
            iy = max(0.01, (ry * pleat - cloth_t)) * math.sin(ang)
            o_row.append(bm.verts.new((ox, oy, z)))
            i_row.append(bm.verts.new((ix, iy, z)))
        outer_grid.append(o_row)
        inner_grid.append(i_row)

    for ui in range(u_steps - 1):
        for vi in range(v_steps - 1):
            bm.faces.new((outer_grid[ui][vi], outer_grid[ui][vi + 1], outer_grid[ui + 1][vi + 1], outer_grid[ui + 1][vi]))
            bm.faces.new((inner_grid[ui][vi], inner_grid[ui + 1][vi], inner_grid[ui + 1][vi + 1], inner_grid[ui][vi + 1]))
    # Stitch front lapel edges & hem/collar rims for watertight thickness
    for ui in range(u_steps - 1):
        bm.faces.new((outer_grid[ui][0], outer_grid[ui + 1][0], inner_grid[ui + 1][0], inner_grid[ui][0]))
        bm.faces.new((outer_grid[ui][-1], inner_grid[ui][-1], inner_grid[ui + 1][-1], outer_grid[ui + 1][-1]))
    for vi in range(v_steps - 1):
        bm.faces.new((outer_grid[0][vi], inner_grid[0][vi], inner_grid[0][vi + 1], outer_grid[0][vi + 1]))
        bm.faces.new((outer_grid[-1][vi], outer_grid[-1][vi + 1], inner_grid[-1][vi + 1], inner_grid[-1][vi]))

    cloak = make_mesh_from_bm('CloakBody', bm)
    register_part(cloak, mat_cloth, parts, smooth=True)

    # Sculpted domed cowl hood tucked seamlessly into the collar (opening faces front -Y)
    hood_base_z = cloak_h * 0.935
    hood_h = H - hood_base_z
    hood_r = neck_r * 1.32
    bm_h = bmesh.new()
    hu_n, hv_n = 12, 20
    ho_grid, hi_grid = [], []
    for ui in range(hu_n):
        u = ui / (hu_n - 1)  # 0=front rim arch, 1=back crown point
        o_r, i_r = [], []
        for vi in range(hv_n):
            vf = vi / (hv_n - 1)
            arch_a = -0.10 * math.pi + vf * 1.20 * math.pi
            scale_u = math.sin((1.0 - u * 0.82) * math.pi * 0.5)
            rx_h = hood_r * (0.96 * scale_u + 0.10)
            rz_h = hood_h * (0.96 * scale_u + 0.08)
            x = rx_h * math.cos(arch_a)
            z = hood_base_z + rz_h * max(0.0, math.sin(arch_a)) + u * hood_h * 0.04
            y = -hood_r * 0.62 + u * (hood_r * 1.85) - (1.0 - math.sin(max(0.0, min(math.pi, arch_a)))) * hood_r * 0.10
            o_r.append(bm_h.verts.new((x, y, z)))
            i_r.append(bm_h.verts.new((x * 0.88, y + cloth_t * 0.6, max(hood_base_z, z - cloth_t * 0.9))))
        ho_grid.append(o_r)
        hi_grid.append(i_r)
    for ui in range(hu_n - 1):
        for vi in range(hv_n - 1):
            bm_h.faces.new((ho_grid[ui][vi], ho_grid[ui + 1][vi], ho_grid[ui + 1][vi + 1], ho_grid[ui][vi + 1]))
            bm_h.faces.new((hi_grid[ui][vi], hi_grid[ui][vi + 1], hi_grid[ui + 1][vi + 1], hi_grid[ui + 1][vi]))
    for vi in range(hv_n - 1):
        bm_h.faces.new((ho_grid[0][vi], ho_grid[0][vi + 1], hi_grid[0][vi + 1], hi_grid[0][vi]))
        bm_h.faces.new((ho_grid[-1][vi], hi_grid[-1][vi], hi_grid[-1][vi + 1], ho_grid[-1][vi + 1]))
    hood = make_mesh_from_bm('CloakHood', bm_h)
    register_part(hood, mat_cloth, parts, smooth=True)

    # Leather stitched shoulder yoke collar
    yoke = create_torus('ShoulderYoke', neck_r * 1.15, cloth_t * 1.15, maj_segs=28, min_segs=10,
                        loc=(0.0, 0.01, cloak_h * 0.97), scale=(1.15, 1.0, 0.72))
    register_part(yoke, mat_trim, parts, smooth=True)

    # Knotted tie-cord & wooden toggles across the throat (-Y front)
    clasp_z = cloak_h * 0.92
    clasp_y = -neck_r * 1.08
    cord_pts = [
        (-neck_r * 0.55, clasp_y * 0.85, clasp_z + 0.01),
        (-neck_r * 0.20, clasp_y * 1.12, clasp_z - 0.01),
        (neck_r * 0.20, clasp_y * 1.12, clasp_z - 0.01),
        (neck_r * 0.55, clasp_y * 0.85, clasp_z + 0.01),
    ]
    tie = create_tube('CloakTieCord', cord_pts, cloth_t * 0.45, sides=8)
    register_part(tie, mat_cord, parts, smooth=True)
    for sgn in (-1, 1):
        dangle = create_tube(
            f'TieEnd_{sgn}',
            [
                (sgn * neck_r * 0.14, clasp_y * 1.12, clasp_z - 0.01),
                (sgn * neck_r * 0.22, clasp_y * 1.24, clasp_z - H * 0.08),
                (sgn * neck_r * 0.26, clasp_y * 1.26, clasp_z - H * 0.13),
            ],
            cloth_t * 0.36,
            sides=7,
        )
        register_part(dangle, mat_cord, parts, smooth=True)
        toggle = create_sphere(f'CloakToggle_{sgn}', cloth_t * 0.95, segs=10, rings=8,
                               loc=(sgn * neck_r * 0.26, clasp_y * 1.26, clasp_z - H * 0.135))
        register_part(toggle, mat_trim, parts, smooth=True)

    grip = [0.0, round(cloak_h * 0.92, 4), round(-neck_r, 4)]
    return parts, grip


def build_wheel(spec, dims):
    """8-spoke wooden cart wheel standing upright with felloe rim, bored hub, and optional iron tire/bands/rivets when spec includes metal."""
    W, H, D = dims
    parts = []
    has_metal = spec_has_metal(spec)
    mat_wood = pick_spec_material(spec, ('body', 'spokes', 'felloe', 'hub', 'wood'), 'hardwood')
    mat_wood_trim = pick_spec_material(spec, ('trim', 'rim', 'felloe', 'binding', 'wood'), 'wood' if mat_wood == 'hardwood' else 'hardwood')
    mat_iron = pick_spec_material(spec, ('rim', 'tire', 'band', 'metal', 'iron'), 'iron') if has_metal else mat_wood_trim

    # Wheel stands upright in X-Z plane, axle along Y, bottom tangent at Z=0
    outer_r = min(W, H) * 0.5
    tire_t = max(0.008, outer_r * 0.042) if has_metal else 0.0
    felloe_w = max(0.025, outer_r * (0.125 if has_metal else 0.165))
    rim_depth = min(D * 0.58, max(0.035, outer_r * 0.15))
    hub_len = min(D, max(rim_depth * 1.65, outer_r * 0.34))
    hub_r = outer_r * 0.21
    bore_r = hub_r * 0.42
    cz = outer_r

    # 1. Forged iron outer tire band ONLY when spec materials include metal
    if has_metal:
        tire_prof = [
            (outer_r - tire_t, -rim_depth * 0.5),
            (outer_r, -rim_depth * 0.46),
            (outer_r, rim_depth * 0.46),
            (outer_r - tire_t, rim_depth * 0.5),
        ]
        tire = create_lathe_z('IronTire', tire_prof, segs=40, closed_loop=True)
        tire.rotation_euler = Euler((math.pi * 0.5, 0, 0), 'XYZ')
        tire.location = Vector((0, 0, cz))
        register_part(tire, mat_iron, parts, smooth=True)

    # 2. Wooden felloe rim (extends cleanly to outer_r for wood-only wheels)
    r_in = outer_r - tire_t - felloe_w
    r_out = outer_r - tire_t + (0.002 if has_metal else 0.0)
    felloe_prof = [
        (r_in, -rim_depth * 0.46),
        (r_out - (0.0 if has_metal else felloe_w * 0.06), -rim_depth * 0.48),
        (r_out, -rim_depth * 0.40 if not has_metal else -rim_depth * 0.48),
        (r_out, rim_depth * 0.40 if not has_metal else rim_depth * 0.48),
        (r_out - (0.0 if has_metal else felloe_w * 0.06), rim_depth * 0.48),
        (r_in, rim_depth * 0.46),
        (r_in - felloe_w * 0.06, rim_depth * 0.36),
        (r_in - felloe_w * 0.06, -rim_depth * 0.36),
    ]
    felloe = create_lathe_z('WoodFelloe', felloe_prof, segs=40, closed_loop=True)
    felloe.rotation_euler = Euler((math.pi * 0.5, 0, 0), 'XYZ')
    felloe.location = Vector((0, 0, cz))
    register_part(felloe, mat_wood, parts, smooth=True)

    # 3. Turned wooden hub (nave) with true hollow central axle bore
    hub_prof = [
        (bore_r, -hub_len * 0.5),
        (hub_r * 0.72, -hub_len * 0.5),
        (hub_r * 0.88, -hub_len * 0.32),
        (hub_r, -hub_len * 0.14),
        (hub_r, hub_len * 0.14),
        (hub_r * 0.88, hub_len * 0.32),
        (hub_r * 0.72, hub_len * 0.5),
        (bore_r, hub_len * 0.5),
    ]
    hub = create_lathe_z('WheelHub', hub_prof, segs=28, closed_loop=True)
    hub.rotation_euler = Euler((math.pi * 0.5, 0, 0), 'XYZ')
    hub.location = Vector((0, 0, cz))
    register_part(hub, mat_wood, parts, smooth=True)

    # Twin reinforcing bands on the hub ends (iron only if metal; carved wooden collar rings if wood-only)
    if has_metal:
        for sgn in (-1, 1):
            band = create_torus(f'HubBand_{sgn}', hub_r * 0.82, tire_t * 0.85, maj_segs=24, min_segs=8,
                                loc=(0, sgn * hub_len * 0.37, cz), rot=(math.pi * 0.5, 0, 0))
            register_part(band, mat_iron, parts, smooth=True)
    else:
        for sgn in (-1, 1):
            collar = create_torus(f'HubWoodCollar_{sgn}', hub_r * 0.84, max(0.006, outer_r * 0.028), maj_segs=24, min_segs=8,
                                  loc=(0, sgn * hub_len * 0.36, cz), rot=(math.pi * 0.5, 0, 0))
            register_part(collar, mat_wood_trim, parts, smooth=True)

    # 4. 8 tapered wooden spokes mortised cleanly from hub into felloe
    n_spokes = 8
    spoke_r0 = min(rim_depth * 0.30, outer_r * 0.048)
    spoke_r1 = spoke_r0 * 0.76
    for i in range(n_spokes):
        ang = 2.0 * math.pi * i / n_spokes + (math.pi / n_spokes)
        p0 = Vector((math.cos(ang) * (hub_r * 0.82), 0.0, cz + math.sin(ang) * (hub_r * 0.82)))
        p1 = Vector((math.cos(ang) * (r_in + felloe_w * 0.18), 0.0, cz + math.sin(ang) * (r_in + felloe_w * 0.18)))
        spoke = create_stick_between(f'Spoke_{i}', p0, p1, spoke_r0, spoke_r1, segs=12)
        register_part(spoke, mat_wood, parts, smooth=True)

    # 5. 16 iron rivet heads ONLY when spec includes metal (for wood-only wheels, add subtle wooden felloe dowel joints!)
    if has_metal:
        rivet_r = tire_t * 0.65
        for i in range(16):
            ang = 2.0 * math.pi * i / 16
            rx = math.cos(ang) * (outer_r + rivet_r * 0.18)
            rz = cz + math.sin(ang) * (outer_r + rivet_r * 0.18)
            riv = create_sphere(f'TireRivet_{i}', rivet_r, segs=8, rings=6, loc=(rx, 0.0, rz))
            register_part(riv, mat_iron, parts, smooth=True)
    else:
        peg_r = max(0.005, felloe_w * 0.12)
        for i in range(4):
            ang = 2.0 * math.pi * i / 4
            px = math.cos(ang) * (r_in + felloe_w * 0.50)
            pz = cz + math.sin(ang) * (r_in + felloe_w * 0.50)
            peg = create_cylinder(f'FelloePeg_{i}', peg_r, peg_r, rim_depth * 1.02, segs=8,
                                  loc=(px, 0.0, pz), rot=(math.pi * 0.5, 0, 0))
            register_part(peg, 'endgrain', parts, smooth=True)

    grip = [0.0, round(cz, 4), 0.0]
    return parts, grip


def build_tool(spec, dims):
    """Differentiated tools: knife/dagger, hammer/mallet, bone needle/fishhook/awl, frame saw, or hafted axe/adze."""
    W, H, D = dims
    parts = []
    sub = match_subkind(spec, [
        ('knife', ('knife', 'dagger', 'dirk', 'shiv', 'chisel')),
        ('hammer', ('hammer', 'mallet', 'maul', 'sledge', 'club')),
        ('hook', ('fishhook', 'fish_hook', 'hook')),
        ('needle', ('needle', 'bodkin')),
        ('awl', ('awl', 'punch', 'pricker')),
        ('saw', ('saw', 'bowsaw', 'handsaw')),
        ('adze', ('adze', 'hoe', 'mattock')),
    ], 'axe')
    mat_haft = pick_spec_material(spec, ('handle', 'haft', 'shaft', 'wood', 'frame'), 'hardwood')
    mat_head = pick_spec_material(spec, ('head', 'blade', 'edge', 'flint', 'stone', 'iron', 'bone'), 'flint')
    mat_lash = pick_spec_material(spec, ('binding', 'lashing', 'wrap', 'cord', 'leather', 'grip'), 'leather')

    if sub == 'knife':
        # Wrapped hilt + distinct beveled guard + double-beveled tapered blade
        horizontal = W > H * 1.4
        total_l = W if horizontal else H
        b_span = H if horizontal else W
        h_r = max(0.008, min(total_l * 0.052, b_span * 0.32))

        # Ergonomic oval hilt + pommel cap (Z = 0 .. 0.39*L)
        handle = create_cylinder('KnifeHilt', h_r * 0.90, h_r * 1.04, total_l * 0.36, segs=16,
                                 loc=(0, 0, total_l * 0.21), bevel=h_r * 0.22)
        handle.scale = Vector((1.22, 0.76, 1.0))
        register_part(handle, mat_haft, parts, smooth=True)
        pommel = create_sphere('KnifePommel', h_r * 1.12, segs=14, rings=10,
                               loc=(0, 0, total_l * 0.032), scale=(1.22, 0.78, 0.65))
        register_part(pommel, mat_lash, parts, smooth=True)
        # Spiral leather grip wraps along hilt
        for k in range(6):
            zk = total_l * (0.09 + k * 0.046)
            wrap = create_torus(f'HiltWrap_{k}', h_r * 1.02, h_r * 0.16, maj_segs=18, min_segs=6,
                                loc=(0, 0, zk), scale=(1.22, 0.78, 1.0))
            register_part(wrap, mat_lash, parts, smooth=True)

        # Distinct beveled cross-guard / bolster collar at Z = 0.40*L
        guard_w = max(h_r * 3.8, b_span * 0.92)
        guard_mat = ('bronze' if (spec_has_metal(spec) and mat_head not in ('flint', 'stone')) else mat_lash)
        guard = create_box('KnifeGuard', (guard_w, h_r * 1.65, total_l * 0.042),
                           loc=(0, 0, total_l * 0.405), bevel=h_r * 0.26)
        register_part(guard, guard_mat, parts, smooth=True)

        # Double-beveled diamond-section tapered blade (Z = 0.42..1.0*L)
        z0 = total_l * 0.42
        b_len = total_l * 0.58
        b_half_w = min(guard_w * 0.38, h_r * 1.65)
        b_t = h_r * 0.34
        bm = bmesh.new()
        sections = [
            (0.00, b_half_w * 0.96, b_t * 1.00),
            (0.28, b_half_w * 1.02, b_t * 0.92),
            (0.62, b_half_w * 0.80, b_t * 0.72),
            (0.84, b_half_w * 0.42, b_t * 0.44),
        ]
        rings = []
        for uf, rw, rt in sections:
            z = z0 + uf * b_len
            # Subtle knapped surface texture if flint/stone
            knap = (0.08 * rw) if mat_head in ('flint', 'stone') else 0.0
            ring = [
                bm.verts.new((-rw, 0.0, z)),
                bm.verts.new((0.0, rt + knap * math.sin(uf * 14.0), z)),
                bm.verts.new((rw, 0.0, z)),
                bm.verts.new((0.0, -rt - knap * math.cos(uf * 14.0), z)),
            ]
            rings.append(ring)
        v_tip = bm.verts.new((0.0, 0.0, z0 + b_len))
        for ri in range(len(rings) - 1):
            ra, rb = rings[ri], rings[ri + 1]
            for j in range(4):
                jn = (j + 1) % 4
                bm.faces.new((ra[j], rb[j], rb[jn], ra[jn]))
        for j in range(4):
            jn = (j + 1) % 4
            bm.faces.new((rings[-1][j], v_tip, rings[-1][jn]))
        bm.faces.new((rings[0][0], rings[0][3], rings[0][2], rings[0][1]))
        blade = make_mesh_from_bm('KnifeBlade', bm)
        register_part(blade, mat_head, parts, smooth=False)

        if horizontal:
            rotate_parts_euler(parts, (0.0, math.pi * 0.5, 0.0))
            return parts, [round(-W * 0.25, 4), round(H * 0.5, 4), 0.0]
        return parts, [0.0, round(H * 0.22, 4), 0.0]

    if sub == 'hammer':
        # Heavy cylindrical/chamfered mallet or hammer head wedged perpendicular on hardwood haft
        mat_mallet = pick_spec_material(spec, ('head', 'mallet', 'hammer', 'stone', 'iron', 'wood'), 'hardwood')
        is_metal = mat_mallet in ('iron', 'bronze', 'stone')
        haft_h = H * 0.94
        head_len = max(W * 0.94, H * 0.28)
        head_r = min(D * 0.48, H * 0.145)
        haft_r = max(0.012, min(head_r * 0.36, H * 0.036))

        # Ergonomic tapered oval hardwood haft (Z = 0 .. 0.96*H)
        n_pts = 14
        h_pts, h_rads = [], []
        for i in range(n_pts):
            u = i / (n_pts - 1)
            z = u * (H * 0.97)
            h_pts.append((0.0, 0.0, z))
            r = haft_r * (1.16 if u < 0.14 else (1.10 if u > 0.78 else 0.94 + 0.08 * math.sin(u * math.pi)))
            h_rads.append(r)
        haft = create_tube('MalletHaft', h_pts, h_rads, sides=14, oval_ratio=0.76)
        register_part(haft, mat_haft, parts, smooth=True)

        # Lower leather/cord grip wrap on handle
        for k in range(5):
            zk = H * (0.14 + k * 0.042)
            gr = create_torus(f'MalletGrip_{k}', haft_r * 1.05, haft_r * 0.16, maj_segs=16, min_segs=6,
                              loc=(0.0, 0.0, zk), scale=(1.0, 0.80, 1.0))
            register_part(gr, mat_lash, parts, smooth=True)

        # Heavy head mounted perpendicular along X at Z = H - head_r * 1.08
        head_z = H - head_r * 1.12
        if is_metal:
            # Chamfered octagonal blacksmith hammer head with flat poll & tapered peen
            h_prof = [
                (0.0, -head_len * 0.50),
                (head_r * 0.88, -head_len * 0.50),
                (head_r * 0.96, -head_len * 0.42),
                (head_r * 0.86, -head_len * 0.26),
                (head_r * 1.00, 0.0),
                (head_r * 0.86, head_len * 0.26),
                (head_r * 0.92, head_len * 0.42),
                (head_r * 0.65, head_len * 0.50),
                (0.0, head_len * 0.50),
            ]
            head = create_lathe_z('HammerHead', h_prof, segs=8, closed_loop=False)
            head.rotation_euler = Euler((0.0, math.pi * 0.5, 0.0), 'XYZ')
            head.location = Vector((0.0, 0.0, head_z))
            register_part(head, mat_mallet, parts, smooth=False)
        else:
            # Turned barrel-shaped hardwood carpenter's mallet head with iron/leather end bands
            m_prof = [
                (0.0, -head_len * 0.50),
                (head_r * 0.82, -head_len * 0.50),
                (head_r * 0.92, -head_len * 0.44),
                (head_r * 1.00, -head_len * 0.14),
                (head_r * 1.00, head_len * 0.14),
                (head_r * 0.92, head_len * 0.44),
                (head_r * 0.82, head_len * 0.50),
                (0.0, head_len * 0.50),
            ]
            head = create_lathe_z('MalletHead', m_prof, segs=24, closed_loop=False)
            head.rotation_euler = Euler((0.0, math.pi * 0.5, 0.0), 'XYZ')
            head.location = Vector((0.0, 0.0, head_z))
            register_part(head, mat_mallet, parts, smooth=True)
            band_mat = 'iron' if spec_has_metal(spec) else mat_lash
            for sgn in (-1, 1):
                band = create_torus(f'MalletBand_{sgn}', head_r * 0.94, head_r * 0.08, maj_segs=24, min_segs=7,
                                    loc=(sgn * head_len * 0.36, 0.0, head_z), rot=(0.0, math.pi * 0.5, 0.0))
                register_part(band, band_mat, parts, smooth=True)

        # Wedged tenon & wooden/iron locking wedge protruding cleanly at top of head
        wedge = create_box('HaftWedge', (haft_r * 1.7, haft_r * 0.55, head_r * 0.28),
                           loc=(0.0, 0.0, head_z + head_r * 0.98), bevel=haft_r * 0.12)
        register_part(wedge, 'endgrain', parts, smooth=True)
        collar = create_torus('SocketCollar', haft_r * 1.18, haft_r * 0.22, maj_segs=16, min_segs=6,
                              loc=(0.0, 0.0, head_z - head_r * 1.04))
        register_part(collar, mat_lash, parts, smooth=True)

        return parts, [0.0, round(H * 0.30, 4), 0.0]

    if sub == 'hook':
        # Curved J-shaped bone/bronze/iron fishhook with top line eye, notched shank, smooth bend, and sharp barb
        mat_hook = pick_spec_material(spec, ('body', 'hook', 'bone', 'bronze', 'iron'), 'bone')
        mat_line = pick_spec_material(spec, ('line', 'cord', 'sinew', 'binding'), 'sinew')
        shank_r = max(0.0025, min(W, H) * 0.068)
        hook_pts = []
        hook_rads = []
        # Straight shank from top eye down to bend
        for k in range(6):
            u = k / 5.0
            hook_pts.append((-W * 0.28, 0.0, H * (0.90 - u * 0.56)))
            hook_rads.append(shank_r * (0.92 + 0.16 * u))
        # Semicircular lower bend sweeping from -X around bottom (Z ~ shank_r) up to +X point
        cx = W * 0.02
        cz = H * 0.32
        rx = W * 0.30
        rz = H * 0.29
        for k in range(1, 14):
            a = math.pi + (k / 13.0) * math.pi * 1.12
            hook_pts.append((cx + rx * math.cos(a), 0.0, cz + rz * math.sin(a)))
            t = k / 13.0
            hook_rads.append(shank_r * (1.06 - 0.78 * (t ** 1.8)))
        hook_body = create_tube('FishHook', hook_pts, hook_rads, sides=10)
        register_part(hook_body, mat_hook, parts, smooth=True)
        # Sharp inner barb projecting back from near the point
        p_tip = Vector(hook_pts[-3])
        barb = create_tube('HookBarb', [
            (p_tip.x, 0.0, p_tip.z),
            (p_tip.x - W * 0.13, 0.0, p_tip.z - H * 0.10),
        ], [shank_r * 0.62, shank_r * 0.15], sides=8)
        register_part(barb, mat_hook, parts, smooth=True)
        # Top line-tying eye ring + sinew snell knot
        eye = create_torus('HookEye', shank_r * 1.65, shank_r * 0.58, maj_segs=16, min_segs=7,
                           loc=(-W * 0.28, 0.0, H * 0.94), rot=(math.pi * 0.5, 0, 0))
        register_part(eye, mat_hook, parts, smooth=True)
        for k in range(3):
            sn = create_torus(f'HookSnell_{k}', shank_r * 1.25, shank_r * 0.32, maj_segs=12, min_segs=6,
                              loc=(-W * 0.28, 0.0, H * (0.86 - k * 0.045)))
            register_part(sn, mat_line, parts, smooth=True)
        return parts, [round(-W * 0.28, 4), round(H * 0.65, 4), 0.0]

    if sub in ('needle', 'awl'):
        # Carved bone/iron eyed sewing needle (with real pierced eye & threaded sinew loop) or handled awl
        mat_body = pick_spec_material(spec, ('body', 'needle', 'shaft', 'bone', 'iron'), 'bone')
        mat_thread = pick_spec_material(spec, ('thread', 'cord', 'sinew', 'linen', 'binding'), 'sinew')
        horizontal = W > H * 1.4
        L = W if horizontal else H
        span = H if horizontal else W

        if sub == 'awl':
            # Bulbous wooden palm handle + tapered bone/iron piercing spike
            r_h = max(0.010, min(L * 0.10, span * 0.42))
            handle_prof = [
                (0.0, 0.0),
                (r_h * 0.62, L * 0.03),
                (r_h * 1.00, L * 0.14),
                (r_h * 0.96, L * 0.28),
                (r_h * 0.62, L * 0.38),
                (r_h * 0.36, L * 0.44),
                (0.0, L * 0.44),
            ]
            hdl = create_lathe_z('AwlHandle', handle_prof, segs=20, closed_loop=False)
            register_part(hdl, mat_haft, parts, smooth=True)
            ferrule = create_cylinder('AwlFerrule', r_h * 0.44, r_h * 0.38, L * 0.07, segs=16, loc=(0, 0, L * 0.44))
            register_part(ferrule, 'bronze' if spec_has_metal(spec) else mat_lash, parts, smooth=True)
            spike = create_cylinder('AwlSpike', r_h * 0.24, r_h * 0.025, L * 0.56, segs=14, loc=(0, 0, L * 0.72))
            register_part(spike, mat_body, parts, smooth=True)
        else:
            # Carved bone/metal sewing needle: tapered shaft + genuine split pierced eye + trailing thread loop
            r_mid = max(0.003, min(L * 0.032, span * 0.18))
            # Lower sharp tapered point & main shaft (Z = 0 .. 0.76*L)
            shaft_pts = []
            shaft_rads = []
            for k in range(12):
                u = k / 11.0
                shaft_pts.append((0.0, 0.0, u * L * 0.76))
                shaft_rads.append(r_mid * (0.14 + 0.88 * (u ** 0.58)))
            shaft = create_tube('NeedleShaft', shaft_pts, shaft_rads, sides=12)
            register_part(shaft, mat_body, parts, smooth=True)

            # Pierced eye formed by two smooth sleek symmetrical side cheeks leaving a true elongated needle eye slot
            eye_z0 = L * 0.74
            eye_z1 = L * 0.985
            eye_w = r_mid * 0.92
            for sgn in (-1, 1):
                c_pts = []
                c_rads = []
                for k in range(11):
                    u = k / 10.0
                    s = math.sin(u * math.pi)
                    cx = sgn * (r_mid * 0.16 + eye_w * s)
                    cz = eye_z0 + u * (eye_z1 - eye_z0)
                    c_pts.append((cx, 0.0, cz))
                    c_rads.append(r_mid * (0.62 - 0.16 * s))
                cheek = create_tube(f'NeedleEyeCheek_{sgn}', c_pts, c_rads, sides=8, oval_ratio=0.72)
                register_part(cheek, mat_body, parts, smooth=True)
            cap = create_sphere('NeedleHeadCap', r_mid * 0.66, segs=12, rings=8, loc=(0.0, 0.0, eye_z1), scale=(1.08, 0.72, 1.15))
            register_part(cap, mat_body, parts, smooth=True)

            # Smooth flowing loop of sinew/linen thread passing right through the open needle eye (24 smooth spline points)
            th_r = max(0.0014, r_mid * 0.30)
            eye_zc = (eye_z0 + eye_z1) * 0.5
            th_pts = []
            for k in range(25):
                u = k / 24.0  # 0..1 flowing from front dangle through eye into graceful trailing curve
                if u <= 0.35:
                    t = u / 0.35
                    tx = -r_mid * 0.35 * math.sin(t * math.pi)
                    ty = -r_mid * 3.4 * (1.0 - t) - r_mid * 0.2 * t
                    tz = eye_zc - L * 0.16 * ((1.0 - t) ** 1.35)
                else:
                    t = (u - 0.35) / 0.65
                    ang = t * math.pi * 1.12
                    tx = r_mid * 2.8 * math.sin(ang)
                    ty = r_mid * 2.6 * math.sin(t * math.pi * 0.82)
                    tz = eye_zc - L * 0.38 * (t ** 1.28)
                th_pts.append((tx, ty, tz))
            thread = create_tube('NeedleThread', th_pts, th_r, sides=7)
            register_part(thread, mat_thread, parts, smooth=True)

        if horizontal:
            rotate_parts_euler(parts, (0.0, math.pi * 0.5, 0.0))
            return parts, [0.0, round(H * 0.5, 4), 0.0]
        return parts, [0.0, round(H * 0.65, 4), 0.0]

    if sub == 'saw':
        # Classic wooden frame bow-saw with upright cheeks, stretcher, tensioned top cord + toggle stick, and serrated toothed blade
        mat_blade = pick_spec_material(spec, ('blade', 'teeth', 'iron', 'metal', 'steel', 'flint'), 'iron' if spec_has_metal(spec) else 'flint')
        mat_cord = pick_spec_material(spec, ('cord', 'rope', 'string', 'binding'), 'cord')

        cheek_w = max(0.020, W * 0.055)
        cheek_d = max(0.016, D * 0.72)
        # Twin vertical wooden frame cheeks at x = +/- W*0.44
        for sgn in (-1, 1):
            cx = sgn * W * 0.44
            cheek = create_box(f'SawCheek_{sgn}', (cheek_w, cheek_d, H * 0.94),
                               loc=(cx, 0.0, H * 0.48), bevel=cheek_w * 0.16)
            register_part(cheek, mat_haft, parts, smooth=True)
            # Ergonomic turned handle grip extending downward on right cheek
            knob = create_cylinder(f'SawHandle_{sgn}', cheek_w * 0.52, cheek_w * 0.44, H * 0.14, segs=12,
                                   loc=(cx, 0.0, H * 0.07), bevel=cheek_w * 0.1)
            register_part(knob, mat_haft, parts, smooth=True)

        # Central mortised horizontal stretcher bar
        stretcher = create_box('SawStretcher', (W * 0.92, cheek_d * 0.85, cheek_w * 1.15),
                               loc=(0.0, 0.0, H * 0.54), bevel=cheek_w * 0.15)
        register_part(stretcher, mat_haft, parts, smooth=True)

        # Twisted cordage tension loop across top of cheeks + wooden windlass toggle stick
        cord_r = max(0.004, cheek_d * 0.18)
        top_z = H * 0.89
        for dy in (-cord_r * 1.1, cord_r * 1.1):
            c_pts = [(-W * 0.44, dy, top_z), (0.0, -dy, top_z), (W * 0.44, dy, top_z)]
            tc = create_tube(f'SawTensionCord_{dy:.3f}', c_pts, cord_r, sides=7)
            register_part(tc, mat_cord, parts, smooth=True)
        toggle = create_box('SawToggleStick', (cheek_w * 0.55, cheek_d * 0.48, H * 0.36),
                            loc=(0.0, 0.0, H * 0.76), rot=(0.12, 0.0, 0.0), bevel=cheek_w * 0.08)
        register_part(toggle, mat_haft, parts, smooth=True)

        # Serrated toothed metal/flint saw blade spanning bottom between cheeks
        blade_z = H * 0.17
        blade_h = max(0.018, H * 0.11)
        blade_t = max(0.003, cheek_d * 0.14)
        blade_w = W * 0.88
        bm = bmesh.new()
        n_teeth = 18
        tooth_h = blade_h * 0.42
        top_y_front = blade_t * 0.5
        top_y_back = -blade_t * 0.5
        # Build toothed ribbon prism directly so every saw tooth is crisp and solid
        top_f, top_b = [], []
        bot_f, bot_b = [], []
        steps = n_teeth * 2 + 1
        for i in range(steps):
            u = i / (steps - 1)
            x = -blade_w * 0.5 + u * blade_w
            zt = blade_z + blade_h * 0.5
            zb = blade_z - blade_h * 0.5 - (tooth_h if (i % 2 == 1) else 0.0)
            top_f.append(bm.verts.new((x, top_y_front, zt)))
            top_b.append(bm.verts.new((x, top_y_back, zt)))
            bot_f.append(bm.verts.new((x, top_y_front, zb)))
            bot_b.append(bm.verts.new((x, top_y_back, zb)))
        for i in range(steps - 1):
            bm.faces.new((bot_f[i], bot_f[i + 1], top_f[i + 1], top_f[i]))
            bm.faces.new((top_b[i], top_b[i + 1], bot_b[i + 1], bot_b[i]))
            bm.faces.new((top_f[i], top_f[i + 1], top_b[i + 1], top_b[i]))
            bm.faces.new((bot_b[i], bot_b[i + 1], bot_f[i + 1], bot_f[i]))
        bm.faces.new((bot_b[0], bot_f[0], top_f[0], top_b[0]))
        bm.faces.new((bot_f[-1], bot_b[-1], top_b[-1], top_f[-1]))
        saw_blade = make_mesh_from_bm('SawBlade', bm)
        register_part(saw_blade, mat_blade, parts, smooth=False)

        return parts, [round(W * 0.44, 4), round(H * 0.34, 4), 0.0]

    # Hafted Chopping Axe (or transverse Adze) standing upright along Z (butt at Z=0, head near top Z=0.84*H)
    haft_h = H
    haft_r = max(0.013, min(D * 0.38, H * 0.032))
    n_pts = 18
    haft_pts = []
    haft_radii = []
    for i in range(n_pts):
        u = i / (n_pts - 1)
        z = u * haft_h
        # Ergonomic S-curve along X
        x = W * 0.065 * math.sin(u * math.pi * 1.65) - W * 0.04 * (1.0 - u)
        haft_pts.append((x, 0.0, z))
        # Palm swell at bottom butt + sturdy socket swell at top head
        r = haft_r * (1.18 if u < 0.12 else (1.28 if u > 0.74 else 0.96 + 0.10 * math.sin(u * math.pi)))
        haft_radii.append(r)

    haft = create_tube('AxeHaft', haft_pts, haft_radii, sides=14, cyclic=False, cap_ends=True, oval_ratio=0.72)
    register_part(haft, mat_haft, parts, smooth=True)

    # Head socket position near top of haft
    head_idx = int(n_pts * 0.84)
    p_head = Vector(haft_pts[head_idx])
    blade_len = max(W * 0.88, H * 0.30)
    blade_h = max(H * 0.15, blade_len * 0.46)
    blade_t = haft_r * 1.12

    # Knapped double-beveled teardrop flint/stone axe head extending from -X butt through haft to +X curved bit!
    bm = bmesh.new()
    # Cross-sections along X from butt (-0.34*L) -> socket (0) -> bevel shoulder (0.48*L) -> sharp edge (0.68*L)
    x_butt = p_head.x - blade_len * 0.30
    x_mid = p_head.x + blade_len * 0.12
    x_sh = p_head.x + blade_len * 0.48
    x_edge = p_head.x + blade_len * 0.68

    def add_section_ring(x_pos, ry, rz):
        pts_sec = [
            (x_pos, 0.0, p_head.z + rz),
            (x_pos, ry * 0.82, p_head.z + rz * 0.55),
            (x_pos, ry, p_head.z),
            (x_pos, ry * 0.82, p_head.z - rz * 0.55),
            (x_pos, 0.0, p_head.z - rz),
            (x_pos, -ry * 0.82, p_head.z - rz * 0.55),
            (x_pos, -ry, p_head.z),
            (x_pos, -ry * 0.82, p_head.z + rz * 0.55),
        ]
        # Subtle knapped flint chipping irregularities
        verts = []
        for px, py, pz in pts_sec:
            n = (_value_noise(px * 38, py * 38, pz * 38) - 0.5) * blade_t * 0.14
            verts.append(bm.verts.new((px + n * 0.4, py + n, pz + n * 0.6)))
        return verts

    r0 = add_section_ring(x_butt, blade_t * 0.45, blade_h * 0.24)
    r1 = add_section_ring(x_mid, blade_t * 0.86, blade_h * 0.40)
    r2 = add_section_ring(x_sh, blade_t * 0.58, blade_h * 0.50)

    # Sharp curved cutting edge arc (5 verts along Z at y=0)
    edge_zs = [
        p_head.z + blade_h * 0.52,
        p_head.z + blade_h * 0.26,
        p_head.z,
        p_head.z - blade_h * 0.26,
        p_head.z - blade_h * 0.52,
    ]
    edge_vs = []
    for idx_e, ez in enumerate(edge_zs):
        bulge = math.cos((idx_e - 2) * 0.55) * blade_len * 0.06
        edge_vs.append(bm.verts.new((x_edge + bulge, 0.0, ez)))

    # Connect rings r0 -> r1 -> r2
    for ra, rb in [(r0, r1), (r1, r2)]:
        for i in range(8):
            inext = (i + 1) % 8
            bm.faces.new((ra[i], rb[i], rb[inext], ra[inext]))
    # Cap butt
    v_butt_c = bm.verts.new((x_butt - blade_len * 0.05, 0.0, p_head.z))
    for i in range(8):
        bm.faces.new((v_butt_c, r0[(i + 1) % 8], r0[i]))

    # Connect shoulder ring r2 to sharp curved cutting edge (both +Y and -Y faces)
    # r2 indices: 0=top, 1=+Y upper, 2=+Y mid, 3=+Y lower, 4=bot, 5=-Y lower, 6=-Y mid, 7=-Y upper
    bm.faces.new((r2[0], edge_vs[0], edge_vs[1], r2[1]))
    bm.faces.new((r2[1], edge_vs[1], edge_vs[2], r2[2]))
    bm.faces.new((r2[2], edge_vs[2], edge_vs[3], r2[3]))
    bm.faces.new((r2[3], edge_vs[3], edge_vs[4], r2[4]))
    bm.faces.new((r2[0], r2[7], edge_vs[1], edge_vs[0]))
    bm.faces.new((r2[7], r2[6], edge_vs[2], edge_vs[1]))
    bm.faces.new((r2[6], r2[5], edge_vs[3], edge_vs[2]))
    bm.faces.new((r2[5], r2[4], edge_vs[4], edge_vs[3]))

    axe_head = make_mesh_from_bm('AxeHead', bm)
    if sub == 'adze':
        piv = Matrix.Translation(p_head) @ Matrix.Rotation(math.pi * 0.5, 4, 'X') @ Matrix.Translation(-p_head)
        axe_head.matrix_world = piv @ axe_head.matrix_world
    register_part(axe_head, mat_head, parts, smooth=False)

    # Cross-hatched leather/sinew X-lashings + collar wraps around socket
    lash_r = max(0.004, haft_r * 0.24)
    for k in range(3):
        dz = (k - 1) * lash_r * 1.8
        wrap_bot = create_torus(f'CollarBot_{k}', haft_r * 1.38, lash_r, maj_segs=18, min_segs=7,
                                loc=(p_head.x, 0.0, p_head.z - blade_h * 0.44 + dz), scale=(1.05, 0.85, 1.0))
        register_part(wrap_bot, mat_lash, parts, smooth=True)
        wrap_top = create_torus(f'CollarTop_{k}', haft_r * 1.35, lash_r, maj_segs=18, min_segs=7,
                                loc=(p_head.x, 0.0, p_head.z + blade_h * 0.44 + dz), scale=(1.05, 0.85, 1.0))
        register_part(wrap_top, mat_lash, parts, smooth=True)

    # Bold diagonal X-lashing straps crossing over blade shoulder and haft
    for diag_sgn in (-1, 1):
        for off in (-1, 1):
            xloop = create_torus(
                f'XLash_{diag_sgn}_{off}',
                blade_h * 0.46,
                lash_r * 0.95,
                maj_segs=20,
                min_segs=7,
                loc=(p_head.x + off * haft_r * 0.35, 0.0, p_head.z),
                rot=(0.0, diag_sgn * 0.72, 0.0),
                scale=(0.82, 0.56, 1.05),
            )
            register_part(xloop, mat_lash, parts, smooth=True)

    grip = [round(haft_pts[4][0], 4), round(haft_h * 0.28, 4), 0.0]
    return parts, grip


def build_furniture(spec, dims):
    """Differentiated structures & lighting: ladder, pitch torch, oil lamp, A-frame drying rack, stool, or bench/table."""
    W, H, D = dims
    parts = []
    sub = match_subkind(spec, [
        ('ladder', ('ladder', 'stepladder')),
        ('lamp', ('oil lamp', 'oil_lamp', 'lamp')),
        ('torch', ('torch', 'brazier')),
        ('rack', ('drying rack', 'drying_rack', 'rack', 'trestle', 'stand')),
        ('stool', ('stool', 'seat')),
    ], 'bench')
    mat_wood = pick_spec_material(spec, ('body', 'frame', 'wood', 'plank', 'rail', 'handle'), 'wood')
    mat_accent = pick_spec_material(spec, ('binding', 'trim', 'resin', 'pitch', 'metal', 'iron'), 'resin')

    if sub == 'ladder':
        # Twin parallel hardwood side rails + evenly spaced mortised cylindrical rungs + rawhide end lashings
        mat_rung = pick_spec_material(spec, ('rung', 'step', 'hardwood', 'wood'), 'hardwood')
        mat_bind = pick_spec_material(spec, ('binding', 'lashing', 'cord', 'sinew'), 'cord')

        rail_w = max(0.028, W * 0.095)
        rail_d = max(0.038, D * 0.86)
        rail_x = W * 0.5 - rail_w * 0.55

        for sgn in (-1, 1):
            rail = create_box(f'LadderRail_{sgn}', (rail_w, rail_d, H),
                              loc=(sgn * rail_x, 0.0, H * 0.5), bevel=min(rail_w, rail_d) * 0.22)
            register_part(rail, mat_wood, parts, smooth=True)

        n_rungs = max(4, min(9, int(round(H / 0.30))))
        rung_r = max(0.011, min(rail_d * 0.30, H / (n_rungs * 7.5)))
        rung_span = W * 0.99
        for i in range(n_rungs):
            u = (i + 0.65) / (n_rungs + 0.30)
            rz = u * H
            rung = create_cylinder(f'LadderRung_{i}', rung_r, rung_r, rung_span, segs=14,
                                   loc=(0.0, 0.0, rz), rot=(0.0, math.pi * 0.5, 0.0), bevel=rung_r * 0.2)
            register_part(rung, mat_rung, parts, smooth=True)
            # Rawhide cross-lashing collars on top and bottom rungs for authentic handcrafted look
            if i == 0 or i == n_rungs - 1:
                for sgn in (-1, 1):
                    lash = create_torus(f'LadderLash_{i}_{sgn}', rail_d * 0.56, rung_r * 0.28,
                                        maj_segs=14, min_segs=6, loc=(sgn * rail_x, 0.0, rz),
                                        rot=(0.0, sgn * 0.55, 0.0))
                    register_part(lash, mat_bind, parts, smooth=True)

        return parts, [0.0, round(H * 0.5, 4), 0.0]

    if sub == 'torch':
        # Wrapped resin-soaked pitch head on tapered timber handle with leather grip and metal/cord fire-basket bands
        has_metal = spec_has_metal(spec)
        mat_pitch = pick_spec_material(spec, ('head', 'pitch', 'resin', 'rag', 'cloth'), 'resin')
        mat_grip = pick_spec_material(spec, ('grip', 'wrap', 'leather'), 'leather')
        mat_band = pick_spec_material(spec, ('band', 'ring', 'ferrule', 'iron', 'metal'), 'iron' if has_metal else 'cord')

        r_max = min(W, D) * 0.48
        r_shaft = max(0.012, r_max * 0.42)
        shaft = create_cylinder('TorchShaft', r_shaft * 0.78, r_shaft * 1.10, H * 0.74, segs=16,
                                loc=(0, 0, H * 0.37), bevel=r_shaft * 0.16)
        register_part(shaft, mat_wood, parts, smooth=True)

        # Ribbed leather hand-grip on lower third of handle
        for k in range(6):
            zk = H * (0.14 + k * 0.038)
            gw = create_torus(f'TorchGrip_{k}', r_shaft * 0.96, r_shaft * 0.16, maj_segs=16, min_segs=6,
                              loc=(0, 0, zk))
            register_part(gw, mat_grip, parts, smooth=True)

        # Flared ferrule cup cleanly wrapping shaft exterior (zero z-fighting at lower collar)
        cup_prof = [
            (r_shaft * 0.96, H * 0.65),
            (r_shaft * 1.22, H * 0.655),
            (r_shaft * 1.32, H * 0.72),
            (r_max * 0.92, H * 0.79),
            (r_max * 0.84, H * 0.80),
            (r_shaft * 0.96, H * 0.68),
        ]
        cup = create_lathe_z('TorchCup', cup_prof, segs=22, closed_loop=True)
        register_part(cup, mat_band, parts, smooth=True)

        # Sculpted bulbous wrapped resin-soaked pitch rag head (Z = 0.71..1.0*H)
        head_prof = [
            (r_shaft * 1.05, H * 0.71),
            (r_max * 0.86, H * 0.78),
            (r_max * 1.00, H * 0.87),
            (r_max * 0.92, H * 0.95),
            (r_max * 0.62, H * 0.99),
            (0.0, H),
        ]
        head = create_lathe_z('TorchPitchHead', head_prof, segs=22, closed_loop=False)
        register_part(head, mat_pitch, parts, smooth=True)

        # Criss-cross iron/cord retaining bands wrapping the pitch rag bundle
        for k, (rz, rr) in enumerate([(H * 0.76, r_max * 0.82), (H * 0.83, r_max * 0.96), (H * 0.91, r_max * 0.97)]):
            band = create_torus(f'TorchBand_{k}', rr, r_shaft * 0.17, maj_segs=20, min_segs=7,
                                loc=(0, 0, rz), rot=(0.10 * (k - 1), 0.08 * (1 - k), 0))
            register_part(band, mat_band if k < 2 else 'cord', parts, smooth=True)

        return parts, [0.0, round(H * 0.30, 4), 0.0]

    if sub == 'lamp':
        # Pinched clay/bronze ancient oil lamp with footed reservoir, organic wick spout (+X), charred wick, and loop handle (-X)
        mat_lamp = pick_spec_material(spec, ('body', 'clay', 'bronze', 'vessel', 'lamp'), 'clay')
        mat_wick = 'resin'

        body_r = min(W * 0.36, D * 0.48)
        body_h = H * 0.86
        cx = -W * 0.08

        # Footed circular oil reservoir with sunken discus filling bowl & central oil hole bead
        lamp_prof = [
            (0.0, 0.0),
            (body_r * 0.64, 0.0),
            (body_r * 0.68, body_h * 0.10),
            (body_r * 0.94, body_h * 0.36),
            (body_r * 1.00, body_h * 0.56),
            (body_r * 0.92, body_h * 0.80),
            (body_r * 0.74, body_h * 0.96),
            (body_r * 0.64, body_h * 1.00),
            (body_r * 0.52, body_h * 0.78),
            (body_r * 0.24, body_h * 0.64),
            (0.0, body_h * 0.62),
        ]
        reservoir = create_lathe_z('OilLampBody', lamp_prof, segs=32, closed_loop=False)
        reservoir.location = Vector((cx, 0.0, 0.0))
        register_part(reservoir, mat_lamp, parts, smooth=True)

        # Rim bead collar around filling discus
        rim = create_torus('LampDiscusRim', body_r * 0.66, body_h * 0.065, maj_segs=28, min_segs=8,
                           loc=(cx, 0.0, body_h * 0.96))
        register_part(rim, mat_lamp, parts, smooth=True)

        # Elongated pinched pouring/wick nozzle projecting smoothly from belly along +X
        bm_sp = bmesh.new()
        sp_n = 11
        sp_x0 = cx + body_r * 0.56
        sp_x1 = W * 0.46
        sp_t = max(0.005, body_r * 0.13)
        o_rows, i_rows = [], []
        for k in range(sp_n):
            u = k / (sp_n - 1)
            x = sp_x0 + u * (sp_x1 - sp_x0)
            # Smooth teardrop pinch narrowing gently to rounded wick nozzle tip
            wy = body_r * (0.52 * ((1.0 - u * 0.68) ** 0.9))
            z_bot = body_h * (0.12 + 0.50 * (u ** 1.45))
            z_top = body_h * (0.76 + 0.18 * math.sin(u * math.pi * 0.62))
            o_row = [
                bm_sp.verts.new((x, -wy, z_top)),
                bm_sp.verts.new((x, -wy * 0.78, z_bot + (z_top - z_bot) * 0.34)),
                bm_sp.verts.new((x, 0.0, z_bot)),
                bm_sp.verts.new((x, wy * 0.78, z_bot + (z_top - z_bot) * 0.34)),
                bm_sp.verts.new((x, wy, z_top)),
            ]
            i_row = [
                bm_sp.verts.new((x, -max(0.002, wy - sp_t), z_top)),
                bm_sp.verts.new((x, -max(0.001, wy * 0.55 - sp_t * 0.45), z_bot + sp_t * 1.1)),
                bm_sp.verts.new((x, 0.0, z_bot + sp_t * 0.85)),
                bm_sp.verts.new((x, max(0.001, wy * 0.55 - sp_t * 0.45), z_bot + sp_t * 1.1)),
                bm_sp.verts.new((x, max(0.002, wy - sp_t), z_top)),
            ]
            o_rows.append(o_row)
            i_rows.append(i_row)
        for k in range(sp_n - 1):
            for j in range(4):
                bm_sp.faces.new((o_rows[k][j], o_rows[k + 1][j], o_rows[k + 1][j + 1], o_rows[k][j + 1]))
                bm_sp.faces.new((i_rows[k][j], i_rows[k][j + 1], i_rows[k + 1][j + 1], i_rows[k + 1][j]))
            bm_sp.faces.new((o_rows[k][0], i_rows[k][0], i_rows[k + 1][0], o_rows[k + 1][0]))
            bm_sp.faces.new((o_rows[k][-1], o_rows[k + 1][-1], i_rows[k + 1][-1], i_rows[k][-1]))
        for j in range(4):
            bm_sp.faces.new((o_rows[-1][j], i_rows[-1][j], i_rows[-1][j + 1], o_rows[-1][j + 1]))
            bm_sp.faces.new((o_rows[0][j], o_rows[0][j + 1], i_rows[0][j + 1], i_rows[0][j]))
        spout = make_mesh_from_bm('LampNozzle', bm_sp)
        register_part(spout, mat_lamp, parts, smooth=True)

        # Short braided charred wick nub resting in nozzle lip
        wick_r = max(0.003, body_r * 0.085)
        wick_pts = [
            (sp_x1 - (sp_x1 - sp_x0) * 0.45, 0.0, body_h * 0.72),
            (sp_x1 - (sp_x1 - sp_x0) * 0.12, 0.0, body_h * 0.86),
            (sp_x1 + wick_r * 1.4, 0.0, body_h * 1.04),
        ]
        wick = create_tube('LampWick', wick_pts, [wick_r * 1.05, wick_r * 0.95, wick_r * 0.55], sides=8)
        register_part(wick, mat_wick, parts, smooth=True)

        # Sculpted curved finger-ring loop handle at -X opposite nozzle
        h_rad = max(0.005, body_r * 0.11)
        p0 = Vector((cx - body_r * 0.72, 0.0, body_h * 0.88))
        p1 = Vector((cx - body_r * 1.48, 0.0, body_h * 1.02))
        p2 = Vector((cx - body_r * 1.52, 0.0, body_h * 0.36))
        p3 = Vector((cx - body_r * 0.86, 0.0, body_h * 0.32))
        h_pts = []
        for k in range(15):
            u = k / 14.0
            om = 1.0 - u
            pt = (om ** 3) * p0 + 3 * (om ** 2) * u * p1 + 3 * om * (u ** 2) * p2 + (u ** 3) * p3
            h_pts.append((pt.x, pt.y, pt.z))
        handle = create_tube('LampHandle', h_pts, h_rad, sides=10, oval_ratio=0.72)
        register_part(handle, mat_lamp, parts, smooth=True)

        return parts, [round(cx - body_r * 1.1, 4), round(body_h * 0.65, 4), 0.0]

    if sub == 'rack':
        # Sturdy A-frame wooden drying rack with splayed end trestles, apex lashings, and 3 horizontal drying crossbars
        mat_pole = pick_spec_material(spec, ('pole', 'bar', 'rail', 'hardwood', 'wood'), 'hardwood')
        mat_bind = pick_spec_material(spec, ('binding', 'lashing', 'cord', 'rope', 'sinew'), 'cord')

        pole_r = max(0.016, min(W, H, D) * 0.036)
        end_x = W * 0.38
        foot_y = D * 0.47
        apex_z = H * 0.90

        # Twin A-frame trestles at x = +/- end_x
        for sx in (-1, 1):
            tx = sx * end_x
            # Front and back angled legs crossing cleanly at apex_z
            for sy in (-1, 1):
                p_foot = Vector((tx, sy * foot_y, 0.0))
                p_top = Vector((tx, -sy * pole_r * 2.2, H * 0.99))
                leg = create_stick_between(f'RackLeg_{sx}_{sy}', p_foot, p_top, pole_r * 1.08, pole_r * 0.92, segs=12)
                register_part(leg, mat_wood, parts, smooth=True)

            # Lower horizontal cross-tie brace joining the two A-frame legs at z = 0.28*H
            tie_z = H * 0.28
            tie_y = foot_y * (1.0 - tie_z / apex_z) * 1.06
            tie = create_stick_between(f'RackTie_{sx}', (tx, -tie_y, tie_z), (tx, tie_y, tie_z),
                                       pole_r * 0.82, pole_r * 0.82, segs=10)
            register_part(tie, mat_wood, parts, smooth=True)

            # Rawhide apex lashing collar cinching the crossed A-frame top
            lash = create_torus(f'RackApexLash_{sx}', pole_r * 2.1, pole_r * 0.42, maj_segs=16, min_segs=6,
                                loc=(tx, 0.0, apex_z), rot=(0.0, math.pi * 0.5, 0.0))
            register_part(lash, mat_bind, parts, smooth=True)

        # Top ridge drying crossbar resting cleanly in the A-frame apex crotch
        top_bar = create_cylinder('RackRidgeBar', pole_r * 0.92, pole_r * 0.92, W, segs=14,
                                  loc=(0.0, 0.0, apex_z + pole_r * 0.95), rot=(0.0, math.pi * 0.5, 0.0), bevel=pole_r * 0.18)
        register_part(top_bar, mat_pole, parts, smooth=True)

        # Two mid-height horizontal drying bars resting on front & back faces of the A-frames
        mid_z = H * 0.58
        mid_y = foot_y * (1.0 - mid_z / apex_z) + pole_r * 1.25
        for sy in (-1, 1):
            mbar = create_cylinder(f'RackMidBar_{sy}', pole_r * 0.78, pole_r * 0.78, W * 0.96, segs=12,
                                   loc=(0.0, sy * mid_y, mid_z), rot=(0.0, math.pi * 0.5, 0.0), bevel=pole_r * 0.15)
            register_part(mbar, mat_pole, parts, smooth=True)
            for sx in (-1, 1):
                mlash = create_torus(f'RackMidLash_{sx}_{sy}', pole_r * 1.35, pole_r * 0.30, maj_segs=14, min_segs=6,
                                     loc=(sx * end_x, sy * (mid_y - pole_r * 0.5), mid_z), rot=(0.35 * sy, 0.45 * sx, 0.0))
                register_part(mlash, mat_bind, parts, smooth=True)

        return parts, [0.0, round(apex_z + pole_r, 4), 0.0]

    if sub == 'stool':
        # Turned round wooden stool with thick seat slab, 4 splayed turned legs, and cross stretchers
        seat_r = min(W, D) * 0.49
        seat_t = max(0.032, H * 0.11)
        seat = create_cylinder('StoolSeat', seat_r * 0.97, seat_r, seat_t, segs=28,
                               loc=(0.0, 0.0, H - seat_t * 0.5), bevel=seat_t * 0.22)
        register_part(seat, mat_wood, parts, smooth=True)
        leg_r = max(0.016, seat_r * 0.12)
        for i in range(4):
            a = (i + 0.5) * (math.pi * 0.5)
            p_bot = Vector((seat_r * 0.88 * math.cos(a), seat_r * 0.88 * math.sin(a), 0.0))
            p_top = Vector((seat_r * 0.56 * math.cos(a), seat_r * 0.56 * math.sin(a), H - seat_t * 0.82))
            leg = create_stick_between(f'StoolLeg_{i}', p_bot, p_top, leg_r * 0.84, leg_r * 1.06, segs=12)
            register_part(leg, mat_wood, parts, smooth=True)
        st_z = H * 0.30
        st_r = seat_r * 0.76
        ring = create_torus('StoolStretcher', st_r, leg_r * 0.65, maj_segs=28, min_segs=8, loc=(0, 0, st_z))
        register_part(ring, mat_wood, parts, smooth=True)
        return parts, [0.0, round(H * 0.88, 4), 0.0]

    # Mortise-and-tenon wooden bench / table
    top_t = max(0.03, H * 0.11)
    top = create_box('BenchTop', (W, D, top_t), loc=(0, 0, H - top_t * 0.5), bevel=top_t * 0.16)
    register_part(top, mat_wood, parts, smooth=True)

    leg_w = max(0.035, min(W, D) * 0.12)
    leg_h = H - top_t * 0.85
    splay = 0.08
    for sx in (-1, 1):
        for sy in (-1, 1):
            lx = sx * (W * 0.38)
            ly = sy * (D * 0.32)
            leg = create_box(f'Leg_{sx}_{sy}', (leg_w, leg_w, leg_h),
                             loc=(lx, ly, leg_h * 0.5),
                             rot=(-sy * splay, sx * splay, 0), bevel=leg_w * 0.12)
            register_part(leg, mat_wood, parts, smooth=True)

    # Lower mortised stretchers
    st_z = H * 0.28
    stretcher_x = create_box('StretcherLong', (W * 0.78, leg_w * 0.75, leg_w * 0.85),
                             loc=(0, 0, st_z), bevel=leg_w * 0.1)
    register_part(stretcher_x, mat_wood, parts, smooth=True)
    for sx in (-1, 1):
        st_y = create_box(f'StretcherSide_{sx}', (leg_w * 0.75, D * 0.66, leg_w * 0.85),
                          loc=(sx * W * 0.37, 0, st_z), bevel=leg_w * 0.1)
        register_part(st_y, mat_wood, parts, smooth=True)

    return parts, [0.0, round(H * 0.5, 4), 0.0]


def build_mortar(spec, dims):
    """Differentiated craft stations: beehive kiln, leather bellows, saddle quern, fermentation crock, or stone mortar."""
    W, H, D = dims
    parts = []
    sub = match_subkind(spec, [
        ('kiln', ('kiln', 'oven', 'furnace', 'smelter', 'beehive')),
        ('bellows', ('bellows', 'bellow')),
        ('quern', ('quern', 'millstone', 'grindstone', 'metate')),
        ('crock', ('fermenter', 'fermentation', 'crock', 'vat', 'pickle')),
    ], 'mortar')

    if sub == 'kiln':
        # Domed clay beehive kiln with stone plinth, arched front firebox tunnel (-Y), recessed hearth, and top chimney flue
        mat_clay = pick_spec_material(spec, ('body', 'clay', 'brick', 'dome', 'mudbrick'), 'clay')
        mat_stone = pick_spec_material(spec, ('base', 'plinth', 'hearth', 'stone'), 'stone')
        mat_dark = pick_spec_material(spec, ('interior', 'firebox', 'charcoal', 'coal', 'resin'), 'resin')

        dome_r = min(W, D * 0.86) * 0.48
        cy = D * 0.06  # shift dome slightly +Y so arched firebox tunnel projects cleanly toward -Y camera

        # Grounded circular stone foundation plinth (Z = 0..0.11*H)
        plinth = create_cylinder('KilnPlinth', dome_r * 1.05, dome_r * 1.02, H * 0.11, segs=28,
                                 loc=(0.0, cy, H * 0.055), bevel=H * 0.015)
        register_part(plinth, mat_stone, parts, smooth=True)

        # Thick-walled domed beehive chamber tapering into hollow top chimney flue (Z = 0.09..1.0*H)
        flue_r = dome_r * 0.28
        kiln_prof = [
            (0.0, H * 0.09),
            (dome_r * 1.00, H * 0.09),
            (dome_r * 0.99, H * 0.24),
            (dome_r * 0.93, H * 0.42),
            (dome_r * 0.78, H * 0.60),
            (dome_r * 0.52, H * 0.74),
            (flue_r * 1.06, H * 0.82),
            (flue_r * 0.96, H * 0.95),
            (flue_r * 1.12, H * 0.98),
            (flue_r * 1.04, H * 1.00),
            (flue_r * 0.70, H * 1.00),
            (flue_r * 0.66, H * 0.78),
            (dome_r * 0.42, H * 0.68),
            (0.0, H * 0.64),
        ]
        dome = create_lathe_z('KilnDome', kiln_prof, segs=32, closed_loop=False)
        dome.location = Vector((0.0, cy, 0.0))
        register_part(dome, mat_clay, parts, smooth=True)

        # Subtle horizontal hand-built clay coil/course bands around dome exterior
        for ci, (cr, cz) in enumerate([(dome_r * 0.97, H * 0.28), (dome_r * 0.88, H * 0.48), (dome_r * 0.68, H * 0.66)]):
            rib = create_torus(f'KilnCourse_{ci}', cr, dome_r * 0.032, maj_segs=28, min_segs=6, loc=(0.0, cy, cz))
            register_part(rib, mat_clay, parts, smooth=True)

        # Protruding arched firebox tunnel on the front (-Y) facing viewer
        fb_w = dome_r * 0.68
        fb_h = H * 0.42
        fb_y0 = cy - dome_r * 0.72
        fb_y1 = cy - dome_r * 1.16
        arch_t = dome_r * 0.14
        # Stone hearth sill floor projecting forward
        sill = create_box('KilnHearthSill', (fb_w + arch_t * 2.2, abs(fb_y0 - fb_y1) + dome_r * 0.26, H * 0.08),
                          loc=(0.0, (fb_y0 + fb_y1) * 0.5 - dome_r * 0.04, H * 0.04), bevel=H * 0.015)
        register_part(sill, mat_stone, parts, smooth=True)

        # Arched clay tunnel hood (vaulted horseshoe arch extruded along Y from dome into front mouth)
        bm_a = bmesh.new()
        a_n = 13
        y_vals = [fb_y0, fb_y1]
        o_rings, i_rings = [], []
        rx_o, rz_o = fb_w * 0.5 + arch_t, fb_h
        rx_i, rz_i = fb_w * 0.5, fb_h - arch_t
        for yv in y_vals:
            o_r, i_r = [], []
            for k in range(a_n):
                ang = math.pi * k / (a_n - 1)  # 0 (+X) -> pi/2 (top) -> pi (-X)
                ca, sa = math.cos(ang), math.sin(ang)
                o_r.append(bm_a.verts.new((rx_o * ca, yv, H * 0.07 + rz_o * sa)))
                i_r.append(bm_a.verts.new((rx_i * ca, yv, H * 0.07 + rz_i * sa)))
            o_rings.append(o_r)
            i_rings.append(i_r)
        for k in range(a_n - 1):
            bm_a.faces.new((o_rings[0][k], o_rings[1][k], o_rings[1][k + 1], o_rings[0][k + 1]))
            bm_a.faces.new((i_rings[0][k], i_rings[0][k + 1], i_rings[1][k + 1], i_rings[1][k]))
            # Front arched face & back cap
            bm_a.faces.new((o_rings[1][k], i_rings[1][k], i_rings[1][k + 1], o_rings[1][k + 1]))
            bm_a.faces.new((o_rings[0][k], o_rings[0][k + 1], i_rings[0][k + 1], i_rings[0][k]))
        # Bottom arch foot caps
        bm_a.faces.new((o_rings[0][0], i_rings[0][0], i_rings[1][0], o_rings[1][0]))
        bm_a.faces.new((o_rings[0][-1], o_rings[1][-1], i_rings[1][-1], i_rings[0][-1]))
        arch_hood = make_mesh_from_bm('KilnFireboxArch', bm_a)
        register_part(arch_hood, mat_clay, parts, smooth=True)

        # Flat-bottomed dark recessed firebox back-wall set cleanly inside tunnel arch in front of dome wall
        bm_fb = bmesh.new()
        fb_y_wall = cy - dome_r * 1.03
        fb_arc_vs = []
        for k in range(a_n):
            ang = math.pi * k / (a_n - 1)
            fb_arc_vs.append(bm_fb.verts.new((rx_i * 0.98 * math.cos(ang), fb_y_wall, H * 0.075 + rz_i * 0.98 * math.sin(ang))))
        fb_c = bm_fb.verts.new((0.0, fb_y_wall, H * 0.075))
        for k in range(a_n - 1):
            bm_fb.faces.new((fb_c, fb_arc_vs[k], fb_arc_vs[k + 1]))
        bmesh.ops.solidify(bm_fb, geom=list(bm_fb.faces), thickness=dome_r * 0.06)
        fb_back = make_mesh_from_bm('KilnFireboxShadow', bm_fb)
        register_part(fb_back, mat_dark, parts, smooth=False)

        # Two charred firewood billets resting on the stone hearth sill inside firebox mouth
        log_r = max(0.015, fb_w * 0.085)
        for li, (lx, lz, rot_z) in enumerate([(-fb_w * 0.14, H * 0.08 + log_r, 0.14), (fb_w * 0.12, H * 0.08 + log_r * 1.1, -0.18)]):
            flog = create_cylinder(f'KilnLog_{li}', log_r, log_r * 0.92, abs(fb_y0 - fb_y1) * 0.95, segs=10,
                                   loc=(lx, (fb_y0 + fb_y1) * 0.5, lz), rot=(math.pi * 0.5, 0.0, rot_z))
            register_part(flog, 'bark', parts, smooth=True)

        return parts, [0.0, round(H * 0.45, 4), 0.0]

    if sub == 'bellows':
        # Twin hinged teardrop hardwood paddles + 3-fold pleated leather accordion gusset + tapered blast nozzle
        has_metal = spec_has_metal(spec)
        mat_wood = pick_spec_material(spec, ('body', 'paddle', 'handle', 'wood'), 'hardwood')
        mat_leath = pick_spec_material(spec, ('gusset', 'bellows', 'leather', 'hide', 'bag'), 'leather')
        mat_nozzle = pick_spec_material(spec, ('nozzle', 'spout', 'tip', 'iron', 'bronze', 'metal', 'clay'), 'bronze' if has_metal else 'clay')
        mat_collar = 'iron' if has_metal else 'cord'

        # Oriented along X: handles at -X, teardrop body centered, tapered blast nozzle at +X
        paddle_t = max(0.012, H * 0.085)
        nozzle_len = W * 0.25
        body_x0 = -W * 0.18
        body_x1 = W * 0.24
        body_len = body_x1 - body_x0
        body_half_w = D * 0.49
        hinge_x = body_x1
        hinge_z = paddle_t * 1.8
        open_ang = math.atan2(H * 0.72, W * 0.72)  # natural ~20-26 deg open wedge angle

        def teardrop_ring(n_segs=26):
            """2D (x, y) contour of teardrop bellows body (excluding handle)."""
            pts = []
            for i in range(n_segs):
                a = 2.0 * math.pi * i / n_segs
                # Smooth pear/teardrop: wide rounded back (-X), tapering toward hinge nose (+X)
                ca, sa = math.cos(a), math.sin(a)
                # Map ca in [-1, 1] -> x in [body_x0, body_x1]
                u = (ca + 1.0) * 0.5  # 0 at back, 1 at nose
                x = body_x0 + u * body_len
                taper = (1.0 - 0.78 * (u ** 1.35))
                y = sa * body_half_w * taper
                pts.append((x, y))
            return pts

        ring2d = teardrop_ring(28)

        def make_paddle(name, tilt_rad, z_offset):
            bm = bmesh.new()
            # Top & bottom rings of teardrop plate
            bot_vs = [bm.verts.new((px, py, -paddle_t * 0.5)) for px, py in ring2d]
            top_vs = [bm.verts.new((px, py, paddle_t * 0.5)) for px, py in ring2d]
            n = len(ring2d)
            for i in range(n):
                inext = (i + 1) % n
                bm.faces.new((bot_vs[i], bot_vs[inext], top_vs[inext], top_vs[i]))
            c_bot = bm.verts.new(((body_x0 + body_x1) * 0.45, 0.0, -paddle_t * 0.5))
            c_top = bm.verts.new(((body_x0 + body_x1) * 0.45, 0.0, paddle_t * 0.5))
            for i in range(n):
                inext = (i + 1) % n
                bm.faces.new((c_bot, bot_vs[inext], bot_vs[i]))
                bm.faces.new((c_top, top_vs[i], top_vs[inext]))
            bmesh.ops.bevel(bm, geom=list(bm.edges), offset=paddle_t * 0.16, segments=1, affect='EDGES', clamp_overlap=True)
            obj = make_mesh_from_bm(name, bm)
            # Pivot around (hinge_x, 0, z_offset)
            pivot = Matrix.Translation((hinge_x, 0.0, z_offset)) @ Matrix.Rotation(tilt_rad, 4, 'Y') @ Matrix.Translation((-hinge_x, 0.0, 0.0))
            obj.matrix_world = pivot
            return obj, pivot

        # Bottom paddle flat on ground (Z = paddle_t * 0.5), top paddle tilted open upward toward -X (positive Y rotation lifts -X!)
        bot_pad, bot_piv = make_paddle('BellowsBotPaddle', 0.0, paddle_t * 0.55)
        top_pad, top_piv = make_paddle('BellowsTopPaddle', open_ang, hinge_z + paddle_t * 0.55)
        register_part(bot_pad, mat_wood, parts, smooth=False)
        register_part(top_pad, mat_wood, parts, smooth=False)

        # Elongated sculpted ergonomic handles extending cleanly out the back (-X) of both paddles!
        hdl_len = W * 0.34
        hdl_w = body_half_w * 0.30
        hdl_local = Matrix.Translation((body_x0 - hdl_len * 0.42, 0.0, 0.0))
        for nm, piv in [('BellowsBotHandle', bot_piv), ('BellowsTopHandle', top_piv)]:
            hdl = create_box(nm, (hdl_len, hdl_w, paddle_t * 0.92), bevel=paddle_t * 0.34)
            hdl.matrix_world = piv @ hdl_local
            register_part(hdl, mat_wood, parts, smooth=True)

        # 3-fold pleated accordion leather gusset wall connecting bottom & top paddles seamlessly!
        bm_g = bmesh.new()
        n_layers = 7  # 0 (bot) -> 1 (in) -> 2 (out) -> 3 (in) -> 4 (out) -> 5 (in) -> 6 (top)
        g_rings = []
        cx_body = (body_x0 + body_x1) * 0.46
        for li in range(n_layers):
            t = li / (n_layers - 1)
            # Odd layers tuck inward to create crisp pleated V-folds
            indent = 0.84 if (li % 2 == 1) else 0.97
            row = []
            for px, py in ring2d:
                p_bot = bot_piv @ Vector((px, py, paddle_t * 0.35))
                p_top = top_piv @ Vector((px, py, -paddle_t * 0.35))
                p_mid = p_bot.lerp(p_top, t)
                # Tuck inward toward centerline proportionally to gap opening
                scale_in = 1.0 - (1.0 - indent) * (1.0 - max(0.0, (px - body_x0) / max(body_len, 1e-4)) * 0.55)
                gx = cx_body + (p_mid.x - cx_body) * scale_in
                gy = p_mid.y * scale_in
                row.append(bm_g.verts.new((gx, gy, p_mid.z)))
            g_rings.append(row)
        n_r = len(ring2d)
        for li in range(n_layers - 1):
            for i in range(n_r):
                inext = (i + 1) % n_r
                bm_g.faces.new((g_rings[li][i], g_rings[li][inext], g_rings[li + 1][inext], g_rings[li + 1][i]))
        gusset = make_mesh_from_bm('BellowsLeatherGusset', bm_g)
        register_part(gusset, mat_leath, parts, smooth=False)

        # Brass/iron tack studs along the upper teardrop paddle rim for rich craft detail
        stud_r = max(0.003, paddle_t * 0.24)
        for i in range(0, len(ring2d), 3):
            px, py = ring2d[i]
            sp = top_piv @ Vector((px * 0.94 + cx_body * 0.06, py * 0.90, paddle_t * 0.52))
            stud = create_sphere(f'BellowsStud_{i}', stud_r, segs=8, rings=6, loc=sp)
            register_part(stud, mat_nozzle, parts, smooth=True)

        # Tapered forged metal blast nozzle (tuyere) + heavy collar ring at +X nose
        noz_z = hinge_z * 0.72
        noz_r0 = max(paddle_t * 1.15, body_half_w * 0.19)
        noz_r1 = noz_r0 * 0.38
        nozzle = create_cylinder('BellowsNozzle', noz_r0, noz_r1, nozzle_len, segs=20,
                                 loc=(hinge_x + nozzle_len * 0.45, 0.0, noz_z), rot=(0.0, math.pi * 0.5, 0.0))
        register_part(nozzle, mat_nozzle, parts, smooth=True)
        collar = create_torus('NozzleCollar', noz_r0 * 1.08, noz_r0 * 0.22, maj_segs=20, min_segs=8,
                              loc=(hinge_x + nozzle_len * 0.06, 0.0, noz_z), rot=(0.0, math.pi * 0.5, 0.0))
        register_part(collar, mat_collar, parts, smooth=True)

        return parts, [round(-W * 0.38, 4), round(H * 0.55, 4), 0.0]

    if sub == 'quern':
        # Authentic saddle quern: concave lower grinding stone slab + rounded loaf-shaped hand muller rubbing stone
        mat_base = pick_spec_material(spec, ('body', 'lower', 'base', 'stone', 'quern'), 'stone')
        mat_muller = pick_spec_material(spec, ('muller', 'upper', 'hand', 'stone', 'grinder'), 'flint' if mat_base == 'stone' else mat_base)

        # Sculpted smooth polar-ring oval lower saddle stone (Z = 0 .. 0.62*H) with zero corner pinches!
        base_h = H * 0.62
        bm = bmesh.new()
        n_segs = 32
        n_rad = 6
        top_rings, bot_rings = [], []
        for ri in range(1, n_rad + 1):
            rf = ri / n_rad  # 0..1 from center to outer oval rim
            tr, br = [], []
            for si in range(n_segs):
                a = 2.0 * math.pi * si / n_segs
                ca, sa = math.cos(a), math.sin(a)
                px = rf * (W * 0.50) * ca
                py = rf * (D * 0.50) * sa
                # Smooth concave saddle grinding basin scooping across center (deeper along Y, curved along X)
                saddle = base_h * 0.42 * ((1.0 - min(1.0, (rf * ca) ** 2)) * (1.0 - min(1.0, (rf * sa * 1.15) ** 2)))
                rim_drop = base_h * 0.16 * (max(0.0, (rf - 0.80) / 0.20) ** 1.8)
                n = (_value_noise(px * 16.0, py * 16.0, 1.3) - 0.5) * base_h * 0.035
                zt = base_h - saddle - rim_drop + n
                zb = base_h * 0.12 * (max(0.0, (rf - 0.78) / 0.22) ** 2.0)
                tr.append(bm.verts.new((px, py, max(zb + 0.015, zt))))
                br.append(bm.verts.new((px, py, max(0.0, zb))))
            top_rings.append(tr)
            bot_rings.append(br)
        # Center vertices
        c_top = bm.verts.new((0.0, 0.0, base_h * 0.58))
        c_bot = bm.verts.new((0.0, 0.0, 0.0))
        for si in range(n_segs):
            sn = (si + 1) % n_segs
            bm.faces.new((c_top, top_rings[0][si], top_rings[0][sn]))
            bm.faces.new((c_bot, bot_rings[0][sn], bot_rings[0][si]))
        for ri in range(n_rad - 1):
            for si in range(n_segs):
                sn = (si + 1) % n_segs
                bm.faces.new((top_rings[ri][si], top_rings[ri + 1][si], top_rings[ri + 1][sn], top_rings[ri][sn]))
                bm.faces.new((bot_rings[ri][si], bot_rings[ri][sn], bot_rings[ri + 1][sn], bot_rings[ri + 1][si]))
        # Smooth bulging outer stone flank wall connecting bottom rim to top rim
        mid_ring = []
        for si in range(n_segs):
            a = 2.0 * math.pi * si / n_segs
            px = (W * 0.515) * math.cos(a)
            py = (D * 0.515) * math.sin(a)
            zm = (top_rings[-1][si].co.z + bot_rings[-1][si].co.z) * 0.5
            mid_ring.append(bm.verts.new((px, py, zm)))
        for si in range(n_segs):
            sn = (si + 1) % n_segs
            bm.faces.new((bot_rings[-1][si], mid_ring[si], mid_ring[sn], bot_rings[-1][sn]))
            bm.faces.new((mid_ring[si], top_rings[-1][si], top_rings[-1][sn], mid_ring[sn]))
        lower = make_mesh_from_bm('QuernLowerStone', bm)
        register_part(lower, mat_base, parts, smooth=True)

        # Rounded loaf-shaped hand muller rubbing stone resting transversely across the concave basin
        muller_rx = W * 0.18
        muller_ry = D * 0.42
        muller_rz = H * 0.30
        bm_m = bmesh.new()
        bmesh.ops.create_uvsphere(bm_m, u_segments=22, v_segments=14, radius=1.0)
        for v in bm_m.verts:
            # Flat grinding underside, domed ergonomic palm-grip top
            z_mod = v.co.z * (0.45 if v.co.z < 0 else 1.0)
            v.co = Vector((v.co.x * muller_rx, v.co.y * muller_ry, z_mod * muller_rz))
        muller = make_mesh_from_bm('QuernHandMuller', bm_m)
        muller.location = Vector((W * 0.08, 0.0, base_h * 0.68 + muller_rz * 0.36))
        muller.rotation_euler = Euler((0.0, -0.08, 0.14), 'XYZ')
        register_part(muller, mat_muller, parts, smooth=True)

        return parts, [round(W * 0.08, 4), round(H * 0.82, 4), 0.0]

    if sub == 'crock':
        # Broad glazed stoneware/clay fermentation crock with water-seal gutter rim, twin lug handles, and fitted domed lid
        mat_crock = pick_spec_material(spec, ('body', 'crock', 'glaze', 'clay', 'vessel'), 'glaze')
        mat_lid = pick_spec_material(spec, ('lid', 'cap', 'trim', 'glaze'), mat_crock)

        max_r = min(W, D) * 0.45
        body_h = H * 0.82
        wall = max(0.012, max_r * 0.11)

        # Broad cylindrical-bellied stoneware body with stepped water-seal rim gutter
        crock_prof = [
            (0.0, 0.0),
            (max_r * 0.84, 0.0),
            (max_r * 0.90, body_h * 0.08),
            (max_r * 0.98, body_h * 0.32),
            (max_r * 1.00, body_h * 0.62),
            (max_r * 0.95, body_h * 0.84),
            (max_r * 1.04, body_h * 0.90),  # outer water-seal gutter flange
            (max_r * 1.04, body_h * 1.00),
            (max_r * 0.94, body_h * 1.00),
            (max_r * 0.92, body_h * 0.90),  # recessed water-seal trough
            (max_r * 0.82, body_h * 0.90),
            (max_r * 0.80, body_h * 0.98),  # inner collar lip
            (max_r * 0.72, body_h * 0.98),
            (max_r * 0.74, body_h * 0.62),
            (max_r * 0.70, body_h * 0.12),
            (0.0, body_h * 0.10),
        ]
        crock = create_lathe_z('FermentationCrock', crock_prof, segs=36, closed_loop=False)
        register_part(crock, mat_crock, parts, smooth=True)

        # Subtle decorative horizontal glaze bands / throwing rings around upper belly
        for bi, bz in enumerate((body_h * 0.34, body_h * 0.72)):
            band = create_torus(f'CrockBand_{bi}', max_r * 0.99, wall * 0.28, maj_segs=34, min_segs=6, loc=(0, 0, bz))
            register_part(band, mat_crock, parts, smooth=True)

        # Twin sturdy curved lug/ear handles on +/-X upper shoulders
        lug_r = max(0.009, max_r * 0.10)
        for sgn in (-1, 1):
            l_pts = [
                (sgn * max_r * 0.94, -max_r * 0.24, body_h * 0.76),
                (sgn * max_r * 1.16, -max_r * 0.16, body_h * 0.78),
                (sgn * max_r * 1.18, 0.0, body_h * 0.79),
                (sgn * max_r * 1.16, max_r * 0.16, body_h * 0.78),
                (sgn * max_r * 0.94, max_r * 0.24, body_h * 0.76),
            ]
            lug = create_tube(f'CrockHandle_{sgn}', l_pts, lug_r, sides=10, oval_ratio=0.72)
            register_part(lug, mat_crock, parts, smooth=True)

        # Fitted domed glazed lid seated in water-seal channel with turned knob handle (Z = 0.75*H..1.0*H)
        lid_prof = [
            (max_r * 0.87, body_h * 0.92),  # flange skirt dipping into gutter
            (max_r * 0.90, body_h * 1.01),
            (max_r * 0.86, H * 0.87),
            (max_r * 0.56, H * 0.91),
            (max_r * 0.16, H * 0.925),
            (max_r * 0.13, H * 0.955),      # knob neck
            (max_r * 0.24, H * 0.978),      # rounded knob crown
            (max_r * 0.20, H * 0.996),
            (0.0, H),
        ]
        lid = create_lathe_z('CrockLid', lid_prof, segs=36, closed_loop=False)
        register_part(lid, mat_lid, parts, smooth=True)

        return parts, [0.0, round(H * 0.96, 4), 0.0]

    mat_stone = pick_spec_material(spec, ('body', 'bowl', 'stone'), 'stone')
    mat_pestle = pick_spec_material(spec, ('pestle', 'handle', 'grinder'), mat_stone)

    r_max = min(W, D) * 0.48
    bowl_h = H * 0.74
    profile = [
        (0.0, 0.0),
        (r_max * 0.64, 0.0),
        (r_max * 0.72, bowl_h * 0.16),
        (r_max * 0.94, bowl_h * 0.52),
        (r_max * 1.00, bowl_h * 0.84),
        (r_max * 0.96, bowl_h * 1.00),
        (r_max * 0.76, bowl_h * 1.00),
        (r_max * 0.70, bowl_h * 0.74),
        (r_max * 0.54, bowl_h * 0.42),
        (r_max * 0.28, bowl_h * 0.26),
        (0.0, bowl_h * 0.24),
    ]
    bowl = create_lathe_z('StoneMortar', profile, segs=24, closed_loop=False)
    register_part(bowl, mat_stone, parts, smooth=True)

    # Tapered stone pestle resting diagonally inside the mortar cavity
    p0 = Vector((-r_max * 0.16, 0.0, bowl_h * 0.36))
    p1 = Vector((r_max * 0.58, 0.0, H * 0.96))
    pestle = create_stick_between('StonePestle', p0, p1, r_max * 0.22, r_max * 0.14, segs=16)
    register_part(pestle, mat_pestle, parts, smooth=True)
    # Rounded grinding tip + handle knob
    tip = create_sphere('PestleTip', r_max * 0.215, segs=14, rings=10, loc=p0)
    register_part(tip, mat_pestle, parts, smooth=True)
    knob = create_sphere('PestleKnob', r_max * 0.14, segs=12, rings=8, loc=p1)
    register_part(knob, mat_pestle, parts, smooth=True)

    return parts, [round(p1.x * 0.7, 4), round(H * 0.72, 4), 0.0]


def build_spindle(spec, dims):
    """Generic wooden drop spindle: tapered wooden shaft, carved whorl disc, wound fiber cop, and top yarn hook."""
    W, H, D = dims
    parts = []
    mat_wood = pick_spec_material(spec, ('body', 'shaft', 'wood', 'handle'), 'hardwood')
    mat_whorl = pick_spec_material(spec, ('whorl', 'disc', 'weight', 'rim'), 'wood')
    mat_fiber = pick_spec_material(spec, ('fiber', 'yarn', 'cord', 'wool', 'grass'), 'linen')

    # Tapered turned wooden shaft standing upright (Z = 0 .. H)
    whorl_r = min(W, D) * 0.48
    shaft_r = max(0.0045, min(H * 0.019, whorl_r * 0.19))
    whorl_z = H * 0.30
    whorl_h = max(0.010, H * 0.055)

    shaft_prof = [
        (0.0, 0.0),
        (shaft_r * 0.38, H * 0.012),
        (shaft_r * 0.78, H * 0.14),
        (shaft_r * 1.12, whorl_z),
        (shaft_r * 1.05, H * 0.56),
        (shaft_r * 0.80, H * 0.86),
        (shaft_r * 0.56, H * 0.94),  # carved yarn-catch groove
        (shaft_r * 0.88, H * 0.975),
        (shaft_r * 0.42, H * 0.996),
        (0.0, H),
    ]
    shaft = create_lathe_z('SpindleShaft', shaft_prof, segs=22, closed_loop=False)
    register_part(shaft, mat_wood, parts, smooth=True)

    # Carved domed wooden/stone whorl disc with turned rim bevel & decorative ring groove
    whorl_prof = [
        (shaft_r * 0.95, whorl_z - whorl_h * 0.45),
        (whorl_r * 0.78, whorl_z - whorl_h * 0.50),
        (whorl_r * 0.96, whorl_z - whorl_h * 0.32),
        (whorl_r * 1.00, whorl_z - whorl_h * 0.08),
        (whorl_r * 0.98, whorl_z + whorl_h * 0.22),
        (whorl_r * 0.80, whorl_z + whorl_h * 0.48),
        (whorl_r * 0.62, whorl_z + whorl_h * 0.42),  # turned groove
        (whorl_r * 0.52, whorl_z + whorl_h * 0.56),
        (shaft_r * 1.02, whorl_z + whorl_h * 0.62),
    ]
    whorl = create_lathe_z('SpindleWhorl', whorl_prof, segs=36, closed_loop=True)
    register_part(whorl, mat_whorl, parts, smooth=True)

    # Wound spun-fiber cop (plump sculpted core + helical yarn strand wraps) resting right above whorl
    cop_z0 = whorl_z + whorl_h * 0.56
    cop_h = H * 0.34
    cop_r_max = min(whorl_r * 0.64, shaft_r * 3.8)
    cop_prof = [
        (shaft_r * 1.04, cop_z0),
        (cop_r_max * 0.72, cop_z0 + cop_h * 0.16),
        (cop_r_max * 0.98, cop_z0 + cop_h * 0.42),
        (cop_r_max * 1.00, cop_z0 + cop_h * 0.58),
        (cop_r_max * 0.76, cop_z0 + cop_h * 0.82),
        (shaft_r * 1.04, cop_z0 + cop_h),
    ]
    cop_core = create_lathe_z('SpunCopCore', cop_prof, segs=26, closed_loop=False)
    register_part(cop_core, mat_fiber, parts, smooth=True)

    # Helical yarn wrap coils around the cop for unmistakable fiber texture
    yarn_r = max(0.0018, cop_r_max * 0.11)
    wrap_pts = []
    turns = 9.0
    steps = int(turns * 18)
    for i in range(steps + 1):
        u = i / steps
        ang = u * turns * 2.0 * math.pi
        z = cop_z0 + yarn_r + u * (cop_h - yarn_r * 2.0)
        bulge = math.sin(u * math.pi) ** 0.72
        rr = shaft_r * 1.08 + (cop_r_max - shaft_r) * bulge
        wrap_pts.append((rr * math.cos(ang), rr * math.sin(ang), z))
    yarn_coils = create_tube('YarnCoils', wrap_pts, yarn_r, sides=6, cyclic=False, cap_ends=True)
    register_part(yarn_coils, mat_fiber, parts, smooth=True)

    # Trailing spun thread climbing smoothly from top of cop to the upper catch notch
    lead_pts = []
    for k in range(16):
        u = k / 15.0
        ang = u * 2.5 * math.pi
        z = (cop_z0 + cop_h * 0.92) + u * (H * 0.945 - (cop_z0 + cop_h * 0.92))
        rr = shaft_r * (1.18 - 0.25 * u)
        lead_pts.append((rr * math.cos(ang), rr * math.sin(ang), z))
    lead = create_tube('YarnLead', lead_pts, yarn_r * 0.72, sides=6)
    register_part(lead, mat_fiber, parts, smooth=True)

    grip = [0.0, round(H * 0.78, 4), 0.0]
    return parts, grip


def build_mat(spec, dims):
    """Flat woven/braided reed & grass mat with over-under relief slats and stitched border."""
    W, H, D = dims
    parts = []
    mat_reed = pick_spec_material(spec, ('body', 'reed', 'grass', 'weave'), 'reed')
    mat_alt = pick_spec_material(spec, ('weft', 'accent', 'fiber', 'cord'), 'grass')
    mat_border = pick_spec_material(spec, ('border', 'trim', 'binding', 'stitch', 'leather'), 'leather')

    # Keep flat mat crisp and thin with genuine woven 3D over-under undulations
    mat_t = min(H, max(0.012, min(W, D) * 0.028))
    border_r = mat_t * 0.62
    inner_w = max(0.04, W - border_r * 2.6)
    inner_d = max(0.04, D - border_r * 2.6)

    # Subtle woven backing sheet so there are zero see-through pinholes between reeds
    backing = create_box('MatBacking', (inner_w * 0.99, inner_d * 0.99, mat_t * 0.36),
                         loc=(0.0, 0.0, mat_t * 0.36), bevel=mat_t * 0.08)
    register_part(backing, mat_alt, parts, smooth=True)

    # Over-under undulating reed warp strips along X
    n_rows = 10
    n_cols = 14
    strip_r = min(inner_d / (n_rows * 2.15), inner_w / (n_cols * 2.15), mat_t * 0.42)
    wave_amp = mat_t * 0.24
    base_z = mat_t * 0.50

    for r in range(n_rows):
        y = -inner_d * 0.5 + (r + 0.5) * (inner_d / n_rows)
        pts = []
        for c in range(n_cols + 1):
            x = -inner_w * 0.5 + (c / n_cols) * inner_w
            z = base_z + (1 if ((c + r) % 2 == 0) else -1) * wave_amp
            pts.append((x, y, z))
        strip = create_tube(f'MatWarp_{r}', pts, strip_r, sides=6, cyclic=False, cap_ends=True, oval_ratio=0.45)
        register_part(strip, mat_reed, parts, smooth=True)

    # Interlaced weft strips along Y
    for c in range(n_cols):
        x = -inner_w * 0.5 + (c + 0.5) * (inner_w / n_cols)
        pts = []
        for r in range(n_rows + 1):
            y = -inner_d * 0.5 + (r / n_rows) * inner_d
            z = base_z + (-1 if ((c + r) % 2 == 0) else 1) * wave_amp
            pts.append((x, y, z))
        strip = create_tube(f'MatWeft_{c}', pts, strip_r * 0.94, sides=6, cyclic=False, cap_ends=True, oval_ratio=0.45)
        register_part(strip, mat_alt, parts, smooth=True)

    # Rounded rectangular braided perimeter border rail
    hw, hd = W * 0.5 - border_r, D * 0.5 - border_r
    cr = min(hw, hd) * 0.12
    border_pts = []
    corners = [
        (hw - cr, hd - cr, 0.0, math.pi * 0.5),
        (-hw + cr, hd - cr, math.pi * 0.5, math.pi),
        (-hw + cr, -hd + cr, math.pi, math.pi * 1.5),
        (hw - cr, -hd + cr, math.pi * 1.5, math.pi * 2.0),
    ]
    for cx, cy, a0, a1 in corners:
        for k in range(5):
            a = a0 + (a1 - a0) * (k / 4.0)
            border_pts.append((cx + cr * math.cos(a), cy + cr * math.sin(a), border_r))
    border = create_tube('MatBorder', border_pts, border_r, sides=8, cyclic=True, oval_ratio=0.72)
    register_part(border, mat_border, parts, smooth=True)

    # Visible whip-stitch binding loops spaced evenly around all 4 edges
    stitch_r = border_r * 0.30
    n_st_x = 10
    for i in range(n_st_x):
        u = (i + 0.5) / n_st_x
        sx = -hw + cr + u * (2.0 * (hw - cr))
        for sgn in (-1, 1):
            st = create_torus(f'StitchX_{i}_{sgn}', border_r * 1.05, stitch_r, maj_segs=10, min_segs=5,
                              loc=(sx, sgn * hd, border_r), rot=(0, math.pi * 0.5, 0), scale=(0.76, 1.0, 1.0))
            register_part(st, mat_reed, parts, smooth=True)
    n_st_y = 7
    for j in range(n_st_y):
        u = (j + 0.5) / n_st_y
        sy = -hd + cr + u * (2.0 * (hd - cr))
        for sgn in (-1, 1):
            st = create_torus(f'StitchY_{j}_{sgn}', border_r * 1.05, stitch_r, maj_segs=10, min_segs=5,
                              loc=(sgn * hw, sy, border_r), rot=(math.pi * 0.5, 0, 0), scale=(1.0, 0.76, 1.0))
            register_part(st, mat_reed, parts, smooth=True)

    grip = [0.0, round(border_r, 4), 0.0]
    return parts, grip


ARCHETYPE_ALIASES = {
    'cordage': build_cordage, 'rope': build_cordage, 'string': build_cordage, 'twine': build_cordage, 'cord': build_cordage, 'net': build_cordage,
    'bow': build_bow, 'sling': build_bow, 'atlatl': build_bow,
    'arrow': build_arrow, 'dart': build_arrow, 'harpoon': build_arrow, 'spear': build_arrow,
    'pot': build_pot, 'bowl': build_pot, 'jar': build_pot, 'jug': build_pot, 'pitcher': build_pot, 'vessel': build_pot, 'amphora': build_pot, 'cup': build_pot, 'mug': build_pot, 'bucket': build_pot, 'pail': build_pot, 'tub': build_pot,
    'basket': build_basket, 'creel': build_basket, 'hamper': build_basket, 'cradle': build_basket,
    'trap': build_trap, 'snare': build_trap, 'deadfall': build_trap, 'weir': build_trap,
    'raft': build_raft, 'boat': build_raft, 'canoe': build_raft, 'dugout': build_raft, 'sled': build_raft, 'sledge': build_raft, 'travois': build_raft,
    'clothing': build_clothing, 'cloak': build_clothing, 'tunic': build_clothing, 'moccasin': build_clothing, 'boot': build_clothing, 'shoe': build_clothing, 'hat': build_clothing, 'pouch': build_clothing, 'satchel': build_clothing, 'bag': build_clothing,
    'wheel': build_wheel, 'cart': build_wheel, 'pulley': build_wheel, 'loom': build_wheel,
    'spindle': build_spindle, 'drop_spindle': build_spindle, 'whorl': build_spindle,
    'mat': build_mat, 'braided_mat': build_mat, 'woven_mat': build_mat, 'rug': build_mat, 'pad': build_mat, 'carpet': build_mat, 'blanket': build_mat,
    'tool': build_tool, 'axe': build_tool, 'adze': build_tool, 'knife': build_tool, 'dagger': build_tool, 'chisel': build_tool, 'hammer': build_tool, 'mallet': build_tool, 'maul': build_tool, 'hoe': build_tool, 'needle': build_tool, 'hook': build_tool, 'fishhook': build_tool, 'awl': build_tool, 'saw': build_tool,
    'furniture': build_furniture, 'bench': build_furniture, 'table': build_furniture, 'rack': build_furniture, 'drying_rack': build_furniture, 'ladder': build_furniture, 'torch': build_furniture, 'lamp': build_furniture, 'oil_lamp': build_furniture, 'chair': build_furniture, 'stool': build_furniture,
    'mortar': build_mortar, 'kiln': build_mortar, 'oven': build_mortar, 'bellows': build_mortar, 'fermenter': build_mortar, 'crock': build_mortar, 'quern': build_mortar, 'millstone': build_mortar, 'press': build_mortar, 'crucible': build_mortar, 'filter': build_mortar,
}


def infer_archetype(spec: dict) -> tuple:
    kind = (spec.get('kind') or '').lower()
    if kind in ARCHETYPE_ALIASES:
        parent_fn = ARCHETYPE_ALIASES[kind]
        label_l = (spec.get('label') or '').lower()
        for key, fn in ARCHETYPE_ALIASES.items():
            if fn is parent_fn and key != kind and _word_match(label_l, (key,)):
                return key, parent_fn
        return kind, parent_fn

    # Prioritize label over shapeNotes using word-boundary matching so incidental words never mis-route
    for field in ((spec.get('label') or '').lower(), (spec.get('shapeNotes') or '').lower()):
        if not field:
            continue
        for key, fn in ARCHETYPE_ALIASES.items():
            if _word_match(field, (key,)):
                return key, fn

    props = spec.get('properties') or {}
    if float(props.get('containerMl') or 0) > 0:
        return 'pot', build_pot
    if float(props.get('buoyancy') or 0) > 0.5:
        return 'raft', build_raft
    if float(props.get('tensile') or 0) > 0.5:
        return 'cordage', build_cordage
    if float(props.get('sharpness') or 0) > 0.4:
        return 'tool', build_tool
    return 'tool', build_tool


# ---------------------------------------------------------------------------
# Tier 2: Safe Declarative 3D Recipe Interpreter (glTF Y-up -> Blender Z-up)
# ---------------------------------------------------------------------------

# Convert glTF Y-up coordinate (x, y, z) -> Blender Z-up (x, -z, y)
GLTF_TO_BLENDER_MAT = Matrix((
    (1.0,  0.0,  0.0, 0.0),
    (0.0,  0.0, -1.0, 0.0),
    (0.0,  1.0,  0.0, 0.0),
    (0.0,  0.0,  0.0, 1.0),
))
BLENDER_TO_GLTF_MAT = GLTF_TO_BLENDER_MAT.inverted()


def gltf_vec_to_blender(v) -> Vector:
    return Vector((float(v[0]), -float(v[2]), float(v[1])))


def apply_gltf_transform(obj: bpy.types.Object, part: dict):
    """Apply pos/rotDeg/scale defined in glTF Y-up space to a Blender Z-up object."""
    pos = part.get('pos') or [0.0, 0.0, 0.0]
    rot_deg = part.get('rotDeg') or [0.0, 0.0, 0.0]
    scl = part.get('scale') or [1.0, 1.0, 1.0]

    t_gltf = Matrix.Translation(Vector((float(pos[0]), float(pos[1]), float(pos[2]))))
    r_gltf = Euler((math.radians(rot_deg[0]), math.radians(rot_deg[1]), math.radians(rot_deg[2])), 'XYZ').to_matrix().to_4x4()
    s_gltf = Matrix.Diagonal((float(scl[0]), float(scl[1]), float(scl[2]), 1.0))

    m_gltf = t_gltf @ r_gltf @ s_gltf
    m_blender = GLTF_TO_BLENDER_MAT @ m_gltf @ BLENDER_TO_GLTF_MAT
    obj.matrix_world = m_blender @ obj.matrix_world


def _subdivide_catmull_rom(pts_b: list, radii, cyclic: bool, subdivs: int = 3):
    """Smoothly interpolate coarse Tier-2 tube_curve control polylines using centripetal-safe Catmull-Rom."""
    n = len(pts_b)
    if n < 3 or subdivs <= 1:
        return pts_b, radii
    if isinstance(radii, (int, float)):
        r_list = [float(radii)] * n
        scalar_r = True
    else:
        r_list = [float(r) for r in radii]
        while len(r_list) < n:
            r_list.append(r_list[-1] if r_list else 0.005)
        scalar_r = False

    out_pts = []
    out_rads = []
    seg_count = n if cyclic else n - 1
    for i in range(seg_count):
        if cyclic:
            p0 = pts_b[(i - 1) % n]
            p1 = pts_b[i % n]
            p2 = pts_b[(i + 1) % n]
            p3 = pts_b[(i + 2) % n]
            r1 = r_list[i % n]
            r2 = r_list[(i + 1) % n]
        else:
            p0 = pts_b[max(0, i - 1)]
            p1 = pts_b[i]
            p2 = pts_b[i + 1]
            p3 = pts_b[min(n - 1, i + 2)]
            r1 = r_list[i]
            r2 = r_list[i + 1]
        steps = subdivs if (cyclic or i < seg_count - 1) else subdivs + 1
        for k in range(steps):
            t = k / float(subdivs)
            t2 = t * t
            t3 = t2 * t
            pt = 0.5 * (
                (2.0 * p1)
                + (-p0 + p2) * t
                + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
                + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
            )
            out_pts.append(pt)
            out_rads.append(r1 + (r2 - r1) * t)
    return out_pts, (radii if scalar_r else out_rads)


def build_recipe_part(part: dict, default_mat: str, idx_prefix: str) -> list:
    ptype = (part.get('type') or '').lower()
    explicit_mat = part.get('material')
    mat_key = resolve_material_preset(explicit_mat or default_mat)
    smooth = bool(part.get('smooth', True))

    if ptype == 'radial_array':
        count = max(1, min(64, int(part.get('count', 6))))
        axis = (part.get('axis') or 'y').lower()
        rad_off = float(part.get('radiusOffset') or 0.0)
        child_spec = part.get('part') or part.get('child') or {}
        if not child_spec:
            return []
        out = []
        for i in range(count):
            ang = 2.0 * math.pi * i / count
            child_objs = build_recipe_part(child_spec, mat_key, f'{idx_prefix}_arr{i}')
            for co in child_objs:
                if rad_off != 0.0:
                    # Translate perpendicular to the rotation axis:
                    # glTF X (Blender X) -> offset along Blender Z (glTF +Y)
                    # glTF Y (Blender Z) -> offset along Blender X (glTF +X)
                    # glTF Z (Blender -Y) -> offset along Blender X (glTF +X)
                    if axis == 'x':
                        co.matrix_world = Matrix.Translation((0.0, 0.0, rad_off)) @ co.matrix_world
                    else:
                        co.matrix_world = Matrix.Translation((rad_off, 0.0, 0.0)) @ co.matrix_world
                # Rotate around glTF axis (glTF Y -> Blender Z, glTF Z -> Blender -Y, glTF X -> Blender X)
                if axis == 'x':
                    rot_m = Matrix.Rotation(ang, 4, 'X')
                elif axis == 'z':
                    rot_m = Matrix.Rotation(-ang, 4, 'Y')
                else:
                    rot_m = Matrix.Rotation(ang, 4, 'Z')
                co.matrix_world = rot_m @ co.matrix_world
                apply_gltf_transform(co, part)
                out.append(co)
        return out

    if ptype == 'boolean_diff':
        target_objs = build_recipe_part(part['target'], mat_key, f'{idx_prefix}_tgt')
        target_objs = [o for o in target_objs if isinstance(o.data, bpy.types.Mesh) and len(o.data.polygons) > 0]
        if not target_objs:
            return []
        # If target expanded to multiple objects (e.g. radial_array), join into one target so none leak
        if len(target_objs) > 1:
            bpy.ops.object.select_all(action='DESELECT')
            for o in target_objs:
                o.select_set(True)
            bpy.context.view_layer.objects.active = target_objs[0]
            bpy.ops.object.join()
        target = target_objs[0]
        cutters = []
        for ci, cspec in enumerate(part.get('cutters') or []):
            cutters.extend(build_recipe_part(cspec, mat_key, f'{idx_prefix}_cut{ci}'))
        apply_boolean_diff(target, cutters)
        apply_gltf_transform(target, part)
        # Only override target material if boolean_diff explicitly specifies one
        if explicit_mat:
            target['forge_mat'] = mat_key
            mat = get_material(mat_key)
            if target.data.materials:
                target.data.materials[0] = mat
            else:
                target.data.materials.append(mat)
        target['forge_crisp_normals'] = 'edge_split'
        return [target]

    # Primitive builders (created in Blender Z-up corresponding to glTF Y-up local frame)
    obj = None
    crisp_mode = None
    if ptype == 'box' or ptype == 'bevel_box':
        sz = part.get('size') or [
            float(part.get('width', 0.1)),
            float(part.get('height', 0.1)),
            float(part.get('depth', 0.1)),
        ]
        # Map glTF [w, h, d] -> Blender [w, d, h], sanitized to positive dimensions
        b_size = (
            max(0.001, abs(float(sz[0]))),
            max(0.001, abs(float(sz[2]))),
            max(0.001, abs(float(sz[1]))),
        )
        bev = max(0.0, float(part.get('bevel', min(b_size) * 0.08 if ptype == 'bevel_box' else 0.0)))
        segs = max(1, min(6, int(part.get('segments', 3 if ptype == 'bevel_box' else 1))))
        obj = create_box(f'{idx_prefix}_{ptype}', b_size, bevel=bev, segments=segs)
        smooth = bool(part['smooth']) if 'smooth' in part else (ptype == 'bevel_box')
        if smooth and bev > 0.0:
            crisp_mode = 'weighted'

    elif ptype == 'cylinder':
        r = abs(float(part.get('radius', 0.05)))
        r_top = abs(float(part.get('radiusTop', r)))
        r_bot = abs(float(part.get('radiusBottom', r)))
        if r_top < 1e-4 and r_bot < 1e-4:
            r_top = r_bot = 0.01
        h = max(0.001, abs(float(part.get('height', part.get('length', 0.2)))))
        segs = max(3, min(64, int(part.get('segments', 28))))
        cap = not bool(part.get('openEnded', False))
        obj = create_cylinder(f'{idx_prefix}_cyl', r_bot, r_top, h, segs=segs, cap=cap)
        if smooth:
            crisp_mode = 'edge_split'

    elif ptype == 'cone':
        r_bot = abs(float(part.get('radiusBottom', part.get('radius', 0.05))))
        r_top = abs(float(part.get('radiusTop', 0.0)))
        if r_bot < 1e-4 and r_top < 1e-4:
            r_bot = 0.01
        h = max(0.001, abs(float(part.get('height', 0.2))))
        segs = max(3, min(64, int(part.get('segments', 24))))
        obj = create_cylinder(f'{idx_prefix}_cone', r_bot, r_top, h, segs=segs, cap=True)
        if smooth:
            crisp_mode = 'edge_split'

    elif ptype == 'sphere':
        r = max(0.001, abs(float(part.get('radius', 0.05))))
        segs = max(4, min(48, int(part.get('segments', 24))))
        rings = max(3, min(32, int(part.get('rings', 16))))
        obj = create_sphere(f'{idx_prefix}_sph', r, segs=segs, rings=rings)

    elif ptype == 'torus':
        maj = max(0.002, abs(float(part.get('majorRadius', 0.08))))
        mn = max(0.0005, abs(float(part.get('minorRadius', 0.015))))
        maj_s = max(6, min(64, int(part.get('majorSegments', 32))))
        min_s = max(4, min(32, int(part.get('minorSegments', 14))))
        obj = create_torus(f'{idx_prefix}_tor', maj, mn, maj_segs=maj_s, min_segs=min_s)

    elif ptype == 'lathe':
        prof = [(max(0.0, abs(float(p[0]))), float(p[1])) for p in (part.get('profile') or [])]
        segs = max(3, min(64, int(part.get('segments', 28))))
        closed = bool(part.get('cyclic', False))
        obj = create_lathe_z(f'{idx_prefix}_lathe', prof, segs=segs, closed_loop=closed)
        if smooth:
            crisp_mode = 'edge_split'

    elif ptype == 'tube_curve':
        pts_b = [gltf_vec_to_blender(p) for p in (part.get('points') or [])]
        r = part.get('radii') or max(0.0005, abs(float(part.get('radius', 0.01))))
        sides = max(3, min(32, int(part.get('segments', 10))))
        cyc = bool(part.get('cyclic', False))
        cap = not bool(part.get('openEnded', False))
        if smooth and 3 <= len(pts_b) <= 14:
            subdivs = 3 if len(pts_b) <= 8 else 2
            pts_b, r = _subdivide_catmull_rom(pts_b, r, cyc, subdivs=subdivs)
        obj = create_tube(f'{idx_prefix}_tube', pts_b, r, sides=sides, cyclic=cyc, cap_ends=cap)

    elif ptype == 'helix':
        r = max(0.002, abs(float(part.get('radius', 0.06))))
        h = max(0.002, abs(float(part.get('height', 0.2))))
        turns = max(0.1, min(20.0, abs(float(part.get('turns', 3.0)))))
        tr = max(0.0008, abs(float(part.get('tubeRadius', 0.008))))
        spt = max(6, min(32, int(part.get('stepsPerTurn', 20))))
        sides = max(4, min(16, int(part.get('segments', 8))))
        total_steps = max(8, min(320, int(turns * spt)))
        pts = []
        for i in range(total_steps + 1):
            u = i / total_steps
            ang = u * turns * 2.0 * math.pi
            pts.append((r * math.cos(ang), r * math.sin(ang), u * h))
        obj = create_tube(f'{idx_prefix}_helix', pts, tr, sides=sides)

    if obj is None or not isinstance(obj.data, bpy.types.Mesh) or len(obj.data.polygons) == 0:
        if obj is not None and obj.name in bpy.data.objects:
            bpy.data.objects.remove(obj, do_unlink=True)
        return []

    apply_gltf_transform(obj, part)
    obj['forge_mat'] = mat_key
    if crisp_mode:
        obj['forge_crisp_normals'] = crisp_mode
    mat = get_material(mat_key)
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)
    set_smooth(obj, smooth)
    return [obj]


def build_from_recipe(spec: dict, dims):
    parts = []
    default_mat = pick_spec_material(spec, ('body',), 'wood')
    for idx, pspec in enumerate(spec['recipe']['parts']):
        created = build_recipe_part(pspec, default_mat, f'Part{idx}')
        for obj in created:
            if obj not in parts:
                parts.append(obj)
    grip = [0.0, round(dims[1] * 0.5, 4), 0.0]
    return parts, grip


# ---------------------------------------------------------------------------
# Normalization, Decimation, GLB Export, & RTX 5090 Studio Preview
# ---------------------------------------------------------------------------

def compute_world_bounds(objs: list):
    mn = Vector((1e9, 1e9, 1e9))
    mx = Vector((-1e9, -1e9, -1e9))
    deps = bpy.context.evaluated_depsgraph_get()
    for obj in objs:
        eo = obj.evaluated_get(deps)
        mesh = eo.to_mesh()
        mw = eo.matrix_world
        for v in mesh.vertices:
            p = mw @ v.co
            mn.x = min(mn.x, p.x)
            mn.y = min(mn.y, p.y)
            mn.z = min(mn.z, p.z)
            mx.x = max(mx.x, p.x)
            mx.y = max(mx.y, p.y)
            mx.z = max(mx.z, p.z)
        eo.to_mesh_clear()
    return mn, mx


def count_triangles(objs: list) -> int:
    deps = bpy.context.evaluated_depsgraph_get()
    total = 0
    for obj in objs:
        eo = obj.evaluated_get(deps)
        mesh = eo.to_mesh()
        mesh.calc_loop_triangles()
        total += len(mesh.loop_triangles)
        eo.to_mesh_clear()
    return total


def apply_crisp_normals(objs: list):
    """Apply zero-triangle-overhead crisp shading on Tier-2 smooth primitives after decimation/scaling:
    - 'weighted': WeightedNormal keeps large flat faces crisp while bevels stay smooth
    - 'edge_split': EdgeSplit at 52 deg keeps curved walls smooth while sharp rims/caps stay razor clean"""
    for obj in objs:
        mode = obj.get('forge_crisp_normals')
        if not mode or not isinstance(obj.data, bpy.types.Mesh) or len(obj.data.polygons) == 0:
            continue
        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        try:
            if mode == 'weighted':
                mod = obj.modifiers.new(name='ForgeWeightedNormal', type='WEIGHTED_NORMAL')
                mod.keep_sharp = True
                bpy.ops.object.modifier_apply(modifier=mod.name)
            elif mode == 'edge_split':
                mod = obj.modifiers.new(name='ForgeEdgeSplit', type='EDGE_SPLIT')
                mod.use_edge_angle = True
                mod.split_angle = math.radians(52.0)
                bpy.ops.object.modifier_apply(modifier=mod.name)
        except Exception:
            for mname in ('ForgeWeightedNormal', 'ForgeEdgeSplit'):
                if mname in obj.modifiers:
                    obj.modifiers.remove(obj.modifiers[mname])


def normalize_and_ground(objs: list, dims_m: list, grip_hint: list):
    """Scale strictly to exact dims_m = [W, H, D] on all 3 axes, center X/Y at 0, ground min_Z at 0.
    Must be called AFTER decimation so final exported GLB matches dimsM (<1mm) and baseCenter=(0,0,0)."""
    bpy.context.view_layer.update()
    mn, mx = compute_world_bounds(objs)
    if mn.x > mx.x or mn.y > mx.y or mn.z > mx.z:
        raise RuntimeError('Cannot normalize empty mesh bounds (zero vertices)')
    size = mx - mn
    W, H, D = float(dims_m[0]), float(dims_m[1]), float(dims_m[2])
    # Target Blender extents: X=W, Y=D, Z=H (glTF Y-up: X=W, Y=H, Z=D)
    sx = W / max(size.x, 1e-5)
    sy = D / max(size.y, 1e-5)
    sz = H / max(size.z, 1e-5)

    cx = (mn.x + mx.x) * 0.5
    cy = (mn.y + mx.y) * 0.5
    min_z = mn.z

    t_to_origin = Matrix.Translation((-cx, -cy, -min_z))
    s_mat = Matrix.Diagonal((sx, sy, sz, 1.0))
    xform = s_mat @ t_to_origin

    for obj in objs:
        obj.matrix_world = xform @ obj.matrix_world

    # Bake transforms directly into mesh geometry so glTF POSITION accessors have exact bounds
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # Re-check and snap any micro-drift to exact [W, H, D] and baseCenter (0, 0, 0)
    mn2, mx2 = compute_world_bounds(objs)
    sz2 = mx2 - mn2
    fsx = W / max(sz2.x, 1e-5)
    fsy = D / max(sz2.y, 1e-5)
    fsz = H / max(sz2.z, 1e-5)
    fix = Matrix.Diagonal((fsx, fsy, fsz, 1.0)) @ Matrix.Translation(
        (-(mn2.x + mx2.x) * 0.5, -(mn2.y + mx2.y) * 0.5, -mn2.z)
    )
    for obj in objs:
        obj.matrix_world = fix @ obj.matrix_world
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # Crisp normals after final scale bake (0 added triangles) and before vertex color painting
    apply_crisp_normals(objs)

    mn3, mx3 = compute_world_bounds(objs)
    final_h = mx3.z - mn3.z

    # Paint vertex colors in final normalized world coordinates
    for obj in objs:
        paint_vertex_colors(obj, obj.get('forge_mat', 'wood'), mn3.z, final_h)

    # Scale grip_hint into final glTF Y-up meters and strictly clamp inside [-W/2..+W/2, 0..H, -D/2..+D/2]
    gx = (float(grip_hint[0]) - cx) * sx
    gy = (float(grip_hint[1]) - min_z) * sz
    gz = (float(grip_hint[2]) + cy) * sy
    half_w = (mx3.x - mn3.x) * 0.5
    half_d = (mx3.y - mn3.y) * 0.5
    grip_out = [
        round(max(-half_w, min(half_w, gx)), 4),
        round(max(0.0, min(final_h, gy)), 4),
        round(max(-half_d, min(half_d, gz)), 4),
    ]
    return mn3, mx3, grip_out


def decimate_to_budget(objs: list, max_triangles: int):
    for attempt in range(6):
        tris = count_triangles(objs)
        if tris <= max_triangles:
            return tris
        ratio = max(0.06, min(0.95, (max_triangles * 0.88) / max(tris, 1)))
        min_polys = 24 if attempt < 2 else (12 if attempt < 4 else 6)
        for obj in objs:
            mesh = obj.data
            if not isinstance(mesh, bpy.types.Mesh) or len(mesh.polygons) < min_polys:
                continue
            backup = mesh.copy()
            mod = obj.modifiers.new(name=f'Decimate_{attempt}', type='DECIMATE')
            mod.decimate_type = 'COLLAPSE'
            mod.ratio = ratio
            bpy.ops.object.select_all(action='DESELECT')
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            try:
                bpy.ops.object.modifier_apply(modifier=mod.name)
            except Exception:
                if mod.name in obj.modifiers:
                    obj.modifiers.remove(mod)
            if len(obj.data.polygons) == 0:
                old = obj.data
                obj.data = backup
                if old != backup and old.users == 0:
                    bpy.data.meshes.remove(old)
            else:
                if backup.users == 0:
                    bpy.data.meshes.remove(backup)
    return count_triangles(objs)


def export_static_glb(objs: list, out_glb: str):
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]

    rna_props = set(bpy.ops.export_scene.gltf.get_rna_type().properties.keys())
    kwargs = {
        'filepath': out_glb,
        'export_format': 'GLB',
        'export_yup': True,
        'export_apply': True,
        'export_animations': False,
        'export_cameras': False,
        'export_lights': False,
        'export_draco_mesh_compression_enable': False,
        'use_selection': True,
    }
    if 'export_vertex_color' in rna_props:
        kwargs['export_vertex_color'] = 'MATERIAL'
    elif 'export_colors' in rna_props:
        kwargs['export_colors'] = True

    filtered = {k: v for k, v in kwargs.items() if k in rna_props}
    bpy.ops.export_scene.gltf(**filtered)


def configure_cycles_gpu(scene):
    """Enable RTX 5090 Cycles OPTIX (fallback CUDA -> CPU -> EEVEE) and return (engine, device_str)."""
    scene.render.engine = 'CYCLES'
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        for backend in ('OPTIX', 'CUDA'):
            try:
                prefs.compute_device_type = backend
                prefs.get_devices()
                gpus = [d for d in prefs.devices if d.type == backend]
                if gpus:
                    for d in prefs.devices:
                        d.use = (d.type == backend)
                    scene.cycles.device = 'GPU'
                    scene.cycles.samples = 48
                    scene.cycles.use_adaptive_sampling = True
                    scene.cycles.use_denoising = True
                    if backend == 'OPTIX':
                        try:
                            scene.cycles.denoiser = 'OPTIX'
                        except Exception:
                            pass
                    dev_name = f'{backend}: ' + ', '.join(g.name for g in gpus)
                    print(f'[world-forge] Cycles GPU active: {dev_name}', flush=True)
                    return 'CYCLES', dev_name
            except Exception as exc:
                print(f'[world-forge] Cycles {backend} probe failed: {exc}', flush=True)
    except Exception as exc:
        print(f'[world-forge] Cycles addon unavailable: {exc}', flush=True)

    # Fallback EEVEE
    eng_items = {item.identifier for item in scene.render.bl_rna.properties['engine'].enum_items}
    eevee = 'BLENDER_EEVEE_NEXT' if 'BLENDER_EEVEE_NEXT' in eng_items else 'BLENDER_EEVEE'
    scene.render.engine = eevee
    return eevee, 'CPU/EEVEE'


def render_studio_preview(objs: list, mn: Vector, mx: Vector, out_png: str):
    scene = bpy.context.scene
    engine, device_str = configure_cycles_gpu(scene)

    # AgX / Filmic color management
    try:
        scene.view_settings.view_transform = 'AgX'
        scene.view_settings.look = 'AgX - Medium High Contrast'
    except Exception:
        try:
            scene.view_settings.view_transform = 'Filmic'
        except Exception:
            pass
    scene.view_settings.exposure = 0.08

    # Warm neutral studio world
    world = bpy.data.worlds.new('ForgeStudioWorld')
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get('Background')
    if bg:
        bg.inputs[0].default_value = (0.86, 0.85, 0.82, 1.0)
        bg.inputs[1].default_value = 0.55

    size = mx - mn
    center = (mn + mx) * 0.5
    radius = max(0.04, size.length * 0.5)

    # Subtle matte warm plaster studio floor at Z = -0.0005
    floor_s = max(radius * 18.0, 2.0)
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=floor_s)
    floor_obj = make_mesh_from_bm('StudioFloor', bm)
    floor_obj.location = Vector((0.0, 0.0, -0.0005))
    fmat = bpy.data.materials.new('StudioFloorMat')
    fmat.use_nodes = True
    fbsdf = fmat.node_tree.nodes.get('Principled BSDF')
    if fbsdf:
        fbsdf.inputs['Base Color'].default_value = (0.87, 0.86, 0.83, 1.0)
        fbsdf.inputs['Roughness'].default_value = 0.92
    floor_obj.data.materials.append(fmat)

    # 3-Point Studio Lighting scaled cleanly to object radius
    def add_area_light(name, loc, energy, color, light_size):
        ldata = bpy.data.lights.new(name=name, type='AREA')
        ldata.energy = energy
        ldata.color = color
        ldata.size = light_size
        lobj = bpy.data.objects.new(name=name, object_data=ldata)
        scene.collection.objects.link(lobj)
        lobj.location = Vector(loc)
        direction = center - lobj.location
        lobj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
        return lobj

    dist_l = radius * 4.2
    p_scale = (dist_l ** 2) * 3.2
    # Key (warm right-front)
    add_area_light('KeyLight', (center.x + dist_l * 0.72, center.y - dist_l * 0.82, center.z + dist_l * 0.92),
                   p_scale * 2.5, (1.0, 0.96, 0.90), radius * 2.2)
    # Fill (cool left-front)
    add_area_light('FillLight', (center.x - dist_l * 0.95, center.y - dist_l * 0.55, center.z + dist_l * 0.45),
                   p_scale * 0.95, (0.86, 0.92, 1.0), radius * 3.0)
    # Rim (crisp back-left highlight)
    add_area_light('RimLight', (center.x - dist_l * 0.55, center.y + dist_l * 0.95, center.z + dist_l * 0.85),
                   p_scale * 1.45, (1.0, 0.95, 0.86), radius * 1.8)

    # Camera framed tightly on hero bounding sphere (50mm lens, 3/4 view from -Y/+X elevated)
    cam_data = bpy.data.cameras.new('StudioCam')
    cam_data.lens = 55.0
    cam_data.clip_start = max(0.002, radius * 0.02)
    cam_data.clip_end = max(50.0, radius * 80.0)
    cam_obj = bpy.data.objects.new('StudioCam', cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    # Choose optimal azimuth/elevation so wide flat objects (raft, flute) read clearly
    aspect_flat = size.z / max(max(size.x, size.y), 1e-4)
    elev = math.radians(34.0 if aspect_flat < 0.35 else 21.0)
    azim = math.radians(-32.0)  # front-right 3/4 view looking toward +Y

    fov = 2.0 * math.atan((cam_data.sensor_width * 0.5) / cam_data.lens)
    cam_dist = (radius / math.sin(fov * 0.5)) * 1.12

    cam_dir = Vector((
        math.sin(-azim) * math.cos(elev),
        -math.cos(-azim) * math.cos(elev),
        math.sin(elev),
    ))
    cam_obj.location = center + cam_dir * cam_dist
    cam_obj.rotation_euler = (center - cam_obj.location).to_track_quat('-Z', 'Y').to_euler()

    scene.render.resolution_x = 512
    scene.render.resolution_y = 512
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)

    return engine, device_str


# ---------------------------------------------------------------------------
# Main CLI Entrypoint
# ---------------------------------------------------------------------------

def main():
    t0 = time.time()
    argv = sys.argv
    if '--' not in argv:
        raise SystemExit('Missing -- separator for script arguments')
    args = argv[argv.index('--') + 1:]
    if len(args) < 4:
        raise SystemExit('Usage: forge_mesh.py <spec.json> <out.glb> <out_preview.png> <out_meta.json> [max_triangles]')

    spec_path, out_glb, out_preview, out_meta = args[0], args[1], args[2], args[3]
    max_triangles = int(args[4]) if len(args) >= 5 else 4000

    with open(spec_path, 'r', encoding='utf-8') as f:
        spec = json.load(f)

    clear_scene()
    dims = [float(x) for x in spec.get('dimsM', [0.5, 0.5, 0.5])]

    if spec.get('recipe') and spec['recipe'].get('parts'):
        archetype = 'recipe'
        generator = f"blender-5.2.5:recipe:{spec.get('kind', 'custom')}"
        parts, grip_hint = build_from_recipe(spec, dims)
    else:
        archetype, builder_fn = infer_archetype(spec)
        generator = f'blender-5.2.5:archetype:{archetype}'
        parts, grip_hint = builder_fn(spec, dims)

    parts = [o for o in parts if o is not None and isinstance(o.data, bpy.types.Mesh) and len(o.data.polygons) > 0]
    if not parts:
        raise RuntimeError('Generator produced zero valid mesh objects')

    # Decimate FIRST, then normalize to exact dimsM and recenter base at (0, 0, 0) AFTER decimation!
    triangles = decimate_to_budget(parts, max_triangles)
    mn, mx, grip_m = normalize_and_ground(parts, dims, grip_hint)
    triangles = count_triangles(parts)

    os.makedirs(os.path.dirname(os.path.abspath(out_glb)), exist_ok=True)
    export_static_glb(parts, out_glb)

    engine, device_str = render_studio_preview(parts, mn, mx, out_preview)

    elapsed_ms = int((time.time() - t0) * 1000)
    # glTF Y-up bounds from Blender Z-up (x, y, z) -> (x, z, -y)
    size_b = mx - mn
    meta = {
        'generator': generator,
        'archetype': archetype,
        'blenderVersion': '.'.join(str(x) for x in bpy.app.version),
        'triangles': triangles,
        'gripM': grip_m,
        'boundsM': {
            'min': [round(mn.x, 5), round(mn.z, 5), round(-mx.y, 5)],
            'max': [round(mx.x, 5), round(mx.z, 5), round(-mn.y, 5)],
            'size': [round(size_b.x, 5), round(size_b.z, 5), round(size_b.y, 5)],
        },
        'renderEngine': engine,
        'renderDevice': device_str,
        'blenderMs': elapsed_ms,
    }
    with open(out_meta, 'w', encoding='utf-8') as f:
        json.dump(meta, f, indent=2)
    print(f'[world-forge] forged {archetype} ({triangles} tris) in {elapsed_ms}ms -> {out_glb}', flush=True)


if __name__ == '__main__':
    main()
