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
import sys
import time

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

# ---------------------------------------------------------------------------
# Material Palette & Procedural Vertex Color Styling
# ---------------------------------------------------------------------------

MATERIAL_PRESETS = {
    'wood':     {'rgb': (0.48, 0.30, 0.16), 'rgb2': (0.31, 0.18, 0.09), 'rough': 0.72, 'metal': 0.00, 'pattern': 'wood'},
    'hardwood': {'rgb': (0.40, 0.23, 0.12), 'rgb2': (0.24, 0.13, 0.06), 'rough': 0.66, 'metal': 0.00, 'pattern': 'wood'},
    'endgrain': {'rgb': (0.68, 0.51, 0.32), 'rgb2': (0.50, 0.35, 0.19), 'rough': 0.78, 'metal': 0.00, 'pattern': 'rings'},
    'bark':     {'rgb': (0.27, 0.19, 0.12), 'rgb2': (0.16, 0.11, 0.07), 'rough': 0.88, 'metal': 0.00, 'pattern': 'bark'},
    'reed':     {'rgb': (0.71, 0.57, 0.31), 'rgb2': (0.53, 0.40, 0.19), 'rough': 0.68, 'metal': 0.00, 'pattern': 'fiber'},
    'grass':    {'rgb': (0.68, 0.56, 0.32), 'rgb2': (0.49, 0.39, 0.20), 'rough': 0.84, 'metal': 0.00, 'pattern': 'fiber'},
    'cord':     {'rgb': (0.64, 0.51, 0.30), 'rgb2': (0.43, 0.33, 0.17), 'rough': 0.86, 'metal': 0.00, 'pattern': 'fiber'},
    'sinew':    {'rgb': (0.58, 0.44, 0.28), 'rgb2': (0.39, 0.27, 0.15), 'rough': 0.74, 'metal': 0.00, 'pattern': 'fiber'},
    'clay':     {'rgb': (0.67, 0.32, 0.19), 'rgb2': (0.47, 0.20, 0.11), 'rough': 0.68, 'metal': 0.00, 'pattern': 'clay'},
    'stone':    {'rgb': (0.44, 0.44, 0.43), 'rgb2': (0.28, 0.28, 0.27), 'rough': 0.82, 'metal': 0.00, 'pattern': 'stone'},
    'flint':    {'rgb': (0.27, 0.30, 0.34), 'rgb2': (0.16, 0.18, 0.22), 'rough': 0.46, 'metal': 0.04, 'pattern': 'stone'},
    'iron':     {'rgb': (0.26, 0.28, 0.30), 'rgb2': (0.16, 0.17, 0.19), 'rough': 0.38, 'metal': 0.86, 'pattern': 'metal'},
    'bronze':   {'rgb': (0.58, 0.42, 0.20), 'rgb2': (0.38, 0.26, 0.11), 'rough': 0.34, 'metal': 0.84, 'pattern': 'metal'},
    'leather':  {'rgb': (0.38, 0.21, 0.11), 'rgb2': (0.23, 0.12, 0.06), 'rough': 0.64, 'metal': 0.00, 'pattern': 'leather'},
    'cloth':    {'rgb': (0.36, 0.40, 0.33), 'rgb2': (0.24, 0.27, 0.22), 'rough': 0.90, 'metal': 0.00, 'pattern': 'cloth'},
    'linen':    {'rgb': (0.68, 0.62, 0.52), 'rgb2': (0.52, 0.46, 0.37), 'rough': 0.88, 'metal': 0.00, 'pattern': 'cloth'},
    'feather':  {'rgb': (0.78, 0.73, 0.63), 'rgb2': (0.52, 0.47, 0.38), 'rough': 0.76, 'metal': 0.00, 'pattern': 'fiber'},
    'resin':    {'rgb': (0.16, 0.12, 0.09), 'rgb2': (0.08, 0.06, 0.05), 'rough': 0.42, 'metal': 0.00, 'pattern': 'stone'},
}


