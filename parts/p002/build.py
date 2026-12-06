"""Procedural Blender generator for p002: The Crystal Palace Transept (1851).

Run headless in Blender 5.3+:
  blender --background --factory-startup --disable-autoexec --offline-mode --python-exit-code 1 \
    --python parts/p002/build.py -- --out parts/p002/part.gltf
"""
import base64
import json
import math
import struct
import sys
import tempfile
from pathlib import Path

import bpy
import bmesh
from mathutils import Matrix, Vector


def parse_out_path() -> Path:
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    for i, tok in enumerate(args):
        if tok == "--out" and i + 1 < len(args):
            return Path(args[i + 1])
    return Path(__file__).resolve().parent / "part.gltf"


def hash2(ix: int, iy: int, seed: int) -> float:
    n = (ix * 374761393 + iy * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 65535.0


def value_noise(u: float, v: float, period: int, seed: int) -> float:
    x = u * period
    y = v * period
    x0 = int(math.floor(x)) % period
    y0 = int(math.floor(y)) % period
    x1 = (x0 + 1) % period
    y1 = (y0 + 1) % period
    fx = x - math.floor(x)
    fy = y - math.floor(y)
    sx = fx * fx * (3.0 - 2.0 * fx)
    sy = fy * fy * (3.0 - 2.0 * fy)
    a = hash2(x0, y0, seed)
    b = hash2(x1, y0, seed)
    c = hash2(x0, y1, seed)
    d = hash2(x1, y1, seed)
    return (a * (1.0 - sx) + b * sx) * (1.0 - sy) + (c * (1.0 - sx) + d * sx) * sy


def fbm(u: float, v: float, base_p: int, seed: int, octaves: int = 3) -> float:
    tot = 0.0
    amp = 0.5
    norm = 0.0
    p = base_p
    for i in range(octaves):
        tot += amp * value_noise(u, v, p, seed + i * 31)
        norm += amp
        amp *= 0.5
        p *= 2
    return tot / norm


def make_image(name: str, w: int, h: int, rgba_flat: list[float], colorspace: str = "sRGB"):
    img = bpy.data.images.new(name=name, width=w, height=h, alpha=False)
    img.colorspace_settings.name = colorspace
    img.pixels.foreach_set(rgba_flat)
    img.pack()
    return img


def make_grid_maps(prefix: str, base_rgb, seam_rgb, rows: int, cols: int, metallic: float, rough_base: float, seed: int, size: int = 192):
    alb = [0.0] * (size * size * 4)
    mr = [0.0] * (size * size * 4)
    nrm = [0.0] * (size * size * 4)
    heights = [0.0] * (size * size)
    for y in range(size):
        v = y / size
        ri = int(v * rows)
        rf = (v * rows) - ri
        for x in range(size):
            u = x / size
            ci = int(u * cols)
            cf = (u * cols) - ci
            seam = 1.0 if (rf < 0.06 or rf > 0.94 or cf < 0.05 or cf > 0.95) else 0.0
            n1 = fbm(u, v, 8, seed + ri * 5 + ci * 11, 3)
            grain = (n1 - 0.5) * 0.10
            idx = (y * size + x) * 4
            if seam > 0.5:
                r, g, b = seam_rgb
                rg = min(0.95, rough_base + 0.15)
                ht = 0.25
            else:
                r = max(0.02, min(0.98, base_rgb[0] + grain))
                g = max(0.02, min(0.98, base_rgb[1] + grain))
                b = max(0.02, min(0.98, base_rgb[2] + grain))
                rg = max(0.06, min(0.92, rough_base + (n1 - 0.5) * 0.12))
                ht = 0.72 + (n1 - 0.5) * 0.20
            alb[idx] = r
            alb[idx + 1] = g
            alb[idx + 2] = b
            alb[idx + 3] = 1.0
            mr[idx] = 0.0
            mr[idx + 1] = rg
            mr[idx + 2] = metallic
            mr[idx + 3] = 1.0
            heights[y * size + x] = ht
    for y in range(size):
        ym = (y - 1) % size
        yp = (y + 1) % size
        for x in range(size):
            xm = (x - 1) % size
            xp = (x + 1) % size
            dx = (heights[y * size + xp] - heights[y * size + xm]) * 1.8
            dy = (heights[yp * size + x] - heights[ym * size + x]) * 1.8
            nx, ny, nz = -dx, -dy, 1.0
            inv = 1.0 / math.sqrt(nx * nx + ny * ny + nz * nz)
            idx = (y * size + x) * 4
            nrm[idx] = nx * inv * 0.5 + 0.5
            nrm[idx + 1] = ny * inv * 0.5 + 0.5
            nrm[idx + 2] = nz * inv * 0.5 + 0.5
            nrm[idx + 3] = 1.0
    return (
        make_image(f"{prefix}_alb", size, size, alb, "sRGB"),
        make_image(f"{prefix}_mr", size, size, mr, "Non-Color"),
        make_image(f"{prefix}_nrm", size, size, nrm, "Non-Color"),
    )


def make_metal_maps(prefix: str, base_rgb, tint_rgb, metallic: float, rough_base: float, seed: int, size: int = 160):
    alb = [0.0] * (size * size * 4)
    mr = [0.0] * (size * size * 4)
    nrm = [0.0] * (size * size * 4)
    heights = [0.0] * (size * size)
    for y in range(size):
        v = y / size
        for x in range(size):
            u = x / size
            n1 = fbm(u, v, 6, seed, 3)
            streak = value_noise((u * 4.0) % 1.0, (v * 0.5) % 1.0, 10, seed + 55)
            mix = max(0.0, min(1.0, (n1 - 0.5) * 2.0))
            idx = (y * size + x) * 4
            alb[idx] = base_rgb[0] * (1.0 - mix) + tint_rgb[0] * mix + (streak - 0.5) * 0.04
            alb[idx + 1] = base_rgb[1] * (1.0 - mix) + tint_rgb[1] * mix + (streak - 0.5) * 0.04
            alb[idx + 2] = base_rgb[2] * (1.0 - mix) + tint_rgb[2] * mix + (streak - 0.5) * 0.04
            alb[idx + 3] = 1.0
            mr[idx] = 0.0
            mr[idx + 1] = max(0.06, min(0.92, rough_base + mix * 0.16))
            mr[idx + 2] = metallic
            mr[idx + 3] = 1.0
            heights[y * size + x] = n1 * 0.65 + streak * 0.35
    for y in range(size):
        ym = (y - 1) % size
        yp = (y + 1) % size
        for x in range(size):
            xm = (x - 1) % size
            xp = (x + 1) % size
            dx = (heights[y * size + xp] - heights[y * size + xm]) * 1.4
            dy = (heights[yp * size + x] - heights[ym * size + x]) * 1.4
            nx, ny, nz = -dx, -dy, 1.0
            inv = 1.0 / math.sqrt(nx * nx + ny * ny + nz * nz)
            idx = (y * size + x) * 4
            nrm[idx] = nx * inv * 0.5 + 0.5
            nrm[idx + 1] = ny * inv * 0.5 + 0.5
            nrm[idx + 2] = nz * inv * 0.5 + 0.5
            nrm[idx + 3] = 1.0
    return (
        make_image(f"{prefix}_alb", size, size, alb, "sRGB"),
        make_image(f"{prefix}_mr", size, size, mr, "Non-Color"),
        make_image(f"{prefix}_nrm", size, size, nrm, "Non-Color"),
    )


def build_pbr_mat(name: str, imgs, clearcoat: float = 0.0, coat_rough: float = 0.06):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    nodes = nt.nodes
    links = nt.links
    bsdf = nodes.get("Principled BSDF")
    alb_img, mr_img, nrm_img = imgs

    tex_alb = nodes.new("ShaderNodeTexImage")
    tex_alb.image = alb_img
    links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    tex_mr = nodes.new("ShaderNodeTexImage")
    tex_mr.image = mr_img
    sep = nodes.new("ShaderNodeSeparateColor")
    links.new(tex_mr.outputs["Color"], sep.inputs["Color"])
    links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    tex_nrm = nodes.new("ShaderNodeTexImage")
    tex_nrm.image = nrm_img
    nmap = nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = 0.45
    links.new(tex_nrm.outputs["Color"], nmap.inputs["Color"])
    links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    if clearcoat > 0.0 and "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = clearcoat
        bsdf.inputs["Coat Roughness"].default_value = coat_rough
    return mat


def apply_box_uv(bm: bmesh.types.BMesh, scale: float = 0.25):
    uv_layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        n = face.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in face.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x * scale, co.y * scale
            elif ax >= ay:
                u, v = co.y * scale, co.z * scale
            else:
                u, v = co.x * scale, co.z * scale
            loop[uv_layer].uv = (u, v)


def finalize_bm(name: str, bm: bmesh.types.BMesh, mat, uv_scale: float = 0.25):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    apply_box_uv(bm, uv_scale)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def add_box(bm: bmesh.types.BMesh, cx: float, cy: float, cz: float, sx: float, sy: float, sz: float, rot_x: float = 0.0, rot_y: float = 0.0, rot_z: float = 0.0):
    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret["verts"]
    mat = Matrix.Translation((cx, cy, cz))
    if abs(rot_z) > 1e-6:
        mat = mat @ Matrix.Rotation(rot_z, 4, "Z")
    if abs(rot_y) > 1e-6:
        mat = mat @ Matrix.Rotation(rot_y, 4, "Y")
    if abs(rot_x) > 1e-6:
        mat = mat @ Matrix.Rotation(rot_x, 4, "X")
    mat = mat @ Matrix.Diagonal((sx, sy, sz, 1.0))
    bmesh.ops.transform(bm, matrix=mat, verts=verts)


def add_box_bounds(bm: bmesh.types.BMesh, x0: float, x1: float, y0: float, y1: float, z0: float, z1: float):
    add_box(bm, (x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5, x1 - x0, y1 - y0, z1 - z0)


def add_cyl(bm: bmesh.types.BMesh, cx: float, cy: float, z0: float, z1: float, r0: float, r1: float | None = None, segs: int = 10):
    if r1 is None:
        r1 = r0
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r0, radius2=r1, depth=z1 - z0)
    bmesh.ops.transform(bm, matrix=Matrix.Translation((cx, cy, (z0 + z1) * 0.5)), verts=ret["verts"])


def add_beam(bm: bmesh.types.BMesh, p0: tuple[float, float, float], p1: tuple[float, float, float], w: float, h: float):
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-5:
        return
    mid = (v0 + v1) * 0.5
    q = Vector((1.0, 0.0, 0.0)).rotation_difference(dv.normalized())
    ret = bmesh.ops.create_cube(bm, size=1.0)
    mat = Matrix.Translation(mid) @ q.to_matrix().to_4x4() @ Matrix.Diagonal((length + 0.04, w, h, 1.0))
    bmesh.ops.transform(bm, matrix=mat, verts=ret["verts"])


def add_arched_bay_row(bm_iron: bmesh.types.BMesh, bm_glass: bmesh.types.BMesh, axis: str, pos: float, start: float, end: float, count: int, z0: float, z1: float, skip_ends: bool = False):
    """Build a row of Paxton cast-iron arched bays with columns, arch spandrels, and plate glass."""
    step = (end - start) / count
    arch_r = step * 0.44
    z_spring = z1 - arch_r - 0.55
    thick = 0.24
    # Columns at each bay boundary (skip ends on side walls so corners are not duplicated)
    col_range = range(1, count) if skip_ends else range(count + 1)
    for i in col_range:
        c = start + i * step
        if axis == "Y":
            add_cyl(bm_iron, c, pos, z0 - 0.05, z1 + 0.05, 0.16, 0.14, segs=8)
            add_box(bm_iron, c, pos, z0 + 0.18, 0.38, 0.38, 0.42)
            add_box(bm_iron, c, pos, z1 - 0.14, 0.38, 0.38, 0.30)
        else:
            add_cyl(bm_iron, pos, c, z0 - 0.05, z1 + 0.05, 0.16, 0.14, segs=8)
            add_box(bm_iron, pos, c, z0 + 0.18, 0.38, 0.38, 0.42)
            add_box(bm_iron, pos, c, z1 - 0.14, 0.38, 0.38, 0.30)
    # Continuous glass backing & sill/header + arch ribs per bay
    if axis == "Y":
        add_box_bounds(bm_glass, start + 0.08, end - 0.08, pos - 0.06, pos + 0.06, z0 + 0.15, z1 - 0.15)
        add_box_bounds(bm_iron, start - 0.20, end + 0.20, pos - 0.20, pos + 0.20, z0 - 0.04, z0 + 0.28)
        add_box_bounds(bm_iron, start - 0.22, end + 0.22, pos - 0.22, pos + 0.22, z1 - 0.28, z1 + 0.06)
    else:
        add_box_bounds(bm_glass, pos - 0.06, pos + 0.06, start + 0.08, end - 0.08, z0 + 0.15, z1 - 0.15)
        add_box_bounds(bm_iron, pos - 0.20, pos + 0.20, start - 0.20, end + 0.20, z0 - 0.04, z0 + 0.28)
        add_box_bounds(bm_iron, pos - 0.22, pos + 0.22, start - 0.22, end + 0.22, z1 - 0.28, z1 + 0.06)

    segs = 5
    for i in range(count):
        mid = start + (i + 0.5) * step
        # Center vertical glazing mullion + transom
        if axis == "Y":
            add_box(bm_iron, mid, pos, (z0 + z_spring) * 0.5, 0.10, thick, z_spring - z0 + 0.10)
            add_box(bm_iron, mid, pos, z_spring, step * 0.92, thick, 0.14)
        else:
            add_box(bm_iron, pos, mid, (z0 + z_spring) * 0.5, thick, 0.10, z_spring - z0 + 0.10)
            add_box(bm_iron, pos, mid, z_spring, thick, step * 0.92, 0.14)
        # Semicircular iron arch rib
        for s in range(segs):
            a0 = math.pi * s / segs
            a1 = math.pi * (s + 1) / segs
            if axis == "Y":
                p0 = (mid - arch_r * math.cos(a0), pos, z_spring + arch_r * math.sin(a0))
                p1 = (mid - arch_r * math.cos(a1), pos, z_spring + arch_r * math.sin(a1))
            else:
                p0 = (pos, mid - arch_r * math.cos(a0), z_spring + arch_r * math.sin(a0))
                p1 = (pos, mid - arch_r * math.cos(a1), z_spring + arch_r * math.sin(a1))
            add_beam(bm_iron, p0, p1, 0.22, 0.14)


def add_lattice_band(bm_steel: bmesh.types.BMesh, axis: str, pos: float, start: float, end: float, count: int, z0: float, z1: float):
    step = (end - start) / count
    for i in range(count):
        a = start + i * step
        b = a + step
        if axis == "Y":
            add_beam(bm_steel, (a, pos, z0), (b, pos, z1), 0.10, 0.08)
            add_beam(bm_steel, (a, pos, z1), (b, pos, z0), 0.10, 0.08)
        else:
            add_beam(bm_steel, (pos, a, z0), (pos, b, z1), 0.10, 0.08)
            add_beam(bm_steel, (pos, a, z1), (pos, b, z0), 0.10, 0.08)


def add_finial(bm_bronze: bmesh.types.BMesh, cx: float, cy: float, z0: float, height: float = 1.90):
    add_box(bm_bronze, cx, cy, z0 + 0.14, 0.36, 0.36, 0.32)
    add_cyl(bm_bronze, cx, cy, z0 + 0.28, z0 + height * 0.42, 0.15, 0.10, segs=8)
    add_cyl(bm_bronze, cx, cy, z0 + height * 0.40, z0 + height, 0.13, 0.015, segs=8)


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    mat_granite = build_pbr_mat(
        "HydeParkGranite",
        make_grid_maps("granite", (0.50, 0.49, 0.46), (0.35, 0.34, 0.32), 8, 6, 0.04, 0.62, 111, 192),
    )
    mat_iron = build_pbr_mat(
        "PaxtonCastIron",
        make_metal_maps("iron", (0.24, 0.35, 0.41), (0.19, 0.28, 0.34), 0.68, 0.40, 222, 160),
    )
    mat_steel = build_pbr_mat(
        "VictorianWroughtSteel",
        make_metal_maps("steel", (0.16, 0.20, 0.23), (0.12, 0.15, 0.18), 0.80, 0.38, 333, 128),
    )
    mat_glass = build_pbr_mat(
        "CrystalPlateGlass",
        make_grid_maps("glass", (0.22, 0.37, 0.43), (0.16, 0.28, 0.34), 6, 6, 0.22, 0.08, 444, 192),
        clearcoat=0.92,
        coat_rough=0.06,
    )
    mat_oak = build_pbr_mat(
        "GalleryOak",
        make_grid_maps("oak", (0.48, 0.30, 0.16), (0.34, 0.20, 0.10), 12, 4, 0.0, 0.56, 555, 160),
    )
    mat_bronze = build_pbr_mat(
        "ExhibitionBronze",
        make_metal_maps("bronze", (0.64, 0.48, 0.22), (0.42, 0.38, 0.20), 0.86, 0.32, 666, 160),
    )

    bm_granite = bmesh.new()
    bm_oak = bmesh.new()
    bm_iron = bmesh.new()
    bm_steel = bmesh.new()
    bm_glass = bmesh.new()
    bm_bronze = bmesh.new()

    # 1. Hyde Park Granite Plinth & Entrance Staircase (Z = 0.0 .. 1.85 m)
    add_box_bounds(bm_granite, -13.40, 13.40, -10.80, 10.80, 0.00, 0.52)
    add_box_bounds(bm_granite, -12.95, 12.95, -10.35, 10.35, 0.48, 0.96)
    add_box_bounds(bm_granite, -12.50, 12.50, -9.95, 9.95, 0.92, 1.38)
    # Front & rear entrance staircases extending to Y = +-12.74
    for sy in (-1.0, 1.0):
        for step in range(5):
            z0 = step * 0.27
            z1 = (step + 1) * 0.27 + 0.04
            y_out = sy * (12.74 - step * 0.48)
            y_in = sy * 9.85
            add_box_bounds(bm_granite, -5.00, 5.00, min(y_out, y_in), max(y_out, y_in), max(0.0, z0 - 0.04), z1)
        for sx in (-1.0, 1.0):
            add_box_bounds(bm_granite, sx * 4.95, sx * 5.85, sy * 9.85, sy * 12.60, 0.00, 1.85)

    # 2. Interior Oak Exhibition Gallery Decks (Z = 1.15 .. 15.35 m)
    add_box_bounds(bm_oak, -12.20, 12.20, -9.60, 9.60, 1.15, 1.48)
    add_box_bounds(bm_oak, -12.00, 12.00, -7.75, 7.75, 5.75, 6.08)
    add_box_bounds(bm_oak, -11.90, 11.90, -5.55, 5.55, 10.55, 10.88)
    add_box_bounds(bm_oak, -11.80, 11.80, -5.45, 5.45, 15.05, 15.35)

    # 3. Three Setback Tiers of Paxton Cast-Iron Arched Bays & Steel Lattice Bracing
    # Tier 1: X [-12.15..12.15] (7 bays), Y [-9.75..9.75] (5 bays), Z [1.28..5.95]
    for sy in (-1.0, 1.0):
        add_arched_bay_row(bm_iron, bm_glass, "Y", sy * 9.75, -12.15, 12.15, 7, 1.28, 5.95)
        add_lattice_band(bm_steel, "Y", sy * 9.69, -12.09, 12.09, 14, 5.25, 5.90)
        add_box_bounds(bm_bronze, -12.26, 12.26, sy * 9.75 - 0.16, sy * 9.75 + 0.16, 5.92, 6.18)
    for sx in (-1.0, 1.0):
        add_arched_bay_row(bm_iron, bm_glass, "X", sx * 12.15, -9.75, 9.75, 5, 1.28, 5.95, skip_ends=True)
        add_lattice_band(bm_steel, "X", sx * 12.09, -9.69, 9.69, 10, 5.25, 5.90)
        add_box_bounds(bm_bronze, sx * 12.15 - 0.16, sx * 12.15 + 0.16, -9.90, 9.90, 5.92, 6.18)

    # Tier 1 setback ridge-and-furrow side aisle roofs (Y = +-7.8..9.7, Z = 5.95..7.10)
    for sy in (-1.0, 1.0):
        yc = sy * 8.75
        for rx in [-10.4 + k * 3.46 for k in range(7)]:
            for slope in (-1.0, 1.0):
                add_box(bm_glass, rx + slope * 0.85, yc, 6.45, 1.78, 1.95, 0.10, rot_y=-slope * 0.42)
                add_box(bm_iron, rx + slope * 0.85, yc - sy * 0.92, 6.48, 1.78, 0.12, 0.14, rot_y=-slope * 0.42)
            add_box(bm_iron, rx, yc, 6.88, 0.16, 2.00, 0.18)

    # Tier 2: X [-12.05..12.05] (7 bays), Y [-7.75..7.75] (4 bays), Z [5.85..10.75]
    for sy in (-1.0, 1.0):
        add_arched_bay_row(bm_iron, bm_glass, "Y", sy * 7.75, -12.05, 12.05, 7, 5.85, 10.75)
        add_lattice_band(bm_steel, "Y", sy * 7.69, -11.99, 11.99, 14, 10.05, 10.70)
        add_box_bounds(bm_bronze, -12.16, 12.16, sy * 7.75 - 0.16, sy * 7.75 + 0.16, 10.72, 10.98)
    for sx in (-1.0, 1.0):
        add_arched_bay_row(bm_iron, bm_glass, "X", sx * 12.05, -7.75, 7.75, 4, 5.85, 10.75, skip_ends=True)
        add_lattice_band(bm_steel, "X", sx * 11.99, -7.69, 7.69, 8, 10.05, 10.70)
        add_box_bounds(bm_bronze, sx * 12.05 - 0.16, sx * 12.05 + 0.16, -7.90, 7.90, 10.72, 10.98)

    # Tier 2 setback ridge-and-furrow side aisle roofs (Y = +-5.65..7.70, Z = 10.75..11.90)
    for sy in (-1.0, 1.0):
        yc = sy * 6.65
        for rx in [-10.3 + k * 3.43 for k in range(7)]:
            for slope in (-1.0, 1.0):
                add_box(bm_glass, rx + slope * 0.85, yc, 11.25, 1.78, 2.10, 0.10, rot_y=-slope * 0.42)
                add_box(bm_iron, rx + slope * 0.85, yc - sy * 0.98, 11.28, 1.78, 0.12, 0.14, rot_y=-slope * 0.42)
            add_box(bm_iron, rx, yc, 11.68, 0.16, 2.15, 0.18)

    # Tier 3 Nave Clerestory: X [-11.95..11.95] (7 bays), Y [-5.55..5.55] (3 bays), Z [10.65..15.35]
    for sy in (-1.0, 1.0):
        add_arched_bay_row(bm_iron, bm_glass, "Y", sy * 5.55, -11.95, 11.95, 7, 10.65, 15.35)
        add_lattice_band(bm_steel, "Y", sy * 5.49, -11.89, 11.89, 14, 14.65, 15.30)
        add_box_bounds(bm_bronze, -12.06, 12.06, sy * 5.55 - 0.16, sy * 5.55 + 0.16, 15.32, 15.58)
    for sx in (-1.0, 1.0):
        add_arched_bay_row(bm_iron, bm_glass, "X", sx * 11.95, -5.55, 5.55, 3, 10.65, 15.35, skip_ends=True)
        add_lattice_band(bm_steel, "X", sx * 11.89, -5.49, 5.49, 6, 14.65, 15.30)
        add_box_bounds(bm_bronze, sx * 11.95 - 0.16, sx * 11.95 + 0.16, -5.70, 5.70, 15.32, 15.58)

    # 4. Soaring Semicircular Barrel-Vault Transept Roof (Z = 15.35 .. 22.30 m)
    r_vault = 5.55
    z_spring = 15.35
    segs_v = 12
    for i in range(segs_v):
        a0 = math.pi * i / segs_v
        a1 = math.pi * (i + 1) / segs_v
        am = 0.5 * (a0 + a1)
        seg_l = r_vault * (math.pi / segs_v) * 1.10
        cy = -r_vault * math.cos(am)
        cz = z_spring + r_vault * math.sin(am)
        add_box(bm_glass, 0.0, cy, cz, 23.75, seg_l, 0.12, rot_x=-(am - math.pi * 0.5))
        # Longitudinal glazing purlins along the vault
        if i in (2, 4, 6, 8, 10, 12):
            add_box(bm_iron, 0.0, -r_vault * math.cos(a0), z_spring + r_vault * math.sin(a0), 23.95, 0.14, 0.18, rot_x=-(a0 - math.pi * 0.5))

    # 7 Cast-iron transverse vault arch ribs + diagonal steel wind-bracing
    rib_xs = [-11.95 + k * (23.90 / 6.0) for k in range(7)]
    for rx in rib_xs:
        for i in range(segs_v):
            am = math.pi * (i + 0.5) / segs_v
            seg_l = (r_vault + 0.10) * (math.pi / segs_v) * 1.12
            add_box(bm_iron, rx, -(r_vault + 0.08) * math.cos(am), z_spring + (r_vault + 0.08) * math.sin(am), 0.24, seg_l, 0.30, rot_x=-(am - math.pi * 0.5))
    for k in range(6):
        x0, x1 = rib_xs[k], rib_xs[k + 1]
        for i in (1, 3, 5, 7, 9, 11):
            a0 = math.pi * i / segs_v
            a1 = math.pi * (i + 2) / segs_v
            p00 = (x0, -r_vault * math.cos(a0), z_spring + r_vault * math.sin(a0))
            p11 = (x1, -r_vault * math.cos(a1), z_spring + r_vault * math.sin(a1))
            p01 = (x0, -r_vault * math.cos(a1), z_spring + r_vault * math.sin(a1))
            p10 = (x1, -r_vault * math.cos(a0), z_spring + r_vault * math.sin(a0))
            add_beam(bm_steel, p00, p11, 0.07, 0.07)
            add_beam(bm_steel, p01, p10, 0.07, 0.07)

    # 5. Sunburst Radial Fanlights on Both Transept Gable Ends (X = +-11.95 m)
    for sx in (-1.0, 1.0):
        xg = sx * 11.95
        # Semicircular glass disc
        pts = [(math.cos(math.pi * i / segs_v), math.sin(math.pi * i / segs_v)) for i in range(segs_v + 1)]
        f_v = [bm_glass.verts.new((xg - 0.06, -r_vault * ca, z_spring + r_vault * sa)) for ca, sa in pts]
        b_v = [bm_glass.verts.new((xg + 0.06, -r_vault * ca, z_spring + r_vault * sa)) for ca, sa in pts]
        cf = bm_glass.verts.new((xg - 0.06, 0.0, z_spring))
        cb = bm_glass.verts.new((xg + 0.06, 0.0, z_spring))
        for i in range(segs_v):
            bm_glass.faces.new((cf, f_v[i + 1], f_v[i]))
            bm_glass.faces.new((cb, b_v[i], b_v[i + 1]))
            bm_glass.faces.new((f_v[i + 1], b_v[i + 1], b_v[i], f_v[i]))
        bm_glass.faces.new((b_v[-1], f_v[-1], cf, cb))
        bm_glass.faces.new((f_v[0], b_v[0], cb, cf))
        # Radial sunburst spokes + inner concentric iron ring + bronze archivolt rim
        for si in range(1, 10):
            ang = math.pi * si / 10.0
            add_beam(bm_iron, (xg, 0.0, z_spring), (xg, -r_vault * math.cos(ang), z_spring + r_vault * math.sin(ang)), 0.14, 0.14)
        for ring_r, target_bm, w_r in ((r_vault * 0.56, bm_iron, 0.16), (r_vault + 0.18, bm_bronze, 0.36)):
            for i in range(segs_v):
                a0 = math.pi * i / segs_v
                a1 = math.pi * (i + 1) / segs_v
                add_beam(
                    target_bm,
                    (xg + sx * 0.08, -ring_r * math.cos(a0), z_spring + ring_r * math.sin(a0)),
                    (xg + sx * 0.08, -ring_r * math.cos(a1), z_spring + ring_r * math.sin(a1)),
                    w_r,
                    0.26,
                )
        # Bronze sunburst rosette hub
        add_box(bm_bronze, xg + sx * 0.08, 0.0, z_spring + 0.35, 0.34, 1.25, 0.72)

    # 6. Bronze Entrance Canopy, Ridge Cresting, Lamp Posts & Finials (Z up to 24.15 m)
    # Front entrance bronze canopy
    add_box_bounds(bm_bronze, -4.40, 4.40, -10.85, -9.70, 4.75, 5.15)
    for cx in (-4.1, -2.05, 0.0, 2.05, 4.1):
        add_box(bm_bronze, cx, -10.75, 5.25, 0.18, 0.18, 0.35)
    # 2 Bronze lamp posts on front stair cheeks
    for sx in (-1.0, 1.0):
        lx, ly = sx * 5.40, -11.93
        add_cyl(bm_bronze, lx, ly, 1.80, 3.55, 0.18, 0.10, segs=8)
        add_cyl(bm_bronze, lx, ly, 3.50, 4.20, 0.22, 0.04, segs=8)
    # Transept ridge crest beam & 4 bronze ridge finials (peaking at Z = 24.15 m)
    add_box_bounds(bm_iron, -12.05, 12.05, -0.75, 0.75, 20.80, 22.15)
    add_box_bounds(bm_glass, -11.90, 11.90, -0.60, 0.60, 21.05, 21.95)
    add_box_bounds(bm_bronze, -12.12, 12.12, -0.88, 0.88, 22.05, 22.42)
    for fx in (-11.65, -3.88, 3.88, 11.65):
        add_finial(bm_bronze, fx, 0.0, 22.35, height=1.80)
    # Tier 1 & Tier 2 corner bronze finials
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            add_finial(bm_bronze, sx * 12.12, sy * 9.75, 6.12, height=1.55)
            add_finial(bm_bronze, sx * 12.02, sy * 7.75, 10.92, height=1.50)

    finalize_bm("Bronze_Victorian_Trim_Fountain", bm_bronze, mat_bronze, 0.25)
    finalize_bm("Crystal_Plate_Glazing", bm_glass, mat_glass, 0.25)
    finalize_bm("HydePark_Granite_Plinth", bm_granite, mat_granite, 0.25)
    finalize_bm("Oak_Exhibition_Galleries", bm_oak, mat_oak, 0.25)
    finalize_bm("Paxton_CastIron_Structure", bm_iron, mat_iron, 0.25)
    finalize_bm("Steel_Lattice_Bracing", bm_steel, mat_steel, 0.30)

    out_path = parse_out_path()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp_glb = Path(tmp) / "out.glb"
        bpy.ops.export_scene.gltf(
            filepath=str(tmp_glb),
            export_format="GLB",
            export_yup=True,
            export_apply=True,
            export_materials="EXPORT",
            export_normals=True,
            export_texcoords=True,
            export_cameras=False,
            export_lights=False,
            export_animations=False,
            export_skins=False,
            export_morph=False,
            export_image_format="JPEG",
            export_jpeg_quality=75,
        )
        glb = tmp_glb.read_bytes()

    json_len, _ = struct.unpack_from("<II", glb, 12)
    doc = json.loads(glb[20 : 20 + json_len].decode("utf-8"))
    bin_off = 20 + json_len
    bin_len, _ = struct.unpack_from("<II", glb, bin_off)
    bin_data = glb[bin_off + 8 : bin_off + 8 + bin_len]
    for k in ("cameras", "lights", "skins", "animations"):
        doc.pop(k, None)
    if doc.get("buffers"):
        exact_len = int(doc["buffers"][0]["byteLength"])
        b64 = base64.b64encode(bin_data[:exact_len]).decode("ascii")
        doc["buffers"][0] = {"byteLength": exact_len, "uri": f"data:application/octet-stream;base64,{b64}"}
    out_path.write_text(json.dumps(doc, separators=(",", ":"), ensure_ascii=True) + "\n", encoding="utf-8")
    print(f"BUILT {out_path} ({out_path.stat().st_size} B)")


if __name__ == "__main__":
    build()