def resolve_material_preset(name_hint: str) -> str:
    s = (name_hint or '').lower()
    if any(k in s for k in ('flint', 'obsidian', 'chert')):
        return 'flint'
    if any(k in s for k in ('iron', 'steel', 'metal', 'forged')):
        return 'iron'
    if any(k in s for k in ('bronze', 'copper', 'brass', 'gold')):
        return 'bronze'
    if any(k in s for k in ('clay', 'terracotta', 'ceramic', 'pottery', 'earthenware')):
        return 'clay'
    if any(k in s for k in ('stone', 'granite', 'basalt', 'slate', 'rock', 'pebble')):
        return 'stone'
    if any(k in s for k in ('leather', 'hide', 'rawhide', 'suede')):
        return 'leather'
    if any(k in s for k in ('linen', 'canvas', 'cotton')):
        return 'linen'
    if any(k in s for k in ('cloth', 'wool', 'fabric', 'woven', 'felt', 'cloak', 'tunic')):
        return 'cloth'
    if any(k in s for k in ('bark',)):
        return 'bark'
    if any(k in s for k in ('reed', 'bamboo', 'cane', 'wicker', 'willow')):
        return 'reed'
    if any(k in s for k in ('grass', 'straw', 'hay')):
        return 'grass'
    if any(k in s for k in ('sinew', 'tendon', 'gut')):
        return 'sinew'
    if any(k in s for k in ('rope', 'cord', 'twine', 'hemp', 'fiber', 'string', 'jute', 'lashing')):
        return 'cord'
    if any(k in s for k in ('feather', 'leaf', 'quill')):
        return 'feather'
    if any(k in s for k in ('resin', 'pitch', 'tar', 'charcoal')):
        return 'resin'
    if any(k in s for k in ('oak', 'ash', 'hickory', 'walnut', 'hardwood', 'yew')):
        return 'hardwood'
    if any(k in s for k in ('endgrain',)):
        return 'endgrain'
    return 'wood'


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
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    if bevel > 0.0:
        bmesh.ops.bevel(
            bm,
            geom=list(bm.edges),
            offset=min(bevel, min(size) * 0.42),
            segments=segments,
            affect='EDGES',
            clamp_overlap=True,
        )
    obj = make_mesh_from_bm(name, bm)
    obj.location = Vector(loc)
    obj.rotation_euler = Euler(rot, 'XYZ')
    return obj


def create_cylinder(name, r_bot, r_top, height, segs=24, loc=(0, 0, 0), rot=(0, 0, 0), cap=True, bevel=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=cap,
        cap_tris=False,
        segments=segs,
        radius1=max(1e-5, r_bot),
        radius2=max(1e-5, r_top),
        depth=max(1e-5, height),
    )
    if bevel > 0.0 and cap:
        rim_edges = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-5]
        if rim_edges:
            bmesh.ops.bevel(bm, geom=rim_edges, offset=bevel, segments=2, affect='EDGES', clamp_overlap=True)
    obj = make_mesh_from_bm(name, bm)
    obj.location = Vector(loc)
    obj.rotation_euler = Euler(rot, 'XYZ')
    return obj


def create_sphere(name, radius, segs=24, rings=14, loc=(0, 0, 0), scale=(1, 1, 1)):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=radius)
    bmesh.ops.scale(bm, vec=Vector(scale), verts=bm.verts)
    obj = make_mesh_from_bm(name, bm)
    obj.location = Vector(loc)
    return obj


def create_torus(name, major_r, minor_r, maj_segs=32, min_segs=14, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1)):
    bm = bmesh.new()
    rings = []
    for i in range(maj_segs):
        theta = 2.0 * math.pi * i / maj_segs
        ct, st = math.cos(theta), math.sin(theta)
        ring = []
        for j in range(min_segs):
            phi = 2.0 * math.pi * j / min_segs
            cp, sp = math.cos(phi), math.sin(phi)
            r = major_r + minor_r * cp
            x = r * ct
            y = r * st
            z = minor_r * sp
            ring.append(bm.verts.new((x * scale[0], y * scale[1], z * scale[2])))
        rings.append(ring)
    for i in range(maj_segs):
        r0 = rings[i]
        r1 = rings[(i + 1) % maj_segs]
        for j in range(min_segs):
            jn = (j + 1) % min_segs
            bm.faces.new((r0[j], r1[j], r1[jn], r0[jn]))
    obj = make_mesh_from_bm(name, bm)
    obj.location = Vector(loc)
    obj.rotation_euler = Euler(rot, 'XYZ')
    return obj


def create_lathe_z(name, profile_rz, segs=32, closed_loop=False):
    """Revolve a list of (r, z) points around Blender Z axis."""
    bm = bmesh.new()
    rings = []
    for r, z in profile_rz:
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
                bm.faces.new((p, b[j], b[jn]))
        elif len(b) == 1:
            p = b[0]
            for j in range(segs):
                jn = (j + 1) % segs
                bm.faces.new((a[j], p, a[jn]))
        else:
            for j in range(segs):
                jn = (j + 1) % segs
                bm.faces.new((a[j], b[j], b[jn], a[jn]))

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    return make_mesh_from_bm(name, bm)


def create_tube(name, points, radii, sides=10, cyclic=False, cap_ends=True, oval_ratio=1.0):
    """Sweep a circular or elliptical cross-section along 3D polyline points with parallel transport frames."""
    pts = [Vector(p) for p in points]
    n = len(pts)
    if n < 2:
        raise ValueError('create_tube requires >= 2 points')
    if isinstance(radii, (int, float)):
        rad_list = [float(radii)] * n
    else:
        rad_list = [float(r) for r in radii]

    tangents = []
    for i in range(n):
        if cyclic:
            t = pts[(i + 1) % n] - pts[(i - 1) % n]
        elif i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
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
            u = (rot_q @ u).normalized()
            v = tangents[i].cross(u).normalized()
        r = max(1e-5, rad_list[i])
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
            bm.faces.new((r0[s], r1[s], r1[sn], r0[sn]))

    if cap_ends and not cyclic:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])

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


def apply_boolean_diff(target_obj: bpy.types.Object, cutter_objs: list):
    bpy.context.view_layer.update()
    for idx, cutter in enumerate(cutter_objs):
        mod = target_obj.modifiers.new(name=f'BoolDiff_{idx}', type='BOOLEAN')
        mod.operation = 'DIFFERENCE'
        mod.object = cutter
        try:
            mod.solver = 'EXACT'
        except Exception:
            try:
                mod.solver = 'FAST'
            except Exception:
                pass
        bpy.ops.object.select_all(action='DESELECT')
        target_obj.select_set(True)
        bpy.context.view_layer.objects.active = target_obj
        bpy.ops.object.modifier_apply(modifier=mod.name)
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
    turns = 4
    strand_r = max(0.004, min(W, D) * 0.026)
    twist_r = strand_r * 0.82
    layer_pitch = strand_r * 2.8

    # 3 interwoven helical strands looping around a stacked oval coil
    steps = turns * 44
    for s_idx in range(3):
        phase0 = s_idx * (2.0 * math.pi / 3.0)
        pts = []
        for i in range(steps + 1):
            u = i / steps
            theta = u * turns * 2.0 * math.pi
            # Radial slight spiral + vertical stack
            layer = u * (turns - 1)
            rad_mod = 1.0 + 0.09 * math.sin(layer * math.pi)
            cx = major_rx * rad_mod * math.cos(theta)
            cy = major_ry * rad_mod * math.sin(theta)
            cz = layer * layer_pitch

            # Frenet-ish tangent & normal along ellipse
            tx = -major_rx * math.sin(theta)
            ty = major_ry * math.cos(theta)
            tlen = max(1e-6, math.hypot(tx, ty))
            nx, ny = ty / tlen, -tx / tlen  # outward radial normal

            twist_ang = u * turns * 18.0 * 2.0 * math.pi + phase0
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


def build_bow(spec, dims):
    """Tapered curved wooden recurve stave with carved nocks, leather grip wrap, and taut bowstring."""
    W, H, D = dims
    parts = []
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
        # Classic recurve curve: forward belly at center (+brace), sweeping back, curling forward at siyah tips
        arch = math.cos(t * math.pi * 0.5)
        recurve = 0.22 * math.sin(abs(t) ** 3 * math.pi) if abs(t) > 0.62 else 0.0
        x = brace_x * (arch ** 1.15) - brace_x * 0.12 * (abs(t) ** 2.4) + brace_x * recurve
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
    """Thick-walled hollow revolved terracotta amphora/pot/bowl with rolled lip and loop handles."""
    W, H, D = dims
    parts = []
    mat_body = pick_spec_material(spec, ('body', 'vessel', 'clay', 'ceramic'), 'clay')
    mat_handle = pick_spec_material(spec, ('handle', 'trim', 'rim'), mat_body)

    label = (spec.get('label') or '').lower()
    kind = (spec.get('kind') or '').lower()
    is_bowl = any(k in label or k in kind for k in ('bowl', 'cup', 'dish'))
    has_handles = not is_bowl or ('cup' in label or 'mug' in label or 'jug' in label or 'amphora' in label or 'pot' in label)
    single_handle = ('cup' in label or 'mug' in label or 'jug' in label) and 'amphora' not in label

    max_r = min(W, D) * (0.42 if (has_handles and not single_handle) else 0.48)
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

    # Decorative turned shoulder bead ring on amphora/jars
    if not is_bowl:
        bead = create_torus('ShoulderBead', max_r * 0.72, wall * 0.35, maj_segs=32, min_segs=8, loc=(0, 0, H * 0.76))
        register_part(bead, mat_body, parts, smooth=True)

    # Sculpted curved loop handles
    if has_handles:
        sides_to_add = [1] if single_handle else [-1, 1]
        h_rad = max(0.007, max_r * 0.105)
        for sgn in sides_to_add:
            pts = [
                (sgn * max_r * 0.46, 0.0, H * 0.89),
                (sgn * max_r * 0.74, 0.0, H * 0.92),
                (sgn * max_r * 1.04, 0.0, H * 0.86),
                (sgn * max_r * 1.12, 0.0, H * 0.73),
                (sgn * max_r * 1.04, 0.0, H * 0.62),
                (sgn * max_r * 0.90, 0.0, H * 0.56),
            ]
            handle = create_tube(f'PotHandle_{sgn}', pts, h_rad, sides=10, cyclic=False, cap_ends=True, oval_ratio=0.68)
            register_part(handle, mat_handle, parts, smooth=True)

    grip = [round(max_r * 1.06, 4) if has_handles else 0.0, round(H * 0.74, 4), 0.0]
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

    # Place slab so its lower-left bottom corner rests at (-W*0.36, 0, 0)
    # In local slab coords, corner (-L/2, 0, -T/2) rotates by -tilt around Y to contact Z=0
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector((slab_len, slab_d, slab_t)), verts=bm.verts)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=slab_t * 0.22, segments=2, affect='EDGES', clamp_overlap=True)
    # Slight organic chiseled taper on stone slab corners
    for v in bm.verts:
        jitter = (_value_noise(v.co.x * 12, v.co.y * 12, v.co.z * 12) - 0.5) * slab_t * 0.18
        v.co.x += jitter
        v.co.y += jitter * 0.8
    slab = make_mesh_from_bm('DeadfallSlab', bm)
    slab.rotation_euler = Euler((0, -tilt, 0), 'XYZ')
    # Compute exact Z lift so lowest rotated corner touches Z=0
    c_half = Vector((-slab_len * 0.5, 0.0, -slab_t * 0.5))
    c_rot = slab.rotation_euler.to_matrix() @ c_half
    slab_cx = -W * 0.06
    slab_cz = -c_rot.z
    slab.location = Vector((slab_cx, 0.0, slab_cz))
    register_part(slab, mat_stone, parts, smooth=False)

    # Calculate underside point on stone slab at x = +slab_len * 0.22 (right side propped up)
    # Local underside point: (lx, 0, -slab_t * 0.5)
    rot_m = slab.rotation_euler.to_matrix()
    prop_world = Vector((slab_cx, 0.0, slab_cz)) + (rot_m @ Vector((slab_len * 0.28, 0.0, -slab_t * 0.5)))

    stick_r = max(0.008, min(W, H) * 0.024)
    # 1. Vertical upright stick standing cleanly at x = prop_world.x - W*0.04, z = 0 .. upright_h
    ux = prop_world.x - W * 0.055
    upright_h = prop_world.z * 0.78
    p_up_bot = Vector((ux, 0.0, 0.0))
    p_up_top = Vector((ux, 0.0, upright_h))
    upright = create_stick_between('TriggerUpright', p_up_bot, p_up_top, stick_r * 1.1, stick_r * 0.85, segs=10)
    register_part(upright, mat_wood, parts, smooth=True)

    # 2. Diagonal release lever resting on upright tip (p_up_top), propping stone underside (prop_world),
    #    extending down to the right (+X) to catch the horizontal bait stick!
    p_diag_top = prop_world + Vector((0.0, 0.0, stick_r * 0.4))
    dir_diag = (p_up_top - p_diag_top).normalized()
    # Wait: the diagonal stick goes from stone underside (upper-left or upper-right) across upright top to bait stick!
    # Classic Figure-4: stone rests on TOP of diagonal stick (slightly right of upright), diagonal slopes down-left to bait stick!
    p_bait_catch = Vector((ux - W * 0.22, 0.0, upright_h * 0.42))
    # Pass right through p_up_top and extend up-right to meet slab underside
    t_slab = (prop_world.z - p_bait_catch.z) / max(1e-4, (p_up_top.z - p_bait_catch.z))
    p_diag_end = p_bait_catch + (p_up_top - p_bait_catch) * min(1.38, max(1.18, t_slab))
    diag = create_stick_between('TriggerDiagonal', p_bait_catch, p_diag_end, stick_r * 0.92, stick_r * 0.88, segs=10)
    register_part(diag, mat_wood, parts, smooth=True)

    # 3. Horizontal bait stick notched across upright at z = p_bait_catch.z, extending under slab!
    p_bait_l = Vector((p_bait_catch.x - stick_r * 2.5, stick_r * 0.9, p_bait_catch.z))
    p_bait_r = Vector((ux + W * 0.16, stick_r * 0.9, p_bait_catch.z))
    bait = create_stick_between('TriggerBaitStick', p_bait_l, p_bait_r, stick_r * 0.85, stick_r * 0.72, segs=10)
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
    """6 parallel bark-and-timber logs with chamfered prow ends, 2 cross-beams, 12 rope lashings, and paddle."""
    W, H, D = dims
    parts = []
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
    """Draped standing hooded cloak with organic cloth pleats, hood cowl, leather yoke trim, and tie-cord."""
    W, H, D = dims
    parts = []
    label = (spec.get('label') or '').lower()
    mat_cloth = pick_spec_material(spec, ('body', 'fabric', 'cloth', 'cloak'), 'cloth')
    mat_trim = pick_spec_material(spec, ('trim', 'yoke', 'lining', 'leather'), 'leather')
    mat_cord = pick_spec_material(spec, ('cord', 'binding', 'tie', 'clasp'), 'cord')

    if any(k in label for k in ('pouch', 'satchel', 'bag')):
        # Stitched hide pouch with gathered drawstring neck
        rx, ry = W * 0.44, D * 0.38
        bm = bmesh.new()
        segs, rings = 28, 16
        ring_verts = []
        for r_i in range(rings):
            u = r_i / (rings - 1)
            z = u * H
            # Rounded belly pinching to gathered neck at u=0.78, flaring slightly at ruffle top
            if u < 0.78:
                rad = math.sin((u / 0.78) * math.pi * 0.78 + 0.18) * 1.0
                rad = max(0.35, rad)
            else:
                rad = 0.48 + (u - 0.78) * 0.75
            pleat_amp = 0.08 * max(0.0, (u - 0.45) / 0.55)
            ring = []
            for s in range(segs):
                a = 2.0 * math.pi * s / segs
                p = 1.0 + pleat_amp * math.sin(a * 7.0)
                ring.append(bm.verts.new((rx * rad * p * math.cos(a), ry * rad * p * math.sin(a), z)))
            ring_verts.append(ring)
        for r_i in range(rings - 1):
            for s in range(segs):
                sn = (s + 1) % segs
                bm.faces.new((ring_verts[r_i][s], ring_verts[r_i + 1][s], ring_verts[r_i + 1][sn], ring_verts[r_i][sn]))
        # Cap bottom
        c_bot = bm.verts.new((0, 0, 0))
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new((c_bot, ring_verts[0][sn], ring_verts[0][s]))
        pouch = make_mesh_from_bm('PouchBody', bm)
        register_part(pouch, mat_trim, parts, smooth=True)
        tie = create_torus('PouchDrawstring', rx * 0.52, min(W, D) * 0.03, maj_segs=24, min_segs=8, loc=(0, 0, H * 0.78))
        register_part(tie, mat_cord, parts, smooth=True)
        return parts, [0.0, round(H * 0.78, 4), 0.0]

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

    # Sculpted domed cowl hood rising from collar (opening faces front -Y)
    hood_h = H - cloak_h
    hood_r = neck_r * 1.28
    bm_h = bmesh.new()
    hu_n, hv_n = 12, 20
    ho_grid, hi_grid = [], []
    for ui in range(hu_n):
        u = ui / (hu_n - 1)  # 0=front rim arch, 1=back crown point
        # Arch angle from bottom-left over top to bottom-right
        o_r, i_r = [], []
        for vi in range(hv_n):
            vf = vi / (hv_n - 1)
            arch_a = -0.15 * math.pi + vf * 1.30 * math.pi
            # Cross section narrows toward rear point
            scale_u = math.sin((1.0 - u * 0.86) * math.pi * 0.5)
            rx_h = hood_r * (0.95 * scale_u + 0.08)
            rz_h = hood_h * (0.92 * scale_u + 0.08)
            x = rx_h * math.cos(arch_a)
            z = cloak_h + rz_h * max(0.0, math.sin(arch_a)) + u * hood_h * 0.12
            y = -hood_r * 0.65 + u * (hood_r * 1.95) - (1.0 - math.sin(max(0.0, min(math.pi, arch_a)))) * hood_r * 0.12
            o_r.append(bm_h.verts.new((x, y, z)))
            i_r.append(bm_h.verts.new((x * 0.88, y + cloth_t * 0.6, max(cloak_h, z - cloth_t * 0.9))))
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
    """8-spoke wooden cart wheel standing upright with felloe rim, iron tire band + rivets, and bored hub."""
    W, H, D = dims
    parts = []
    mat_wood = pick_spec_material(spec, ('body', 'spokes', 'felloe', 'hub', 'wood'), 'hardwood')
    mat_iron = pick_spec_material(spec, ('rim', 'tire', 'band', 'metal', 'iron'), 'iron')

    # Wheel stands upright in X-Z plane, axle along Y, bottom tangent at Z=0
    outer_r = min(W, H) * 0.5
    tire_t = max(0.008, outer_r * 0.042)
    felloe_w = max(0.025, outer_r * 0.125)
    rim_depth = min(D * 0.58, max(0.035, outer_r * 0.15))
    hub_len = min(D, max(rim_depth * 1.65, outer_r * 0.34))
    hub_r = outer_r * 0.21
    bore_r = hub_r * 0.42
    cz = outer_r

    # 1. Forged iron outer tire band (revolved around Z then rotated 90 deg around X -> axle along Y)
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

    # 2. Wooden felloe rim inside iron tire
    r_in = outer_r - tire_t - felloe_w
    r_out = outer_r - tire_t + 0.002
    felloe_prof = [
        (r_in, -rim_depth * 0.46),
        (r_out, -rim_depth * 0.48),
        (r_out, rim_depth * 0.48),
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

    # Twin iron reinforcing bands on the hub ends
    for sgn in (-1, 1):
        band = create_torus(f'HubBand_{sgn}', hub_r * 0.82, tire_t * 0.85, maj_segs=24, min_segs=8,
                            loc=(0, sgn * hub_len * 0.37, cz), rot=(math.pi * 0.5, 0, 0))
        register_part(band, mat_iron, parts, smooth=True)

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

    # 5. 16 iron rivet heads around outer tire perimeter
    rivet_r = tire_t * 0.65
    for i in range(16):
        ang = 2.0 * math.pi * i / 16
        rx = math.cos(ang) * (outer_r + rivet_r * 0.18)
        rz = cz + math.sin(ang) * (outer_r + rivet_r * 0.18)
        riv = create_sphere(f'TireRivet_{i}', rivet_r, segs=8, rings=6, loc=(rx, 0.0, rz))
        register_part(riv, mat_iron, parts, smooth=True)

    grip = [0.0, round(cz, 4), 0.0]
    return parts, grip


def build_tool(spec, dims):
    """Handcrafted flint/stone/metal hafted axe (or knife/hammer) with curved wood haft and X-lashing."""
    W, H, D = dims
    parts = []
    label = (spec.get('label') or '').lower()
    mat_haft = pick_spec_material(spec, ('handle', 'haft', 'shaft', 'wood'), 'hardwood')
    mat_head = pick_spec_material(spec, ('head', 'blade', 'edge', 'flint', 'stone'), 'flint')
    mat_lash = pick_spec_material(spec, ('binding', 'lashing', 'wrap', 'cord', 'leather'), 'leather')

    is_knife = any(k in label for k in ('knife', 'dagger', 'chisel', 'awl', 'blade'))

    if is_knife:
        total_h = max(H, W)
        h_r = max(0.010, total_h * 0.048)
        handle = create_cylinder('KnifeHandle', h_r * 0.92, h_r * 1.04, total_h * 0.44, segs=14,
                                 loc=(0, 0, total_h * 0.22), bevel=h_r * 0.25)
        handle.scale = Vector((1.18, 0.72, 1.0))
        register_part(handle, mat_haft, parts, smooth=True)
        bolster = create_cylinder('Bolster', h_r * 1.12, h_r * 1.05, total_h * 0.045, segs=14,
                                  loc=(0, 0, total_h * 0.45))
        bolster.scale = Vector((1.18, 0.74, 1.0))
        register_part(bolster, mat_lash, parts, smooth=True)
        # Tapered double-bevel blade
        b_len = total_h * 0.52
        b_w = h_r * 1.55
        b_t = h_r * 0.26
        z0 = total_h * 0.47
        bm = bmesh.new()
        v_tip = bm.verts.new((b_w * 0.2, 0, z0 + b_len))
        v_s1 = bm.verts.new((-b_w * 0.45, b_t, z0))
        v_s2 = bm.verts.new((-b_w * 0.45, -b_t, z0))
        v_e1 = bm.verts.new((b_w * 0.72, 0, z0 + b_len * 0.08))
        v_m1 = bm.verts.new((-b_w * 0.35, b_t * 0.7, z0 + b_len * 0.65))
        v_m2 = bm.verts.new((-b_w * 0.35, -b_t * 0.7, z0 + b_len * 0.65))
        v_e2 = bm.verts.new((b_w * 0.62, 0, z0 + b_len * 0.62))
        bm.faces.new((v_s1, v_e1, v_e2, v_m1))
        bm.faces.new((v_s2, v_m2, v_e2, v_e1))
        bm.faces.new((v_s1, v_m1, v_m2, v_s2))
        bm.faces.new((v_m1, v_e2, v_tip))
        bm.faces.new((v_m2, v_tip, v_e2))
        bm.faces.new((v_m1, v_tip, v_m2))
        bm.faces.new((v_s1, v_s2, v_e1))
        blade = make_mesh_from_bm('KnifeBlade', bm)
        register_part(blade, mat_head, parts, smooth=False)
        return parts, [0.0, round(total_h * 0.22, 4), 0.0]

    # Hafted Chopping Axe standing upright along Z (butt at Z=0, head near top Z=0.84*H)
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
    """Mortise-and-tenon wooden bench/stool/table or resin-wrapped pitch torch."""
    W, H, D = dims
    parts = []
    label = (spec.get('label') or '').lower()
    mat_wood = pick_spec_material(spec, ('body', 'frame', 'wood', 'plank'), 'wood')
    mat_accent = pick_spec_material(spec, ('binding', 'trim', 'resin', 'metal'), 'resin')

    if any(k in label for k in ('torch', 'lamp', 'lantern')):
        r_shaft = min(W, D) * 0.18
        shaft = create_cylinder('TorchShaft', r_shaft * 0.72, r_shaft * 1.05, H * 0.76, segs=14,
                                loc=(0, 0, H * 0.38), bevel=0.002)
        register_part(shaft, mat_wood, parts, smooth=True)
        head = create_cylinder('TorchHead', r_shaft * 1.15, r_shaft * 1.95, H * 0.24, segs=16,
                               loc=(0, 0, H * 0.86), bevel=r_shaft * 0.3)
        register_part(head, mat_accent, parts, smooth=True)
        for k in range(3):
            band = create_torus(f'TorchBand_{k}', r_shaft * (1.2 + k * 0.22), r_shaft * 0.18,
                                maj_segs=18, min_segs=7, loc=(0, 0, H * (0.76 + k * 0.06)))
            register_part(band, 'iron', parts, smooth=True)
        return parts, [0.0, round(H * 0.40, 4), 0.0]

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
    """Carved thick-walled stone mortar bowl with resting angled stone pestle."""
    W, H, D = dims
    parts = []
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
    'pot': build_pot, 'bowl': build_pot, 'jar': build_pot, 'jug': build_pot, 'vessel': build_pot, 'amphora': build_pot, 'cup': build_pot, 'crock': build_pot,
    'basket': build_basket, 'creel': build_basket, 'hamper': build_basket, 'cradle': build_basket,
    'trap': build_trap, 'snare': build_trap, 'deadfall': build_trap, 'weir': build_trap,
    'raft': build_raft, 'boat': build_raft, 'canoe': build_raft, 'sled': build_raft, 'travois': build_raft,
    'clothing': build_clothing, 'cloak': build_clothing, 'tunic': build_clothing, 'moccasin': build_clothing, 'hat': build_clothing, 'pouch': build_clothing, 'satchel': build_clothing,
    'wheel': build_wheel, 'cart': build_wheel, 'pulley': build_wheel, 'loom': build_wheel,
    'spindle': build_spindle, 'drop_spindle': build_spindle, 'whorl': build_spindle,
    'mat': build_mat, 'braided_mat': build_mat, 'woven_mat': build_mat, 'rug': build_mat, 'pad': build_mat, 'carpet': build_mat, 'blanket': build_mat,
    'tool': build_tool, 'axe': build_tool, 'adze': build_tool, 'knife': build_tool, 'chisel': build_tool, 'hammer': build_tool, 'hoe': build_tool, 'needle': build_tool, 'hook': build_tool, 'awl': build_tool, 'saw': build_tool,
    'furniture': build_furniture, 'bench': build_furniture, 'table': build_furniture, 'rack': build_furniture, 'ladder': build_furniture, 'torch': build_furniture, 'lamp': build_furniture, 'chair': build_furniture, 'stool': build_furniture,
    'mortar': build_mortar, 'kiln': build_mortar, 'bellows': build_mortar, 'fermenter': build_mortar, 'quern': build_mortar, 'press': build_mortar, 'crucible': build_mortar, 'filter': build_mortar,
}


def infer_archetype(spec: dict) -> tuple:
    kind = (spec.get('kind') or '').lower()
    if kind in ARCHETYPE_ALIASES:
        return kind, ARCHETYPE_ALIASES[kind]

    text = f"{kind} {spec.get('label', '')} {spec.get('shapeNotes', '')}".lower()
    for key, fn in ARCHETYPE_ALIASES.items():
        if key in text:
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


def build_recipe_part(part: dict, default_mat: str, idx_prefix: str) -> list:
    ptype = (part.get('type') or '').lower()
    mat_key = resolve_material_preset(part.get('material') or default_mat)
    smooth = part.get('smooth', True)

    if ptype == 'radial_array':
        count = max(1, min(64, int(part.get('count', 6))))
        axis = (part.get('axis') or 'y').lower()
        rad_off = float(part.get('radiusOffset') or 0.0)
        child_spec = part.get('part') or {}
        out = []
        for i in range(count):
            ang = 2.0 * math.pi * i / count
            child_objs = build_recipe_part(child_spec, mat_key, f'{idx_prefix}_arr{i}')
            for co in child_objs:
                if rad_off != 0.0:
                    if axis == 'y':
                        co.matrix_world = Matrix.Translation((rad_off, 0, 0)) @ co.matrix_world
                    else:
                        co.matrix_world = Matrix.Translation((rad_off, 0, 0)) @ co.matrix_world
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
        if not target_objs:
            return []
        target = target_objs[0]
        cutters = []
        for ci, cspec in enumerate(part.get('cutters') or []):
            cutters.extend(build_recipe_part(cspec, mat_key, f'{idx_prefix}_cut{ci}'))
        apply_boolean_diff(target, cutters)
        apply_gltf_transform(target, part)
        target['forge_mat'] = mat_key
        return [target]

    # Primitive builders (created in Blender Z-up corresponding to glTF Y-up local frame)
    obj = None
    if ptype == 'box' or ptype == 'bevel_box':
        sz = part.get('size') or [
            float(part.get('width', 0.1)),
            float(part.get('height', 0.1)),
            float(part.get('depth', 0.1)),
        ]
        # Map glTF [w, h, d] -> Blender [w, d, h]
        b_size = (float(sz[0]), float(sz[2]), float(sz[1]))
        bev = float(part.get('bevel', min(b_size) * 0.08 if ptype == 'bevel_box' else 0.0))
        segs = int(part.get('segments', 3 if ptype == 'bevel_box' else 1))
        obj = create_box(f'{idx_prefix}_{ptype}', b_size, bevel=bev, segments=segs)
        smooth = ptype == 'bevel_box'

    elif ptype == 'cylinder':
        r = float(part.get('radius', 0.05))
        r_top = float(part.get('radiusTop', r))
        r_bot = float(part.get('radiusBottom', r))
        h = float(part.get('height', part.get('length', 0.2)))
        segs = int(part.get('segments', 28))
        cap = not bool(part.get('openEnded', False))
        obj = create_cylinder(f'{idx_prefix}_cyl', r_bot, r_top, h, segs=segs, cap=cap)

    elif ptype == 'cone':
        r_bot = float(part.get('radiusBottom', part.get('radius', 0.05)))
        r_top = float(part.get('radiusTop', 0.0))
        h = float(part.get('height', 0.2))
        segs = int(part.get('segments', 24))
        obj = create_cylinder(f'{idx_prefix}_cone', r_bot, r_top, h, segs=segs, cap=True)

    elif ptype == 'sphere':
        r = float(part.get('radius', 0.05))
        segs = int(part.get('segments', 24))
        rings = int(part.get('rings', 16))
        obj = create_sphere(f'{idx_prefix}_sph', r, segs=segs, rings=rings)

    elif ptype == 'torus':
        maj = float(part.get('majorRadius', 0.08))
        mn = float(part.get('minorRadius', 0.015))
        maj_s = int(part.get('majorSegments', 32))
        min_s = int(part.get('minorSegments', 14))
        obj = create_torus(f'{idx_prefix}_tor', maj, mn, maj_segs=maj_s, min_segs=min_s)

    elif ptype == 'lathe':
        prof = [(float(p[0]), float(p[1])) for p in (part.get('profile') or [])]
        segs = int(part.get('segments', 28))
        obj = create_lathe_z(f'{idx_prefix}_lathe', prof, segs=segs, closed_loop=False)

    elif ptype == 'tube_curve':
        pts_b = [gltf_vec_to_blender(p) for p in (part.get('points') or [])]
        r = part.get('radii') or float(part.get('radius', 0.01))
        sides = int(part.get('segments', 10))
        cyc = bool(part.get('cyclic', False))
        obj = create_tube(f'{idx_prefix}_tube', pts_b, r, sides=sides, cyclic=cyc)

    elif ptype == 'helix':
        r = float(part.get('radius', 0.06))
        h = float(part.get('height', 0.2))
        turns = float(part.get('turns', 3.0))
        tr = float(part.get('tubeRadius', 0.008))
        spt = int(part.get('stepsPerTurn', 20))
        total_steps = max(8, int(turns * spt))
        pts = []
        for i in range(total_steps + 1):
            u = i / total_steps
            ang = u * turns * 2.0 * math.pi
            pts.append((r * math.cos(ang), r * math.sin(ang), u * h))
        obj = create_tube(f'{idx_prefix}_helix', pts, tr, sides=8)

    if obj is None:
        return []

    apply_gltf_transform(obj, part)
    obj['forge_mat'] = mat_key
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


def normalize_and_ground(objs: list, dims_m: list, grip_hint: list):
    """Scale cleanly to dims_m (preserving true circular proportions), center X/Y at 0, ground min_Z at 0."""
    bpy.context.view_layer.update()
    mn, mx = compute_world_bounds(objs)
    size = mx - mn
    W, H, D = float(dims_m[0]), float(dims_m[1]), float(dims_m[2])
    # Target Blender extents: X=W, Y=D, Z=H
    sx = W / max(size.x, 1e-5)
    sy = D / max(size.y, 1e-5)
    sz = H / max(size.z, 1e-5)
    # Uniform scale to fit inside dimsM without warping circles/angles
    s_uni = min(sx, sy, sz)

    cx = (mn.x + mx.x) * 0.5
    cy = (mn.y + mx.y) * 0.5
    min_z = mn.z

    # Transform all objects around origin
    t_to_origin = Matrix.Translation((-cx, -cy, -min_z))
    s_mat = Matrix.Diagonal((s_uni, s_uni, s_uni, 1.0))
    xform = s_mat @ t_to_origin

    for obj in objs:
        obj.matrix_world = xform @ obj.matrix_world

    # Bake transforms directly into mesh geometry so glTF POSITION accessors have exact bounds
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # Re-check and snap micro-drift to exact 0
    mn2, mx2 = compute_world_bounds(objs)
    fix = Matrix.Translation((-(mn2.x + mx2.x) * 0.5, -(mn2.y + mx2.y) * 0.5, -mn2.z))
    for obj in objs:
        obj.matrix_world = fix @ obj.matrix_world
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    mn3, mx3 = compute_world_bounds(objs)
    final_h = mx3.z - mn3.z

    # Paint vertex colors in final normalized world coordinates
    for obj in objs:
        paint_vertex_colors(obj, obj.get('forge_mat', 'wood'), mn3.z, final_h)

    # Scale grip_hint cleanly into final glTF Y-up meters
    grip_out = [
        round(max(-0.5 * (mx3.x - mn3.x), min(0.5 * (mx3.x - mn3.x), float(grip_hint[0]) * s_uni)), 4),
        round(max(0.0, min(final_h, float(grip_hint[1]) * s_uni)), 4),
        round(max(-0.5 * (mx3.y - mn3.y), min(0.5 * (mx3.y - mn3.y), float(grip_hint[2]) * s_uni)), 4),
    ]
    return mn3, mx3, grip_out


def decimate_to_budget(objs: list, max_triangles: int):
    for attempt in range(4):
        tris = count_triangles(objs)
        if tris <= max_triangles:
            return tris
        ratio = max(0.08, min(0.95, (max_triangles * 0.90) / max(tris, 1)))
        for obj in objs:
            mesh = obj.data
            if len(mesh.polygons) < 24:
                continue
            mod = obj.modifiers.new(name=f'Decimate_{attempt}', type='DECIMATE')
            mod.decimate_type = 'COLLAPSE'
            mod.ratio = ratio
            bpy.ops.object.select_all(action='DESELECT')
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            bpy.ops.object.modifier_apply(modifier=mod.name)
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
    radius = max(0.04, size.length() * 0.5)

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

    if not parts:
        raise RuntimeError('Generator produced zero mesh objects')

    mn, mx, grip_m = normalize_and_ground(parts, dims, grip_hint)
    triangles = decimate_to_budget(parts, max_triangles)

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
